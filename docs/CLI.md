# CLI reference

`memory.py` needs Python 3.8 or later and nothing else. Agents call it through the skill wrapper `skills/personal-memory/scripts/mem`, which finds the checkout through the install symlink or `MEMORY_HOME`.

| Command | What it does |
|---|---|
| `mem context [CATEGORY...] [--no-index] [--include-retired]` | The brief: instructions and preferences in full (or the categories you name), a one-line index of other topics, and a count for identity. |
| `mem search WORDS [--limit N] [--category C...] [--semantic] [--include-retired]` | Ranked word search over keys, aliases, summaries and text. Accent-insensitive. Key matches rank higher. Identity only when named. |
| `mem recall [TEXT] [--stdin-json] [--semantic] [--limit N]` | For prompt hooks. Prints up to four clearly matching topics, or nothing. Never identity. |
| `mem read CATEGORY/KEY [--history]` | Live record(s) of a topic with their headers. `--history` adds superseded versions. Suggests close keys on a typo. |
| `mem list [CATEGORY] [--include-retired]` | Topics with status and live IDs. |
| `mem review` | Topics in conflict or with an open question. |
| `mem add CATEGORY/KEY --source S --recorder R --kind K --ref TEXT [--text TEXT] [--effective DATE] [--summary TEXT] [--alias TEXT]... [--review TEXT] [--supersedes ID... --because TEXT \| --alternative]` | Write a new record. Text comes from `--text` or standard input. An existing topic needs `--supersedes` with all its live IDs, or `--alternative`. |
| `mem retire CATEGORY/KEY --recorder R --ref TEXT --because TEXT [--into TOPIC]` | Retire a topic, optionally folded into another. History stays. |
| `mem check` | Validate every record, actor and supersede link. Reports locked (encrypted) records. |
| `mem actors` | List actors. |
| `mem register ID --type person\|agent\|document --name NAME [--model MODEL]` | Add an actor. |
| `mem root` | Print the store path, for `git -C`. |
| `mem transcripts ingest\|add\|list\|search\|read\|check` | Archive and search chat transcripts (`python3 transcripts.py --help`). |

## Environment

| Variable | Meaning |
|---|---|
| `MEMORY_HOME` | Checkout the wrapper uses, when the skill isn't a symlink into it. |
| `MEMORY_STORE` | Point the CLI at another store, such as `examples/demo`. |
| `MEMORY_SKILL_DIRS` | Folders `install.sh` links the skill into. Default: `~/.claude/skills ~/.agents/skills`. |
| `MEMORY_EMBED_MODEL`, `MEMORY_EMBEDDER`, `MEMORY_*_MIN_SIMILARITY` | Semantic search settings (`docs/SEMANTIC-SEARCH.md`). |

## Transcripts

```sh
mem transcripts ingest --uploader dream-sweep --since 2026-12-01   # Claude Code, Codex and Gemini CLI sessions on this machine
mem transcripts add chat.jsonl --agent my-assistant --uploader dream-sweep
mem transcripts search invoice --context 3
mem transcripts read 0f0e0d0c --users-only
mem transcripts check                                              # headers, uploaders, leaked secrets
```

`add` takes one JSON object per line: `{"role": "user" | "assistant", "text": "...", "ts": "...", "tools": ["..."]}`, with an optional first line `{"meta": {"id", "model", "title", "started"}}`. Any agent can write that format for its own chats. Known secret formats (API keys, tokens, private keys, card numbers, IBANs) are redacted on the way in, and `check` fails if one survives.
