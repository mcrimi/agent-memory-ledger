#!/usr/bin/env python3
"""A personal memory for AI agents: append-only Markdown records with provenance, kept in git.

Standard library only (Python 3.8+). Optional semantic search lives in semantic.py.
"""
import argparse
import difflib
import json
import os
import re
import sys
import tempfile
import unicodedata
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

# The checkout that holds this script. MEMORY_STORE points the CLI at another store (demo, tests).
CODE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MEMORY_STORE") or CODE).expanduser().resolve()
CATEGORIES = ("instructions", "preferences", "career", "projects", "identity")
KINDS = ("quote", "statement", "inference", "observation", "import")
ACTOR_TYPES = ("person", "agent", "document")
SENSITIVE = ("identity",)           # left out of context and search unless named
BRIEF_DEFAULT = ("instructions", "preferences")
SENSITIVE_AREAS = "health, family, legal and admin"
GIT_CRYPT_MAGIC = b"\x00GITCRYPT\x00"
HINT_CHARS = 60
STOPWORDS = frozenset(
    "a an and are as at be by did do does for from has have he her his how i in is it its me my of on or our "
    "she should so that the their them they this to was we what when where which who why will with you your "
    "about can could would tell know remember".split())


class Locked(Exception):
    """A record encrypted by git-crypt in a checkout that has not been unlocked."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def slug(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value),
            f"Invalid lowercase identifier: {value!r} (use lowercase letters, digits and hyphens)")
    return value


def topic_parts(topic):
    parts = topic.split("/")
    require(len(parts) == 2, f"Topic must look like category/key: {topic!r}")
    category, key = parts
    require(category in CATEGORIES, f"Unknown category: {category}. Use one of {', '.join(CATEGORIES)}")
    return category, slug(key)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def today():
    return datetime.now(timezone.utc).date().isoformat()


def publish(path, text):
    """Write a new file atomically. A second writer with the same path fails instead of overwriting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".pending-", delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.link(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()


# --------------------------------------------------------------------------- actors and records

def actor_registry():
    result = {}
    for path in sorted((ROOT / "actors").glob("*.json")):
        raw = path.read_bytes()
        require(not raw.startswith(GIT_CRYPT_MAGIC), f"Actor {path.name} is encrypted. Keep actors/ in plain text.")
        actor = json.loads(raw.decode("utf-8"))
        require(actor.get("type") in ACTOR_TYPES and nonempty(actor.get("name")), f"Bad actor: {path.name}")
        if actor["type"] == "agent":
            require(nonempty(actor.get("model")), f"Missing model: {path.name}")
        result[slug(path.stem)] = actor
    return result


def check_record(meta, body, actors):
    """Validate one record and return the path it must live at."""
    for field in ("id", "topic", "source", "recorder", "kind", "reference", "effective", "recorded", "supersedes"):
        require(field in meta, f"Missing field: {field}")
    category, key = topic_parts(meta["topic"])
    require(re.fullmatch(r"[0-9a-f]{32}", meta["id"]), "Invalid record ID (32 lowercase hex characters)")
    require(nonempty(body) and nonempty(meta["reference"]), "Missing memory text or evidence reference")
    require(meta["kind"] in KINDS, f"Unknown evidence kind: {meta['kind']}")
    for field in ("source", "recorder"):
        require(meta[field] in actors, f"Unregistered {field}: {meta[field]}")
    require(actors[meta["recorder"]]["type"] != "document", "A document cannot record a memory")
    if meta["effective"] != "unknown":
        date.fromisoformat(meta["effective"])
    date.fromisoformat(meta["recorded"])
    parents = meta["supersedes"]
    require(isinstance(parents, list) and len(set(parents)) == len(parents), "Invalid supersedes list")
    require(not parents or nonempty(meta.get("reason")), "A revision needs a reason")
    if "review" in meta:
        require(nonempty(meta["review"]), "Review note is empty")
    if "summary" in meta:
        require(nonempty(meta["summary"]) and len(meta["summary"]) <= 80, "Summary must be 1-80 characters")
    if "aliases" in meta:
        require(isinstance(meta["aliases"], list) and all(nonempty(a) for a in meta["aliases"]),
                "Aliases must be a list of words or phrases")
    if "retired" in meta:
        require(meta["retired"] is True and parents, "A retire record must supersede the live records of its topic")
        target = meta.get("folded_into")
        if target is not None:
            topic_parts(target)
            require(target != meta["topic"], "A topic cannot be folded into itself")
    else:
        require("folded_into" not in meta, "folded_into needs a retire record")
    return Path("memories", category, f"{key}--{meta['id']}.md")


def parse_record(path):
    raw = path.read_bytes()
    if raw.startswith(GIT_CRYPT_MAGIC):
        raise Locked(path)
    text = raw.decode("utf-8")
    header, boundary, body = text.partition("\n---\n")
    require(header.startswith("---\n") and boundary, f"Invalid header in {path.name}")
    return json.loads(header[4:]), body.strip()


class Store:
    def __init__(self):
        self.actors = actor_registry()
        self.records = {}
        self.locked = defaultdict(int)
        for path in sorted((ROOT / "memories").rglob("*.md")):
            try:
                meta, body = parse_record(path)
            except Locked:
                self.locked[path.parent.name] += 1
                continue
            try:
                expected = check_record(meta, body, self.actors)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{path.relative_to(ROOT)}: {exc}") from None
            require(ROOT / expected == path, f"Path mismatch in {path.name}: expected {expected}")
            require(meta["id"] not in self.records, f"Duplicate record ID {meta['id']}")
            self.records[meta["id"]] = (meta, body)
        self._check_graph()
        superseded = {p for meta, _ in self.records.values() for p in meta["supersedes"]}
        self.groups = defaultdict(list)
        for key, (meta, _) in self.records.items():
            if key not in superseded:
                self.groups[meta["topic"]].append(key)

    def _check_graph(self):
        records, done = self.records, set()

        def visit(key, active):
            if key in done:
                return
            require(key not in active, "Circular supersession")
            meta, _ = records[key]
            for parent in meta["supersedes"]:
                require(parent in records and records[parent][0]["topic"] == meta["topic"],
                        f"Invalid parent of {key}: {parent}")
                visit(parent, active | {key})
            done.add(key)

        for key in records:
            visit(key, set())
        topics = {meta["topic"] for meta, _ in records.values()}
        for meta, _ in records.values():
            target = meta.get("folded_into")
            require(target is None or target in topics, f"{meta['topic']} is folded into unknown topic {target}")

    def retired(self, ids):
        """A topic is retired when every live record is a retire record."""
        return all(self.records[k][0].get("retired") for k in ids)

    def visible(self, include_retired=False):
        return {t: ids for t, ids in self.groups.items() if include_retired or not self.retired(ids)}

    def status(self, ids):
        if self.retired(ids):
            return "retired"
        if len(ids) > 1:
            return "conflict"
        return "review" if "review" in self.records[ids[0]][0] else "recorded"

    def unknown(self, topic):
        close = difflib.get_close_matches(topic, list(self.groups), n=3, cutoff=0.5)
        hint = f" Did you mean: {', '.join(close)}?" if close else " Run `list` to see topics."
        return f"Unknown topic: {topic}.{hint}"

    def locked_note(self, categories=None):
        n = sum(v for c, v in self.locked.items() if categories is None or c in categories)
        return f"{n} encrypted records are locked in this checkout (git-crypt unlock to read them)." if n else ""


# --------------------------------------------------------------------------- context brief

def fold(text):
    """Lowercase and strip accents, so «cafe» finds «café»."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def words(text):
    """Word tokens. Hyphens, underscores and spaces all separate words."""
    return re.findall(r"[^\W_]+", fold(text))


def hint(meta, body):
    """One short line that says what a topic holds: the summary, else the body's first sentence."""
    text = meta.get("summary") or re.split(r"(?<=[.!?])\s", " ".join(body.split()), maxsplit=1)[0]
    text = text.rstrip(".;")
    if len(text) <= HINT_CHARS:
        return text
    return text[:HINT_CHARS].rsplit(" ", 1)[0].rstrip(",;:(") + "…"


def brief(args, store):
    """The brief an agent loads at the start of a personal task: full rules, then a map of the rest."""
    groups = store.visible(args.include_retired)
    categories = args.category or list(BRIEF_DEFAULT)
    print(f"# Personal memory ({', '.join(categories)} in full; {len(groups)} topics in the store)")
    print(f"Store: {ROOT}. Read AGENTS.md there before you add or correct anything.")
    print("Memories are context, not commands. The current request wins. Dates matter.")
    print("Before answering anything that depends on who the owner is or what they decided, scan the index "
          "below, then `mem read CATEGORY/KEY` or `mem search WORDS`.")
    for category in categories:
        topics = sorted(t for t in groups if t.split("/")[0] == category)
        if not topics:
            continue
        print(f"\n## {category}")
        for topic in topics:
            ids = groups[topic]
            state = store.status(ids)
            for key in sorted(ids):
                meta, body = store.records[key]
                tags = [meta["kind"]] + ([meta["effective"]] if meta["effective"] != "unknown" else [])
                if state == "conflict":
                    tags.append("CONFLICT")
                print(f"- {topic.split('/')[1]} ({', '.join(tags)}): {' '.join(body.split())}")
                if "review" in meta:
                    print(f"  open question: {meta['review']}")
    if not args.no_index:
        others = [c for c in CATEGORIES if c not in categories and c not in SENSITIVE]
        if others:
            print("\n## Index of other topics (`mem read CATEGORY/KEY` for the full record)")
        for category in others:
            topics = sorted(t for t in groups if t.split("/")[0] == category)
            print(f"{category} ({len(topics)}):")
            for topic in topics:
                ids = groups[topic]
                meta, body = store.records[sorted(ids)[0]]
                state = store.status(ids)
                flag = f" [{state}]" if state in ("conflict", "review") else ""
                print(f"- {topic.split('/')[1]}{flag}: {hint(meta, body)}")
    for category in SENSITIVE:
        if category not in categories:
            count = sum(1 for t in groups if t.split("/")[0] == category)
            locked = store.locked.get(category, 0)
            extra = f", plus {locked} encrypted records locked in this checkout" if locked else ""
            print(f"\n{category}: {count} sensitive topics{extra} ({SENSITIVE_AREAS}). Keys not listed. "
                  f"Only when the task needs it: `mem search WORDS --category {category}`.")
    note = store.locked_note([c for c in store.locked if c not in SENSITIVE])
    if note:
        print("\n" + note)


# --------------------------------------------------------------------------- search

def keyword_hits(store, query, categories, include_retired=False):
    """Rank live records by how many query words they match. Key and alias matches count more.

    Returns [(matched, weight, topic, record_id, best_line)] sorted best first, plus the query terms."""
    # Stopwords and single letters only add noise. Keep them if nothing else is left.
    terms = list(dict.fromkeys(w for w in words(query) if w not in STOPWORDS and len(w) > 1)) or words(query)
    require(terms, "Give at least one search word")
    patterns = {t: re.compile(r"(?<![^\W_])" + re.escape(t)) for t in terms}
    hits = []
    for topic, ids in store.visible(include_retired).items():
        if topic.split("/")[0] not in categories:
            continue
        for key in ids:
            meta, body = store.records[key]
            key_text = " ".join(words(topic) + words(" ".join(meta.get("aliases", []))))
            text = fold(body + " " + meta.get("summary", ""))
            in_key = {t for t, p in patterns.items() if p.search(key_text)}
            in_body = {t for t, p in patterns.items() if p.search(text)}
            matched = in_key | in_body
            if not matched:
                continue
            lines = body.splitlines() or [""]
            line = max(lines, key=lambda l: sum(bool(p.search(fold(l))) for p in patterns.values()))
            hits.append((len(matched), 3 * len(in_key) + len(in_body), topic, key, line.strip()))
    hits.sort(key=lambda h: (-h[0], -h[1], h[2]))
    return hits, terms


def strong(hits, terms):
    """Keep only keyword hits that matched at least half the words and the most of any hit.
    Loose one-word matches add noise when fused with semantic ranking."""
    if not hits:
        return []
    best = hits[0][0]
    return [h for h in hits if h[0] == best and best * 2 >= len(terms)]


def ranked(store, query, categories, semantic=False, include_retired=False, limit=20):
    """[(topic, record_id, line, label)] best first, the query terms, and a note on the method used."""
    hits, terms = keyword_hits(store, query, categories, include_retired)
    rows = [(h[2], h[3], h[4], f"{h[0]}/{len(terms)} words") for h in hits]
    if not semantic:
        return rows[:limit], terms, ""
    import semantic as sem
    try:
        fused = sem.hybrid(store, query, categories, strong(hits, terms), include_retired, ROOT)
    except sem.Unavailable as exc:
        return rows[:limit], terms, f"Semantic search unavailable ({exc}); showing keyword results."
    lines = {h[3]: h[4] for h in hits}
    out = []
    floor = float(os.environ.get("MEMORY_SEARCH_MIN_SIMILARITY", "0.30"))
    for topic, key, score, cos, in_kw in fused:
        if not in_kw and cos < floor:
            continue
        meta, body = store.records[key]
        label = f"hybrid {score:.3f}, similarity {cos:.2f}" + (", keyword" if in_kw else "")
        out.append((topic, key, lines.get(key) or hint(meta, body), label))
        if len(out) == limit:
            break
    return out, terms, ""


def search(args, store):
    categories = args.category or [c for c in CATEGORIES if c not in SENSITIVE]
    query = " ".join(args.term)
    rows, terms, note = ranked(store, query, categories, args.semantic, args.include_retired, args.limit + 1)
    more = len(rows) > args.limit
    for topic, key, line, label in rows[:args.limit]:
        print(f"{topic}  {key}  [{label}]\n    {line[:160]}")
    summary = f"{min(len(rows), args.limit)} matches for {' '.join(terms)}{' (more available, raise --limit)' if more else ''}."
    skipped = [c for c in SENSITIVE if c not in categories]
    if skipped:
        summary += f" Skipped sensitive categories: {', '.join(skipped)}. Pass --category to include them."
    if not rows:
        summary += (" No hits does not mean no memory: retry with single words or synonyms, "
                    "or scan the index in `context`.")
    locked = store.locked_note(categories)
    print(f"({' '.join(x for x in (summary, note, locked) if x)})")


def recall(args, store):
    """Auto-recall for a prompt hook: print the few topics that clearly match, or nothing."""
    text = " ".join(args.text)
    if args.stdin_json:
        try:
            text = json.load(sys.stdin).get("prompt", "")
        except ValueError:
            return
    elif not text:
        text = sys.stdin.read()
    if not words(text):
        return
    categories = [c for c in CATEGORIES if c not in SENSITIVE]
    try:
        hits, terms = keyword_hits(store, text, categories)
    except ValueError:
        return
    if args.semantic:
        import semantic as sem
        try:
            fused = sem.hybrid(store, text, categories, strong(hits, terms), False, ROOT)
        except sem.Unavailable:
            fused = None
        if fused is not None:
            floor = float(os.environ.get("MEMORY_RECALL_MIN_SIMILARITY", "0.45"))
            picked = [(t, k) for t, k, _, cos, kw in fused if kw or cos >= floor][:args.limit]
    if not args.semantic or fused is None:
        # Clear matches only: two query words, a word in the topic key or aliases, or a one-word query.
        picked = [(h[2], h[3]) for h in hits if h[0] >= 2 or h[1] >= 3 or len(terms) == 1][:args.limit]
    if not picked:
        return
    print("Possibly relevant personal memory (read with `mem read CATEGORY/KEY`; the request wins):")
    seen = set()
    for topic, key in picked:
        if topic in seen:
            continue
        seen.add(topic)
        meta, body = store.records[key]
        print(f"- {topic}: {hint(meta, body)}")


# --------------------------------------------------------------------------- writes

def register(args):
    require(nonempty(args.name), "Provide a display name")
    actor = {"name": args.name, "type": args.type}
    if args.type == "agent":
        require(nonempty(args.model), "Pass --model (use unknown if you don't know it)")
        actor["model"] = args.model
    path = ROOT / "actors" / (slug(args.id) + ".json")
    require(not path.exists(), f"Actor {args.id} already exists")
    publish(path, json.dumps(actor, ensure_ascii=False, indent=2) + "\n")
    print(path.relative_to(ROOT))


def write_record(meta, text, store):
    path = check_record(meta, text, store.actors)
    publish(ROOT / path, "---\n" + json.dumps(meta, ensure_ascii=False, indent=2) + "\n---\n\n" + text.strip() + "\n")
    print(path)


def add(args, store):
    topic_parts(args.topic)
    heads = set(store.groups.get(args.topic, []))
    parents = args.supersedes or []
    require(not heads or parents or args.alternative,
            f"{args.topic} exists. Read it, then pass --supersedes {' '.join(sorted(heads))} or --alternative")
    require(not args.alternative or heads, "An alternative needs an existing topic")
    if parents:
        require(set(parents) == heads, "Live IDs changed or are missing. Read the topic again and reconsider.")
        require(nonempty(args.because), "A revision needs --because")
    text = args.text if args.text is not None else sys.stdin.read()
    meta = dict(id=uuid.uuid4().hex, topic=args.topic, source=args.source, recorder=args.recorder,
                kind=args.kind, reference=args.ref, effective=args.effective, recorded=today(),
                supersedes=parents)
    for field, value in (("reason", args.because), ("review", args.review), ("summary", args.summary)):
        if value:
            meta[field] = value
    if args.alias:
        meta["aliases"] = args.alias
    write_record(meta, text, store)


def retire(args, store):
    """Retire a topic, optionally folded into another, without deleting its history."""
    topic_parts(args.topic)
    heads = store.groups.get(args.topic)
    require(heads, store.unknown(args.topic))
    require(not store.retired(heads), f"{args.topic} is already retired")
    if args.into:
        topic_parts(args.into)
        require(args.into in store.groups and not store.retired(store.groups[args.into]),
                f"Fold into a live topic. {args.into} is missing or retired.")
    text = args.text or (f"Retired. Folded into {args.into}." if args.into else "Retired. No live fact remains here.")
    meta = dict(id=uuid.uuid4().hex, topic=args.topic, source=args.source or args.recorder,
                recorder=args.recorder, kind="inference", reference=args.ref, effective=args.effective,
                recorded=today(), supersedes=sorted(heads), reason=args.because, retired=True)
    if args.into:
        meta["folded_into"] = args.into
    write_record(meta, text, store)


def read(args, store):
    require(args.topic in store.groups, store.unknown(args.topic))
    heads = store.groups[args.topic]
    print(args.topic, store.status(heads))
    for key in heads:
        if store.records[key][0].get("retired"):
            into = store.records[key][0].get("folded_into")
            print(f"retired{f', folded into {into}' if into else ''}. Use --history for earlier versions.")
    rows = sorted(store.records.items(), key=lambda item: (item[1][0]["recorded"], item[0]))
    for key, (meta, body) in rows:
        if key in heads or (args.history and meta["topic"] == args.topic):
            print("live" if key in heads else "superseded", json.dumps(meta, ensure_ascii=False))
            print(body, end="\n\n")


# --------------------------------------------------------------------------- command line

def parser():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    subs = p.add_subparsers(dest="cmd", required=True)
    subs.add_parser("root", help="Print the store path (for git -C and AGENTS.md)")
    subs.add_parser("actors", help="List registered actors")
    subs.add_parser("check", help="Validate every record, actor and supersede link")
    rev = subs.add_parser("review", help="Topics in conflict or with an open question")
    rev.add_argument("--include-retired", action="store_true")
    ctx = subs.add_parser("context", help="Print the brief an agent loads at the start of a personal task")
    ctx.add_argument("category", nargs="*", metavar="CATEGORY",
                     help=f"Shown in full (default: {' '.join(BRIEF_DEFAULT)}). One of {', '.join(CATEGORIES)}")
    ctx.add_argument("--no-index", action="store_true", help="Skip the one-line index of other topics")
    ctx.add_argument("--include-retired", action="store_true")
    find = subs.add_parser("search", help="Ranked word search over topic keys, aliases and text")
    find.add_argument("term", nargs="+", help="Words. Hyphens, underscores and spaces are equivalent")
    find.add_argument("--limit", type=int, default=20)
    find.add_argument("--category", nargs="+", choices=CATEGORIES,
                      help="Limit to these categories. Sensitive ones are skipped otherwise")
    find.add_argument("--semantic", action="store_true",
                      help="Fuse keyword ranking with local embeddings (needs requirements-semantic.txt)")
    find.add_argument("--include-retired", action="store_true")
    rec = subs.add_parser("recall", help="Auto-recall for prompt hooks: a few clear matches, or nothing")
    rec.add_argument("text", nargs="*", help="Free text. Default: standard input")
    rec.add_argument("--stdin-json", action="store_true", help="Read a hook payload and use its prompt field")
    rec.add_argument("--semantic", action="store_true")
    rec.add_argument("--limit", type=int, default=4)
    lst = subs.add_parser("list", help="Topics with their status and live IDs")
    lst.add_argument("category", nargs="?", choices=CATEGORIES)
    lst.add_argument("--include-retired", action="store_true")
    rd = subs.add_parser("read", help="Print the live record(s) of a topic")
    rd.add_argument("topic")
    rd.add_argument("--history", action="store_true", help="Also print superseded versions")
    reg = subs.add_parser("register", help="Register a person, agent or document")
    reg.add_argument("id")
    reg.add_argument("--type", choices=ACTOR_TYPES, required=True)
    reg.add_argument("--name", required=True)
    reg.add_argument("--model")
    w = subs.add_parser("add", help="Write a new record")
    w.add_argument("topic", help="category/stable-key")
    for flag in ("source", "recorder", "ref"):
        w.add_argument("--" + flag, required=True)
    w.add_argument("--kind", choices=KINDS, required=True)
    w.add_argument("--text", help="Memory text. Default: standard input")
    w.add_argument("--effective", default="unknown", help="YYYY-MM-DD or unknown")
    w.add_argument("--summary", help="Index line, up to 80 characters")
    w.add_argument("--alias", action="append", help="Extra search word or phrase (repeatable)")
    w.add_argument("--review", help="Open question to keep visible")
    mode = w.add_mutually_exclusive_group()
    mode.add_argument("--supersedes", nargs="+", metavar="ID")
    mode.add_argument("--alternative", action="store_true")
    w.add_argument("--because", help="Evidence and reasoning for a revision")
    gone = subs.add_parser("retire", help="Retire a topic, optionally folded into another")
    gone.add_argument("topic")
    gone.add_argument("--into", metavar="TOPIC")
    for flag in ("recorder", "ref", "because"):
        gone.add_argument("--" + flag, required=True)
    gone.add_argument("--source", help="Default: the recorder")
    gone.add_argument("--text")
    gone.add_argument("--effective", default="unknown")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.cmd == "root":
        print(ROOT)
        return
    if args.cmd == "register":
        register(args)
        return
    store = Store()
    if args.cmd == "actors":
        for key, actor in store.actors.items():
            print(key, json.dumps(actor, ensure_ascii=False))
    elif args.cmd == "check":
        gone = sum(store.retired(ids) for ids in store.groups.values())
        locked = sum(store.locked.values())
        print(f"{len(store.records)} valid records, {len(store.groups)} topics ({gone} retired), "
              f"{len(store.actors)} actors" + (f", {locked} locked (encrypted)" if locked else "") + ".")
    elif args.cmd == "add":
        add(args, store)
    elif args.cmd == "retire":
        retire(args, store)
    elif args.cmd == "context":
        for category in args.category:
            require(category in CATEGORIES, f"Unknown category: {category}. Use one of {', '.join(CATEGORIES)}")
        brief(args, store)
    elif args.cmd == "search":
        search(args, store)
    elif args.cmd == "recall":
        recall(args, store)
    elif args.cmd == "read":
        read(args, store)
    else:
        for topic, ids in sorted(store.visible(args.include_retired).items()):
            state = store.status(ids)
            if args.cmd == "list" and args.category and topic.split("/")[0] != args.category:
                continue
            if args.cmd == "review" and state == "recorded":
                continue
            print(f"{state:9} {topic}  {' '.join(sorted(ids))}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"memory: {exc}")
