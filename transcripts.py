#!/usr/bin/env python3
"""Archive agent chat transcripts as compact, redacted Markdown under transcripts/.

A transcript is raw evidence, not memory. It keeps what the owner and the agent said, plus one
line per tool call. Tool output, reasoning, injected system prompts and images are dropped, and
known secret formats are redacted. Records in memories/ can cite a transcript file as --ref.

One file per session, so parallel uploaders never touch the same path, and re-ingesting a
session replaces only its own file. Standard library only.

Readers: claude-code (~/.claude/projects), codex (~/.codex/sessions), gemini (~/.gemini/tmp),
and a simple JSONL format any agent can write (see `add --help`).
"""
import argparse
import glob
import json
import os
import re
import socket
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MEMORY_STORE") or CODE).expanduser().resolve()
STORE = ROOT / "transcripts"
HOME = str(Path.home())
FORMAT_VERSION = 1
TOOL_ARG_MAX = 140
TEXT_MAX = 12000  # longer messages are cut in the middle
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
GIT_CRYPT_MAGIC = b"\x00GITCRYPT\x00"

# Self-identifying secrets. `check` fails if any of these survive in a stored file.
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), "[REDACTED:private-key]"),
    (re.compile(r"\bsk-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_\-]{20,}"), "[REDACTED:api-key]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b"), "[REDACTED:github-token]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"), "[REDACTED:github-token]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), "[REDACTED:slack-token]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED:aws-key]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "[REDACTED:google-key]"),
    (re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{20,}\b"), "[REDACTED:stripe-key]"),
    (re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}\b"), "[REDACTED:gitlab-token]"),
    (re.compile(r"\bnpm_[A-Za-z0-9]{36}\b"), "[REDACTED:npm-token]"),
    (re.compile(r"\b(?:hf_|lsv2_(?:pt|sk)_|sbp_|pplx-|gsk_|r8_|ntn_|dop_v1_|shpat_|lin_api_)[A-Za-z0-9_\-]{16,}"),
     "[REDACTED:api-key]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"), "[REDACTED:jwt]"),
    (re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b"), "[REDACTED:iban]"),
    (re.compile(r"\b(?:\d{4}[ -]){3}\d{4}\b"), "[REDACTED:card]"),
]
# Contextual patterns keep their label ("password: [REDACTED]"), so `check` cannot scan for them.
CONTEXT_PATTERNS = [
    (re.compile(r"(?i)\b(bearer|token|basic)\s+[A-Za-z0-9_\-\.=+/]{24,}"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)((?:api[_-]?key|secret|password|passwd|pwd|token|access[_-]?key|client[_-]?secret)"
                r"[\"']?\s*[:=]\s*[\"']?)([^\s\"'&,;]{8,})"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://[^\s:/@]+:)([^\s@/]{3,})@"), r"\1[REDACTED]@"),
]
# Blocks that harnesses inject into the user turn. Nobody typed them.
DROP_BLOCKS = re.compile(
    r"<(system-reminder|local-command-stdout|local-command-stderr|local-command-caveat|command-message|"
    r"environment_context|user_instructions|INSTRUCTIONS|timestamp|user_info|rules|agent_skills|"
    r"attached_files|project_layout|git_status|hooks_context)\b[^>]*>.*?</\1>", re.S)
# Slash commands and words that only drive the client.
NOISE = re.compile(r"^(?:/(?:model|mcp|login|logout|compact|clear|exit|quit|config|status|resume|cost|help|"
                   r"doctor|permissions|hooks|context|usage|init|memory|agents|theme|vim|export|rewind)\b.*"
                   r"|exit|quit)$", re.S)
INJECTED_PREFIXES = (
    "Caveat: The messages below were generated",
    "# AGENTS.md instructions",
    "This session is being continued from a previous conversation",
    "Base directory for this skill:",
)


def redact(text):
    for pattern, repl in SECRET_PATTERNS + CONTEXT_PATTERNS:
        text = pattern.sub(repl, text)
    return text


def one_line(value, limit=TOOL_ARG_MAX):
    value = re.sub(r"\s+", " ", str(value)).strip().replace(HOME, "~")
    return redact(value if len(value) <= limit else value[:limit - 1] + "…")


def tidy(text):
    """Strip harness wrappers. Keep what a person typed or the agent said."""
    if not text:
        return ""
    query = re.search(r"<user_query>(.*?)</user_query>", text, re.S)
    if query:
        text = query.group(1)
    name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if name:
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        text = f"{name.group(1).strip()} {args.group(1).strip() if args else ''}".strip()
    text = DROP_BLOCKS.sub("", text).replace(HOME, "~")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > TEXT_MAX:
        cut = len(text) - TEXT_MAX
        text = f"{text[:TEXT_MAX // 2]}\n\n[… {cut} characters omitted …]\n\n{text[-TEXT_MAX // 2:]}"
    return redact(text)


def injected(text):
    return text.startswith(INJECTED_PREFIXES) or bool(NOISE.match(text.strip()))


TOOL_KEYS = ("description", "file_path", "path", "pattern", "query", "url", "command", "cmd", "skill",
             "prompt", "subject", "title", "name", "q")


def tool_line(name, args):
    """`Bash: run the tests`: enough to see what the agent did."""
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return f"{name}: {one_line(args)}" if args.strip() else name
    if not isinstance(args, dict):
        return name
    for key in TOOL_KEYS:
        if args.get(key):
            return f"{name}: {one_line(args[key])}"
    for value in args.values():
        if isinstance(value, str) and value.strip():
            return f"{name}: {one_line(value)}"
    return name


def text_of(content, kinds=("text", "input_text", "output_text")):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n\n".join(b.get("text", "") for b in content
                           if isinstance(b, dict) and b.get("type", "text") in kinds and b.get("text"))
    return ""


class Session:
    def __init__(self, agent, sid, source):
        self.agent, self.id, self.source = agent, sid, source
        self.model = self.cwd = self.title = self.started = self.ended = None
        self.turns = []  # [role, timestamp, text, [tool lines]]

    def stamp(self, ts):
        if ts:
            self.started = self.started or ts
            self.ended = ts

    def user(self, text, ts=None):
        text = tidy(text)
        if not text or injected(text):
            return
        self.stamp(ts)
        if self.turns and self.turns[-1][0] == "user" and self.turns[-1][2] == text:
            return
        self.turns.append(["user", ts, text, []])

    def assistant(self, text="", ts=None, tool=None):
        text = tidy(text) if text else ""
        if not text and not tool:
            return
        self.stamp(ts)
        last = self.turns[-1] if self.turns else None
        if last is None or last[0] != "assistant" or (text and last[3]):
            last = ["assistant", ts, "", []]
            self.turns.append(last)
        if text:
            last[2] = f"{last[2]}\n\n{text}".strip()
        if tool:
            last[3].append(tool)

    @property
    def user_turns(self):
        return sum(1 for t in self.turns if t[0] == "user")


def read_jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue


def parse_claude(path):
    s = Session("claude-code", Path(path).stem, path)
    for o in read_jsonl(path):
        kind = o.get("type")
        if kind == "summary" and o.get("summary"):
            s.title = s.title or o["summary"]
            continue
        if kind not in ("user", "assistant") or o.get("isSidechain") or o.get("isMeta"):
            continue
        s.id = o.get("sessionId") or s.id
        s.cwd = s.cwd or o.get("cwd")
        msg, ts = o.get("message") or {}, o.get("timestamp")
        if kind == "user":
            content = msg.get("content")
            if o.get("isCompactSummary") or (isinstance(content, list) and any(
                    isinstance(b, dict) and b.get("type") == "tool_result" for b in content)):
                continue
            s.user(text_of(content), ts)
        else:
            if msg.get("model") not in (None, "<synthetic>"):
                s.model = msg["model"]
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "text":
                    s.assistant(block.get("text", ""), ts)
                elif isinstance(block, dict) and block.get("type") == "tool_use":
                    s.assistant(ts=ts, tool=tool_line(block.get("name", "tool"), block.get("input")))
    return s


def parse_codex(path):
    s = Session("codex", re.sub(r"\.jsonl$", "", Path(path).name)[-36:], path)
    rows = list(read_jsonl(path))
    events_have_users = any((r.get("payload") or {}).get("type") == "user_message" for r in rows)
    for r in rows:
        p = r.get("payload") if isinstance(r.get("payload"), dict) else {}
        ts, kind = r.get("timestamp"), r.get("type")
        if kind == "session_meta":
            s.id, s.cwd = p.get("id") or s.id, p.get("cwd")
        elif kind == "turn_context":
            s.model = p.get("model") or s.model
        elif kind == "event_msg" and p.get("type") == "user_message":
            s.user(p.get("message", ""), ts)
        elif kind == "response_item":
            if p.get("type") == "message" and p.get("role") == "user" and not events_have_users:
                s.user(text_of(p.get("content")), ts)
            elif p.get("type") == "message" and p.get("role") == "assistant":
                s.assistant(text_of(p.get("content")), ts)
            elif p.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
                args = p.get("arguments") or p.get("input") or p.get("action") or {}
                s.assistant(ts=ts, tool=tool_line(p.get("name") or p["type"], args))
    return s


def parse_gemini(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    s = Session("gemini", data.get("sessionId") or Path(path).stem, path)
    s.started, s.ended = data.get("startTime"), data.get("lastUpdated")
    for m in data.get("messages", []):
        ts = m.get("timestamp")
        if m.get("type") == "user":
            s.user(text_of(m.get("content")), ts)
        elif m.get("type") in ("gemini", "model", "assistant"):
            s.model = m.get("model") or s.model
            s.assistant(text_of(m.get("content")), ts)
            for call in m.get("toolCalls") or []:
                s.assistant(ts=ts, tool=tool_line(call.get("name", "tool"), call.get("args")))
    return s


def parse_simple(path, agent, sid=None):
    """One JSON object per line: {"role": "user"|"assistant", "text": "...", "ts": "...", "tools": ["..."]}.
    The first line may instead be {"meta": {"id", "model", "cwd", "title", "started"}}."""
    s = Session(agent, sid or Path(path).stem, path)
    for o in read_jsonl(path):
        if "meta" in o:
            m = o["meta"]
            s.id = sid or m.get("id") or s.id
            s.model, s.cwd, s.title, s.started = m.get("model"), m.get("cwd"), m.get("title"), m.get("started")
            continue
        role, ts = o.get("role"), o.get("ts")
        if role == "user":
            s.user(o.get("text", ""), ts)
        elif role == "assistant":
            s.assistant(o.get("text", ""), ts)
            for tool in o.get("tools") or []:
                s.assistant(ts=ts, tool=one_line(tool))
    return s


PARSERS = {"claude-code": parse_claude, "codex": parse_codex, "gemini": parse_gemini}


def discover():
    home = Path(HOME)
    for p in glob.glob(str(home / ".claude/projects/*/*.jsonl")):
        yield "claude-code", p
    for p in glob.glob(str(home / ".codex/sessions/**/*.jsonl"), recursive=True):
        yield "codex", p
    for p in glob.glob(str(home / ".gemini/tmp/*/chats/session-*.json")):
        yield "gemini", p


# --------------------------------------------------------------------------- storage

def slugify(text, n=7):
    text = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return "-".join(text.split("-")[:n])[:60].strip("-") or "session"


def short_id(sid):
    return re.sub(r"[^0-9a-z]", "", str(sid).lower())[-10:] or "x"


def render(s, uploader, host):
    first = next((t[2] for t in s.turns if t[0] == "user"), "")
    meta = {
        "id": s.id, "agent": s.agent, "model": s.model or "unknown",
        "cwd": (s.cwd or "").replace(HOME, "~") or None,
        "title": one_line(s.title or first, 100), "started": s.started, "ended": s.ended,
        "user_turns": s.user_turns, "tool_calls": sum(len(t[3]) for t in s.turns),
        "uploader": uploader, "host": host, "format": FORMAT_VERSION,
    }
    out = ["---", json.dumps(meta, ensure_ascii=False, indent=2), "---", ""]
    for role, ts, text, tools in s.turns:
        out.append(f"## {role}" + (f" · {str(ts).replace('T', ' ')[:16]}" if ts and role == "user" else ""))
        if text:
            out.append(text)
        if tools:
            out.append("\n".join(f"- `{line}`" for line in tools))
        out.append("")
    return meta, "\n".join(out).rstrip() + "\n"


def read_meta(path):
    with open(path, "rb") as handle:
        head = handle.read(4096)
    if head.startswith(GIT_CRYPT_MAGIC):
        raise ValueError("locked (encrypted)")
    m = re.match(r"---\n(\{.*?\})\n---\n", head.decode("utf-8", "replace"), re.S)
    if not m:
        raise ValueError("no header")
    return json.loads(m.group(1))


def all_sessions():
    for p in sorted(STORE.glob("*/*/*.md")):
        try:
            yield p, read_meta(p)
        except (ValueError, OSError):
            continue


def safe_read_meta(path):
    """Read metadata from a transcript file, returning None if the file is unreadable."""
    try:
        return read_meta(path)
    except (ValueError, OSError) as exc:
        print(f"skip {path}: {exc}", file=sys.stderr)
        return None


def store(s, uploader, host, dry_run=False):
    meta, text = render(s, uploader, host)
    day = (meta["started"] or "0000-00-00")[:10]
    path = STORE / s.agent / day[:7] / f"{day}--{slugify(meta['title'])}--{short_id(s.id)}.md"
    old = [p for p in STORE.glob(f"{s.agent}/*/*--{short_id(s.id)}.md")
           if (m := safe_read_meta(p)) and m.get("id") == s.id]
    if old and old[0].read_text(encoding="utf-8").split("\n---\n", 1)[-1] == text.split("\n---\n", 1)[-1]:
        return "unchanged", old[0], len(text)
    if not dry_run:
        for p in old:
            p.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return ("updated" if old else "added"), path, len(text)


def registered(actor_id):
    if not (ROOT / "actors" / f"{actor_id}.json").is_file():
        sys.exit(f"Unregistered uploader {actor_id!r}. Register it first: "
                 f"mem register {actor_id} --type agent --name NAME --model MODEL")


# --------------------------------------------------------------------------- commands

def cmd_add(args):
    registered(args.uploader)
    if not SLUG.fullmatch(args.agent):
        sys.exit("--agent must be a lowercase slug, such as chatgpt or my-assistant")
    s = parse_simple(args.file, args.agent, args.id)
    s.model = args.model or s.model
    if not s.user_turns:
        sys.exit("No user messages found. Nothing archived.")
    status, path, size = store(s, args.uploader, args.host, args.dry_run)
    print(f"{status} {path.relative_to(ROOT)} ({size} bytes)")


def cmd_ingest(args):
    registered(args.uploader)
    agents = set(args.agent or PARSERS)
    found = [(args.agent[0] if args.agent else "claude-code", f) for f in args.files] if args.files else discover()
    best, skipped = {}, 0
    for agent, path in found:
        if agent not in agents:
            continue
        try:
            s = PARSERS[agent](path)
        except Exception as exc:  # one bad file must not stop the run
            print(f"skip {path}: {exc}", file=sys.stderr)
            continue
        if s.user_turns < args.min_turns or (s.started or "") < (args.since or ""):
            skipped += 1
            continue
        size = os.path.getsize(path)
        if s.id not in best or size > best[s.id][1]:  # forks and resumes: keep the fullest copy
            best[s.id] = (s, size)
    counts = {"added": 0, "updated": 0, "unchanged": 0}
    for s, _ in sorted(best.values(), key=lambda x: x[0].started or ""):
        status, path, _ = store(s, args.uploader, args.host, args.dry_run)
        counts[status] += 1
        if args.verbose and status != "unchanged":
            print(f"{status:9} {path.relative_to(ROOT)}")
    print(f"{len(best)} sessions ({skipped} skipped). added {counts['added']}, updated {counts['updated']}, "
          f"unchanged {counts['unchanged']}" + (" [dry run]" if args.dry_run else ""))


def cmd_list(args):
    rows = [(p, m) for p, m in all_sessions()
            if (not args.agent or m["agent"] == args.agent) and (m.get("started") or "") >= (args.since or "")]
    for p, m in rows[-args.limit:]:
        print(f"{(m.get('started') or '')[:10]}  {m['agent']:12} {m['user_turns']:>3}t  {p.relative_to(ROOT)}\n"
              f"            {m['title']}")
    print(f"{len(rows)} sessions" + (f", showing the last {args.limit}" if len(rows) > args.limit else ""))


def cmd_search(args):
    terms = [w.lower() for w in args.words]
    hits = []
    for p, m in all_sessions():
        if args.agent and m["agent"] != args.agent:
            continue
        text = p.read_text(encoding="utf-8").lower()
        score = sum(1 for w in terms if w in text)
        if score:
            hits.append((score, sum(text.count(w) for w in terms), p, m))
    hits.sort(key=lambda h: (-h[0], -h[1]))
    for score, count, p, m in hits[:args.limit]:
        print(f"{score}/{len(terms)} words, {count} hits  {p.relative_to(ROOT)}\n    {m['title']}")
        if args.context:
            body = p.read_text(encoding="utf-8").split("\n---\n", 1)[-1]
            for line in [l for l in body.splitlines() if any(w in l.lower() for w in terms)][:args.context]:
                print("    | " + one_line(line, 160))
    if not hits:
        print("No transcript matches. Try fewer or different words.")


def cmd_read(args):
    target = Path(args.path)
    if not target.exists():
        matches = [p for p, m in all_sessions() if str(m["id"]).startswith(args.path)]
        if not matches:
            sys.exit(f"No transcript matches {args.path}")
        target = matches[0]
    text = target.read_text(encoding="utf-8")
    if args.users_only:
        blocks = re.split(r"(?m)^(?=## )", text)
        text = blocks[0] + "".join(b for b in blocks[1:] if b.startswith("## user"))
    print(text)


def cmd_check(args):
    bad, locked, seen = 0, 0, {}
    for p in sorted(STORE.glob("*/*/*.md")):
        try:
            if p.read_bytes().startswith(GIT_CRYPT_MAGIC):
                locked += 1
                continue
            m = read_meta(p)
            for field in ("id", "agent", "title", "started", "user_turns", "uploader", "format"):
                if field not in m:
                    raise ValueError(f"missing {field}")
            if p.parent.parent.name != m["agent"]:
                raise ValueError(f"agent {m['agent']!r} does not match its folder")
            if not (ROOT / "actors" / f"{m['uploader']}.json").is_file():
                raise ValueError(f"unregistered uploader {m['uploader']}")
            if m["id"] in seen:
                raise ValueError(f"duplicate id, also in {seen[m['id']]}")
            seen[m["id"]] = p
            body = p.read_text(encoding="utf-8")
            if any(pattern.search(body) for pattern, _ in SECRET_PATTERNS):
                raise ValueError("unredacted secret")
        except (ValueError, OSError) as exc:
            bad += 1
            print(f"{p.relative_to(ROOT)}: {exc}")
    print(f"{len(seen)} transcripts checked, {locked} locked, {bad} problems")
    sys.exit(1 if bad else 0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    host = socket.gethostname().split(".")[0]

    g = sub.add_parser("ingest", help="find transcripts on this machine (or given files) and archive them")
    g.add_argument("files", nargs="*")
    g.add_argument("--agent", action="append", choices=sorted(PARSERS))
    g.add_argument("--uploader", required=True, help="actor ID of whoever runs the upload")
    g.add_argument("--host", default=host)
    g.add_argument("--since", help="only sessions started on or after YYYY-MM-DD")
    g.add_argument("--min-turns", type=int, default=1)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("-v", "--verbose", action="store_true")
    g.set_defaults(fn=cmd_ingest)

    g = sub.add_parser("add", help="archive one transcript in the simple JSONL format",
                       description=parse_simple.__doc__)
    g.add_argument("file")
    g.add_argument("--agent", required=True, help="folder name for this agent, such as chatgpt")
    g.add_argument("--uploader", required=True)
    g.add_argument("--id")
    g.add_argument("--model")
    g.add_argument("--host", default=host)
    g.add_argument("--dry-run", action="store_true")
    g.set_defaults(fn=cmd_add)

    g = sub.add_parser("list", help="archived sessions, oldest first")
    g.add_argument("--agent")
    g.add_argument("--since")
    g.add_argument("--limit", type=int, default=40)
    g.set_defaults(fn=cmd_list)

    g = sub.add_parser("search", help="rank sessions by how many of the words they contain")
    g.add_argument("words", nargs="+")
    g.add_argument("--agent")
    g.add_argument("--limit", type=int, default=15)
    g.add_argument("--context", type=int, default=0, metavar="N", help="print up to N matching lines each")
    g.set_defaults(fn=cmd_search)

    g = sub.add_parser("read", help="print one transcript by path or session ID prefix")
    g.add_argument("path")
    g.add_argument("--users-only", action="store_true", help="only the owner's messages")
    g.set_defaults(fn=cmd_read)

    g = sub.add_parser("check", help="validate headers and scan for unredacted secrets")
    g.set_defaults(fn=cmd_check)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
