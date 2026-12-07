<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="Agent Memory Ledger: one personal memory for every AI agent you use" src="assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab.svg">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-brightgreen.svg">
  <a href="#tests"><img alt="Tests: 37 passing" src="https://img.shields.io/badge/tests-37%20passing-brightgreen.svg"></a>
</p>

Your AI agents forget you between chats, and each one remembers different things. This template gives all of them one shared memory: a private GitHub repository of small text files, one fact per file, each saying who said it and when. Any agent that can run a command can read it, and you can read it too.

## Quick start

You need a free [GitHub](https://github.com) account and an AI agent that can run commands on your computer, such as Claude Code, Codex, Gemini CLI or Cursor. No git knowledge needed.

**Option 1: let your agent do it (easiest).** Copy the prompt in [prompts/setup.md](prompts/setup.md) and paste it into your agent. It creates your private copy, installs everything and asks you three questions about what to remember.

**Option 2: one command.** If you have the [GitHub CLI](https://cli.github.com) logged in, open a terminal and run:

```sh
curl -fsSL https://raw.githubusercontent.com/mcrimi/agent-memory-ledger/main/install.sh | sh -s -- --create my-memory
```

That creates a **private** repository called `my-memory` in your account, downloads it to `~/my-memory` and connects it to your agents.

**Option 3: by hand.**

1. At the top of this page, click the green **Use this template** button, then **Create a new repository**. A template is a starting point: GitHub makes a fresh copy in your account, with no link back to this one.
2. Give it a name such as `my-memory` and choose **Private**. Your memory never belongs in a public repository.
3. In a terminal, run this with your GitHub user name in place of `YOU`:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/mcrimi/agent-memory-ledger/main/install.sh | sh -s -- YOU/my-memory
   ```

4. Open your agent and say: «Read AGENTS.md in ~/my-memory and help me seed my memory.»

<details>
<summary><b>On Windows</b></summary>

Use WSL, which runs Linux inside Windows. Open PowerShell as administrator, run `wsl --install`, restart, open **Ubuntu** from the Start menu, and follow the steps above inside it. Install your agent inside WSL too, so it sees the same files. Native Windows works for reading (`python skills\personal-memory\scripts\mem context`), but `install.sh` needs a Unix shell.

</details>

## Everyday use

Talk to your agent normally. These are the phrases that matter:

| You say | What happens |
|---|---|
| «Remember that I never take calls before 9:30.» | The agent saves it now, with your exact words and today's date. |
| «What do you know about my garden project?» | The agent reads the topic and tells you, with dates. |
| «That's out of date, the race moved to May.» | A new version replaces the old one. The old one stays in the history. |
| «Draft a reply to my landlord.» | The agent checks your writing instructions and relevant facts first, without being asked. |
| «What did you save last night?» | The nightly sweep's digest: what it stored, and from which chat. |
| «Forget the book club topic.» | The topic is retired. Nothing is deleted, so you can bring it back. |

You don't need to say «remember» for most things. Once a night, one agent reads the day's chats and saves what lasts: standing requests, corrections, decisions in your projects, stable preferences. Everything else stays read-only.

## How it works

```mermaid
flowchart LR
    subgraph Agents["Your agents, any vendor"]
        direction TB
        A1["Chat agent"]
        A2["Coding agent"]
        A3["Assistant"]
    end
    R[("Private git repo<br/>one Markdown file per fact")]
    T["Today's chats"]
    S["Nightly sweep<br/>one agent, once a day"]

    R ==>|"read: mem context, search, read"| Agents
    Agents -.->|"you talk to them"| T
    T --> S
    S -->|"write: new records, one commit"| R
```

- **Reading.** At the start of a personal task the agent loads a short brief: your instructions and preferences in full, one line per project and career topic, and only a count of sensitive topics. Seeing the map makes it search before it answers.
- **Writing.** One nightly sweep writes. Other agents write only when you ask.
- **Changing.** Nothing is edited in place. A correction is a new file that points to the one it replaces:

```mermaid
flowchart LR
    v1["v1 · quote · 2026-11-20<br/>No meetings on Friday afternoons."]
    v2["v2 · quote · 2026-12-01 · live<br/>No meetings on Friday afternoons,<br/>and nothing before 9:30."]
    v1 -->|"superseded by<br/>reason: owner added the 9:30 rule"| v2
    style v1 stroke-dasharray: 4 3
```

## What a memory looks like

One file per fact, in `memories/preferences/meeting-times--281db858a6f049b786d55052aebcccc4.md`:

```markdown
---
{
  "id": "281db858a6f049b786d55052aebcccc4",
  "topic": "preferences/meeting-times",
  "source": "owner",
  "recorder": "dream-sweep",
  "kind": "quote",
  "reference": "Chat with the calendar assistant, 2026-12-01, correction after an early invite",
  "effective": "2026-12-01",
  "recorded": "2026-12-07",
  "supersedes": ["74e830f416f94ad8b1a3a6d46f293477"],
  "reason": "The owner added the 9:30 rule on 2026-12-01",
  "summary": "No meetings on Friday afternoons or before 9:30"
}
---

No meetings on Friday afternoons, and nothing before 9:30 any day.
```

| Field | Answers |
|---|---|
| `topic` | What is this about? One stable key per question. |
| `source` · `recorder` | Who said it, and which agent wrote it down. |
| `kind` | How solid is it? Your exact words (`quote`), a paraphrase, an agent's inference, or an import from a file. |
| `reference` | Where can I check? Precise enough to find the original message. |
| `effective` · `recorded` | When it became true, and when it was saved. |
| `supersedes` · `reason` | What it replaces, and why. |
| `summary` | The line agents see in the index. |

The full spec is in [docs/FORMAT.md](docs/FORMAT.md). Five categories keep things findable: `instructions`, `preferences`, `career`, `projects` and `identity` (health, family, legal; hidden unless a task needs it).

## Why this design

I use more than one AI agent, and none of them shared what they learned about me. Vendor memory stays inside one product, and memory frameworks need a server, a vector database and an LLM in the write path. Plain files in git work with every agent, cost nothing to run, and let me audit every fact. The full reasoning, nine alternatives compared and an honest list of drawbacks are in **[docs/WHY.md](docs/WHY.md)**.

| | This repo | Built-in memory (ChatGPT, Claude) | Memory frameworks (mem0, Letta, Zep) |
|---|---|---|---|
| Works across vendors | Yes | No | Through their API |
| Source and history per fact | Yes | No | Partly (Graphiti tracks validity and episodes) |
| You can read and edit it | Text files | Settings page | Database |
| Runs on | git + Python | Their cloud | Server, LLM, vector or graph DB |
| Setup | Minutes | None | A service to deploy and run |
| Finds paraphrases | With the optional extra | Yes | Yes |

## Recommended scheduled jobs

Three jobs keep the memory alive without you. Chats get archived every night, one agent turns them into records right after, and the store gets tidied once a week.

```mermaid
timeline
    title One night, one week
    02h30 : Transcripts on every machine : commit, push if you opt in
    03h00 : Nightly sweep on one machine : writes records and a digest
    Sunday 04h00 : Weekly cleanup : prunes, merges, flags conflicts
```

| Job | Runs | Writes | Needs an LLM |
|---|---|---|---|
| Transcripts | Nightly, before the sweep | `transcripts/` | No |
| Nightly sweep | Nightly | `memories/`, a local digest | Yes |
| Weekly cleanup | Weekly | `memories/`, a local digest | Yes |

`scripts/run-job.sh` runs each one with a lock, so two jobs never write at once. Jobs commit. They push only if you set `MEMORY_PUSH=1`, and never force. Copy-paste setup for cron, launchd, Claude Code, Codex, Gemini CLI and assistant schedulers is in [docs/SCHEDULING.md](docs/SCHEDULING.md).

## Try the demo

A fictional store ships in [examples/demo](examples/demo) with every state a topic can be in:

```sh
git clone https://github.com/mcrimi/agent-memory-ledger && cd agent-memory-ledger
MEMORY_STORE=examples/demo python3 memory.py context
MEMORY_STORE=examples/demo python3 memory.py read preferences/meeting-times --history
```

## Advanced

<details>
<summary><b>Encryption at rest</b> (opt-in, git-crypt)</summary>

A private repo is readable by GitHub and by any token with access to your account. For health, family and transcripts I want one more layer:

```sh
scripts/encrypt.sh init                      # encrypts memories/identity and transcripts
git commit -m "Encrypt identity and transcripts"
scripts/encrypt.sh export-key ~/memory.key   # keep it in your password manager
scripts/encrypt.sh unlock ~/memory.key       # on each machine that needs those records
```

GitHub sees ciphertext. Unlocked checkouts see plain text, so search and the sweep keep working. Locked checkouts skip those records and say so. File names and commit messages stay visible, and a key can't be revoked. Details and alternatives (age, SOPS) in [docs/ENCRYPTION.md](docs/ENCRYPTION.md).

</details>

<details>
<summary><b>Semantic search</b> (opt-in, local embeddings)</summary>

```sh
pip install -r requirements-semantic.txt
mem search --semantic running race next spring   # finds projects/half-marathon
```

A small multilingual model runs on your machine, and its ranking is fused with the keyword ranking (Reciprocal Rank Fusion). The core stays dependency-free. See [docs/SEMANTIC-SEARCH.md](docs/SEMANTIC-SEARCH.md).

</details>

<details>
<summary><b>Hooks: load memory automatically</b></summary>

`./install.sh --hooks` makes Claude Code run `mem context` at the start of every session and `mem recall` on every message, which adds up to four clearly matching topics or nothing. Other harnesses: [hooks/README.md](hooks/README.md).

</details>

<details>
<summary><b>The nightly sweep, weekly cleanup and transcript archive</b></summary>

[prompts/dream-sweep.md](prompts/dream-sweep.md) archives the day's full transcripts first, then stores only durable facts that cite them, in one neutral commit, and leaves a short digest. Zero records is a good night. [prompts/cleanup.md](prompts/cleanup.md) fills summaries and aliases, retires duplicates and one-offs, and flags conflicts. In its default mode it applies the safe changes and proposes the rest. [prompts/transcripts-push.md](prompts/transcripts-push.md) is the transcript job as a prompt. Scheduling: [docs/SCHEDULING.md](docs/SCHEDULING.md).

</details>

<details>
<summary><b>Chat transcripts</b> (optional)</summary>

`mem transcripts ingest` archives Claude Code, Codex and Gemini CLI sessions as compact Markdown under `transcripts/`, with known secret formats redacted. Records can cite a transcript as evidence, and agents can search old chats when memory has nothing. Encrypt `transcripts/` if you use it.

</details>

<details>
<summary><b>CLI reference</b></summary>

| Command | What it does |
|---|---|
| `mem context` | The brief: instructions and preferences in full, an index of the rest, a count for identity |
| `mem search WORDS` | Ranked word search; `--semantic`, `--category identity` |
| `mem recall TEXT` | A few clear matches for a prompt hook, or nothing |
| `mem read CATEGORY/KEY` | The live record; `--history` for earlier versions |
| `mem add CATEGORY/KEY ...` | A new record; `--supersedes ID --because` or `--alternative` for existing topics |
| `mem retire CATEGORY/KEY` | Retire a topic, optionally `--into` another |
| `mem list` · `mem review` | Topics; conflicts and open questions |
| `mem check` | Validate everything |
| `mem actors` · `mem register` | Who can be a source or recorder |
| `mem transcripts ...` | Archive and search chats |

Full reference: [docs/CLI.md](docs/CLI.md). Agent rules for writing: [AGENTS.md](AGENTS.md).

</details>

<details>
<summary><b>Repository layout</b></summary>

```
AGENTS.md                  rules for agents that read and write
memory.py                  the CLI (Python 3.8+, standard library only)
semantic.py                optional hybrid search
transcripts.py             optional chat archive
install.sh                 links the skill for your agents, optional hooks
actors/                    one JSON per person, agent or document
memories/                  instructions/ preferences/ career/ projects/ identity/
skills/personal-memory/    SKILL.md and the mem wrapper
prompts/                   setup, nightly sweep, weekly cleanup, transcript archive
hooks/                     session-start and per-prompt hooks
scripts/encrypt.sh         opt-in git-crypt setup
scripts/run-job.sh         runs a scheduled job with a lock, optional push
scripts/schedule-example.crontab  a ready crontab
examples/demo/             a fictional store to try things on
docs/                      why, format, CLI, encryption, semantic search, scheduling
tests/                     python3 -m unittest discover tests
ci/                        GitHub Actions workflows, ready to enable
```

</details>

## Tests

```sh
python3 -m unittest discover tests
```

The encryption tests run when `git-crypt` is installed. The real-model semantic test runs with `MEMORY_TEST_FASTEMBED=1` and fastembed installed. To run them on every push in your copy, move `ci/github-actions-tests.yml` to `.github/workflows/tests.yml`.

## License

[MIT](LICENSE). Use it, fork it, change it. Keep your own memory private.
