# Agent protocol

This repository is a personal memory shared by every AI agent the owner uses. Read this file before you write anything to it. Reading needs nothing more than the skill in `skills/personal-memory/SKILL.md`.

All commands below go through the skill wrapper, written `mem`:

```sh
MEM=skills/personal-memory/scripts/mem   # or ~/.claude/skills/personal-memory/scripts/mem
$MEM root                                # the checkout, for git -C
```

## Read

1. **Get oriented.** `$MEM context` prints every instruction and preference in full, a one-line index of career and project topics, and only a count for `identity`. Run it at the start of any personal task.
2. **Read a topic.** `$MEM read CATEGORY/KEY`. Add `--history` for the versions it replaced.
3. **Search.** `$MEM search WORDS` ranks topics by how many words match, keys first. No hits is a weak signal: retry with one word or a synonym, and scan the index before you say nothing is stored. With the optional extra installed, `--semantic` also finds paraphrases and other languages.

Before you rely on a record:

- **The current request wins.** If a record looks wrong or stale, say so and ask.
- **Dates matter.** A record holds for its `effective` date. Project status, moods and health change.
- **Conflict** means two live records on one topic. Present both. **Review** means an open question is attached.
- **Identity is sensitive.** `context` and `search` leave it out. Search it only when the task needs it (`--category identity`), and bring back only the exact fact you need.
- **Locked records** are encrypted with git-crypt and this checkout has no key. Say they exist; never guess their content.

## Who writes

The nightly sweep is the default writer. It reads the day's chats and stores durable facts (`prompts/dream-sweep.md`). A weekly cleanup (`prompts/cleanup.md`) tidies the store, and a transcript job archives chats. They run one at a time under a lock (`docs/SCHEDULING.md`). Every other agent is read-only, even when the owner mentions a durable fact in passing: the sweep will catch it. Write only when the owner explicitly asks you to save or correct something.

## What goes in

- Permanent requests: «always», «never», «from now on».
- Corrections to a stored fact.
- Decisions and status changes in named projects.
- Stable preferences the owner states.

Never store passwords, tokens, card or bank numbers, addresses, phone numbers or email addresses. Those belong in a password manager. Also leave out one-off task details, things an agent said rather than the owner, and guesses about feelings or health.

## How to write

1. **Identify yourself.** `$MEM actors`. Reuse your ID, or register once: `$MEM register my-agent --type agent --name "My agent" --model unknown`.
2. **Search before you add.** Then pick one:
   - **Skip** when the fact is already stored.
   - **Supersede** when you update or correct a topic: `--supersedes LIVE-ID... --because "dated evidence"`, with the full replacement text. The old version stays on disk.
   - **Alternative** (`--alternative`) when two accounts disagree and nothing settles it yet.
   - **New topic** only when the fact fits nowhere else. One stable key per question (`projects/garden-shed`). Put a date in the key only for distinct historical facts.
3. **Pick the kind honestly.**

   | kind | when | source |
   |---|---|---|
   | `quote` | the owner's exact words, from a message you saw | `owner` |
   | `statement` | a paraphrase of what the owner said | `owner` |
   | `inference` | your own conclusion; cite the evidence in `--ref` | you |
   | `observation` | something you saw happen (a calendar entry, a file) | you |
   | `import` | a file or export | the document, registered with `--type document` |

4. **Write** with a precise `--ref`, an `--effective` date when known, and a `--summary` of up to 80 characters (the index line). Add `--alias` for words people will search with that the text lacks.

   ```sh
   $MEM add preferences/meeting-times --source owner --recorder my-agent --kind quote \
     --ref "Chat with my-agent, 2026-12-01, message about Friday meetings" \
     --effective 2026-12-01 --summary "No meetings on Friday afternoons" \
     --text "No meetings on Friday afternoons, please."
   ```

   To merge duplicates, write the combined text in the topic you keep, then retire the other: `$MEM retire KEY --into KEPT-KEY --recorder my-agent --ref "..." --because "..."`.

5. **Check and commit** only what you wrote:

   ```sh
   $MEM check
   git -C "$($MEM root)" add memories/CATEGORY/KEY--ID.md   # plus a new actor file, if any
   git -C "$($MEM root)" commit -m "Add preferences/meeting-times"
   ```

   Commit messages carry the topic key and nothing sensitive. Push only when the owner asks. Pull with `git pull --ff-only` and never force. Never publish or copy the repository anywhere else.

6. **Tell the owner** what you saved, with the topic key, so they can correct it.

## Transcripts (optional)

`$MEM transcripts ingest|add|list|search|read|check` archives chats as redacted Markdown under `transcripts/`. A transcript is evidence, not memory. Records can cite one in `--ref`. Search transcripts when memory has nothing on a topic the owner says you discussed.
