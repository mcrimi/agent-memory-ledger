# Why I built it this way

**TL;DR:** I use more than one AI agent, and none of them shared what they learned about me. Vendor memory stays inside one product. Memory frameworks need a server, a vector database and an LLM in the write path. I wanted something every agent can read with a shell, that I can read with a text editor, and that tells me where each fact came from. Plain Markdown in a private git repo, a small CLI and one nightly writer turned out to be enough.

## The problem

Storing facts is easy. The hard part is getting an agent to know what exists and to look before it answers. A model can't search for something it doesn't know is there. Most of the design below follows from that.

The second problem is trust. When an agent says «you prefer morning meetings», I want to know who said it, when, and whether I've changed my mind since. A memory that can't answer those questions slowly goes stale, and I stop believing it.

## The design choices

**Plain Markdown in git.** Each record is a small file: a JSON header and a few lines of text. I can read it, grep it, diff it and fix it by hand. Git gives me history, backups, sync between machines and review for free, and the format will outlive any tool built on top of it. Every agent that can run a shell command can use it, with no server to keep alive.

**Provenance on every record.** Each record names its `source` (who said it: me, an agent, a document), its `recorder` (the agent that wrote it), its `kind` of evidence (my exact words, a paraphrase, an agent's inference, an import) and a `reference` precise enough to find the original. An agent can weigh «the owner said this on 1 December» very differently from «an agent guessed this from a calendar».

**Append-only, with supersede.** No record is ever edited. A correction is a new file that names the record it replaces and says why. The latest version is what agents see, and `--history` shows the whole trail. When two accounts disagree and nothing settles it, both stay live as a `conflict` until I decide. Parallel writers can't overwrite each other, because every write is a new file with a random ID.

**One nightly writer.** In normal work every agent is read-only. One scheduled sweep reads the day's chats and stores the durable facts: standing requests, corrections, project decisions, stable preferences. Other agents write only when I explicitly ask. This keeps duplicates and contradictions down, and stops a chatty agent from filling the store with one-off details.

**An index that nudges the model to search.** `mem context` loads my instructions and preferences in full, then one short line per topic for everything else. With the map in front of it, the agent sees that `projects/garden-shed` exists and reads it when the conversation turns to the garden. Hooks load that brief at the start of each session, and `mem recall` adds the few topics that clearly match each message.

**Keywords first, embeddings optional.** At a few hundred topics, a ranked word search plus the index covers almost every lookup, with zero dependencies. Embeddings help with paraphrases and other languages, so they're there as an opt-in (`docs/SEMANTIC-SEARCH.md`), fused with the keyword ranking and kept out of the core.

**Agent- and harness-agnostic.** The skill is a Markdown file and the CLI is one Python script with no dependencies. Claude Code, Codex, Gemini CLI, Cursor or any agent with a shell reads the same store. Switching vendors costs nothing.

**Sensitive by category.** Health, family and legal facts live in `identity/`. The brief shows only a count, search skips it unless named, and you can encrypt it with git-crypt (`docs/ENCRYPTION.md`).

## Alternatives

I looked at these before building my own, and some of them are the better choice for other needs. Facts checked in December 2026; these products change quickly.

| Option | What it is | Where it shines | Why I didn't pick it |
|---|---|---|---|
| **ChatGPT memory** | Saved memories plus «reference chat history». Since June 2026 a background process («dreaming») synthesises memory from past chats, with a readable summary page. | Zero setup. Good recall of everyday context inside ChatGPT. | Lives inside one product. No per-fact source or history I can audit, and features vary by plan and region. |
| **Claude memory** | Memory generated from chats, stored as topics, viewable and editable. Import and export exist and are labelled experimental. | Zero setup, editable, project-scoped. | Lives inside one product. Anthropic says it focuses on work topics and may drop personal details. |
| **Claude Code `CLAUDE.md` and auto memory** | Markdown files loaded at session start. Auto memory keeps a `MEMORY.md` index (first 200 lines or 25 KB loaded) plus topic files. | Same idea as this repo for one tool: files and an index. | Scoped to Claude Code and to a project. No provenance or shared writer. This repo plugs into it through the skill and hooks. |
| **mem0** | Open-source memory layer (Apache-2.0) plus a hosted platform. An LLM extracts memories; search mixes semantic, BM25 and entity signals. | Apps that need per-user memory at scale, with an API. | Needs an LLM, an embedder and a vector store in the write path. Graph memory and background consolidation are platform-only since v3. |
| **Letta (formerly MemGPT)** | Agent framework with in-context memory blocks and searchable archival memory. | Building your own long-running agents with self-edited memory. | The memory belongs to agents that run on Letta. My agents come from different vendors. |
| **Zep and Graphiti** | Graphiti (Apache-2.0) builds temporal knowledge graphs: facts with validity windows, superseded rather than deleted, traced back to source episodes. Zep is the enterprise platform around it. | Rich, changing facts across many entities, with point-in-time queries. | Closest in spirit (time and provenance), but it needs a graph database, an LLM and an embedder. Heavy for one person. |
| **MCP memory server** | Reference server from the Model Context Protocol project: entities, relations and observations in a local JSONL file. | Any MCP client can use it in a minute. | No sources, dates, versions or sensitivity levels. The file isn't meant to be read or edited by hand. |
| **Basic Memory** | Local-first Markdown notes with an MCP server and a link graph (AGPL-3.0). | People who want a notes-style knowledge base their agents can read and write. | Built around notes rather than evidence. No supersede chain or per-record provenance. |
| **Vector database and RAG** | Chunk, embed and retrieve by similarity (Chroma, LanceDB, pgvector, FAISS...). | Large document collections. | No notion of «current» versus «replaced». Adds a model and an index to maintain. At personal scale the index is the cheap part and the quality comes from curation. |
| **Obsidian or any notes app** | Markdown vault, human-first. | Thinking and writing. Agents can read the files. | No schema, provenance or rules on who writes. It works well next to this repo as a source the sweep reads. |

## Advantages

- **Portable.** One store for every agent, from any vendor. Leaving a vendor costs nothing.
- **Auditable.** Every fact has a source, a recorder, a kind of evidence, a reference and a date. `--history` shows what changed and why.
- **Readable and fixable by a person.** Plain files, a text editor and git are all you need.
- **Cheap and durable.** No server, no database, no API keys. Python's standard library and git.
- **Safe defaults.** Read-only by default, one writer, sensitive category hidden, secrets never stored, optional encryption at rest.
- **Built for the real bottleneck.** The index and the hooks make agents look before they answer.

## Disadvantages

- **Needs a shell.** Agents without command access (most mobile chat apps) can't read it directly. You can paste `mem context` into their custom instructions as a workaround.
- **Setup takes a few minutes.** A private repo, an install script and a scheduled sweep. The setup prompt helps, but it isn't a toggle in settings.
- **Next-day memory.** The sweep runs nightly, so a fact you mention today shows up tomorrow, unless you ask an agent to save it now.
- **The sweep needs to see the chats.** It works best in a harness that can read the transcripts of your other agents. Where none can, you archive chats with `transcripts.py` or save facts on request.
- **An LLM decides what to keep.** The sweep can miss a fact or save a weak one. Provenance makes mistakes easy to spot and fix, and the cleanup prompt keeps the store tidy, but someone still reviews.
- **Keyword search misses paraphrases.** The index and aliases cover most of it. The semantic extra covers the rest, at the cost of a ~220 MB model.
- **Metadata is visible.** Even with encryption, file names, topic keys and commit messages stay readable to whoever can see the repo. Keep keys neutral.
- **Scale.** Designed for hundreds to a few thousand topics. Beyond that, a database and a real retrieval stack start to pay off.

## Sources

- ChatGPT: [Memory in ChatGPT](https://help.openai.com/en/articles/8590148-memory-in-chatgpt), [Dreaming: Better memory for a more helpful ChatGPT](https://openai.com/index/chatgpt-memory-dreaming/) (4 June 2026)
- Claude: [chat search and memory](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context), [import and export your memory](https://support.claude.com/en/articles/12123587-import-and-export-your-memory-from-claude)
- Claude Code: [How Claude remembers your project](https://code.claude.com/docs/en/memory), [hooks reference](https://code.claude.com/docs/en/hooks)
- mem0: [repository](https://github.com/mem0ai/mem0), [platform vs open source](https://docs.mem0.ai/platform/platform-vs-oss), [v3 migration](https://docs.mem0.ai/migration/oss-v2-to-v3)
- Letta: [context hierarchy](https://docs.letta.com/v1-sdk/memory/context-hierarchy/index.md), [archival memory](https://docs.letta.com/v1-sdk/memory/archival-memory/index.md)
- Graphiti: [repository](https://github.com/getzep/graphiti)
- MCP memory server: [README](https://github.com/modelcontextprotocol/servers/blob/main/src/memory/README.md)
- Basic Memory: [repository](https://github.com/basicmachines-co/basic-memory)
- Reciprocal Rank Fusion: [Cormack, Clarke and Büttcher, SIGIR 2009](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf)
