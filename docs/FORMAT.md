# Record format

Every memory is one Markdown file at `memories/CATEGORY/KEY--ID.md`. A JSON header sits between two `---` lines, and the memory text follows.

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

## Fields

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Random lowercase UUID, 32 hex characters, no hyphens. Also in the file name. |
| `topic` | yes | `category/key`. The key is lowercase words and hyphens, stable per question. |
| `source` | yes | Actor who provided the fact: a person, an agent or a document. |
| `recorder` | yes | Agent or person who wrote the record. A document can't record. |
| `kind` | yes | `quote` (exact words), `statement` (paraphrase), `inference` (an agent's conclusion), `observation` (something seen), `import` (from a file). |
| `reference` | yes | Where to find the evidence: chat, date, message, file, transcript path. |
| `effective` | yes | `YYYY-MM-DD` when the fact became true, or `unknown`. |
| `recorded` | yes | `YYYY-MM-DD` when the record was written (UTC). |
| `supersedes` | yes | IDs of the records this one replaces. Empty for the first version. |
| `reason` | for revisions | Why this record replaces the earlier ones. |
| `summary` | no | 1 to 80 characters. The line shown in the index. |
| `aliases` | no | Extra search words or phrases the text lacks (other languages, nicknames). |
| `review` | no | An open question that stays visible until a new version drops it. |
| `retired` | no | `true` on a retire record. It must supersede every live record of its topic. |
| `folded_into` | no | On a retire record: the live topic that now holds the fact. |

## Rules

- **Live** records are the ones no other record supersedes. A topic normally has one.
- **Conflict:** two or more live records on one topic. Agents present both until someone supersedes them.
- **Review:** the live record carries an open question.
- **Retired:** every live record of the topic is a retire record. Hidden from reads unless `--include-retired`.
- A record can only supersede records of the same topic, and supersede chains can't loop.
- Records are never edited or deleted. `mem check` validates headers, actors, IDs, paths and supersede links.

## Categories

| Category | Holds | In the brief |
|---|---|---|
| `instructions` | Standing requests: «always», «never», «from now on». | In full |
| `preferences` | Stable preferences and working style. | In full |
| `career` | Roles, experience, goals. | One line per topic |
| `projects` | Named projects, decisions and status. | One line per topic |
| `identity` | Sensitive background: health, family, legal, admin. | A count only |

## Actors

One JSON file per actor in `actors/`, named after its ID.

```json
{ "name": "Nightly sweep", "type": "agent", "model": "unknown" }
```

`type` is `person`, `agent` or `document`. Agents also carry `model` (use `unknown` when you don't know it).
