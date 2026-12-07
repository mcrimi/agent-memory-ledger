---
name: personal-memory
description: The owner's personal memory, shared by all their AI agents, with provenance on every record. Holds standing instructions, preferences, career history, named projects and sensitive personal background (health, family, legal). Check it before you answer or draft anything that depends on who the owner is or what they already decided, even when they don't mention memory - messages in their voice, CVs and applications, money and paperwork, family or travel plans, their projects and past decisions, «what do you know about me». If you are about to give a generic answer to a personal question, search first. Also use it when they say «remember this», «save that» or correct a stored fact. Read-only in normal work - the nightly sweep writes, other agents write only when the owner explicitly asks. Not for code notes.
---

# Personal memory

A git repository of Markdown records, shared by all the owner's agents and run by a small CLI. Each record names its source (who said it), its recorder (which agent wrote it) and the kind of evidence. Old versions are never overwritten.

Every command goes through this skill's wrapper, which finds the checkout:

```sh
MEM=~/.claude/skills/personal-memory/scripts/mem   # or wherever this skill is installed
git -C "$($MEM root)" pull --ff-only               # never force; if it fails, carry on with what you have
```

## Read

1. **Get oriented.** `$MEM context` prints the owner's instructions and preferences in full, then one line per career and project topic, and only a count for identity. Run it at the start of any personal task. Follow the instructions, and scan the index for topics related to the request.
2. **Read a topic.** `$MEM read CATEGORY/KEY`. Add `--history` for earlier versions.
3. **Search.** `$MEM search WORDS` takes any words, treats `-`, `_` and spaces the same, ignores accents, and ranks by matches. No hits does not mean no memory: retry with single words or synonyms, and check the index before you say nothing is stored. `--semantic` adds meaning-based matching when the optional extra is installed.

Before you rely on what you read:

- The current request wins. If a record looks wrong, tell the owner.
- Dates matter. A mood, health or project fact holds for its `effective` date.
- `conflict` means two live versions: present both. `review` is an open question.
- Identity is sensitive. Search it only when the task needs it (`$MEM search WORDS --category identity`), and bring back only the exact fact.

## Write

Only when the owner explicitly asks you to save or correct something. Read `$($MEM root)/AGENTS.md` before your first write. In short:

1. `$MEM actors`, then reuse your ID or `$MEM register your-id --type agent --name "Your name" --model unknown`.
2. `$MEM search` first. Skip, supersede (`--supersedes LIVE-ID --because "..."`), add an `--alternative`, or create a new topic only if nothing fits.
3. Pick the kind honestly: `quote` (their exact words), `statement` (paraphrase), `inference` (your conclusion, you as source), `import` (a document as source).
4. `$MEM add CATEGORY/KEY --source owner --recorder your-id --kind quote --ref "where you saw it" --effective YYYY-MM-DD --summary "index line" --text "..."`
5. `$MEM check`, then `git add` only your new file and commit with a neutral message. Push only if the owner asks.
6. Tell the owner the topic key you saved, so they can correct it.

Never store passwords, tokens, card or bank numbers, addresses, phone numbers or email addresses.

## Past conversations

If the repository has `transcripts/`, `$MEM transcripts search WORDS --context 3` finds earlier chats, and `$MEM transcripts read ID --users-only` shows what the owner said. Use it when memory has nothing on a topic the owner says you discussed.
