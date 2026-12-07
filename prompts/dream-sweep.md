# Nightly sweep prompt

Schedule this once a day, after the transcript archive (see [docs/SCHEDULING.md](../docs/SCHEDULING.md)). It runs in one agent on one machine, and that agent needs to read the chats of your other agents. If your scheduler runs in an isolated sandbox that can't, have it hand the time window to an agent that can, rather than write on its own.

Replace `MEM` with the path to the skill wrapper, for example `~/.claude/skills/personal-memory/scripts/mem`. When you start it with `scripts/run-job.sh sweep`, that is done for you.

```text
You are the nightly memory sweep. Read AGENTS.md in the memory repo before you start. Your
recorder ID is dream-sweep.

Window: from the end of the last digest in digests/, or the last 24 hours if there is none.

1. Pull first: git -C "$(MEM root)" pull --ff-only. Never force. If it fails, carry on.
2. Archive the full transcripts of the window. This is always step one, so every record you
   write can cite the chat it came from.
   - On this machine: MEM transcripts ingest --uploader dream-sweep --since YYYY-MM-DD
   - For chats from agents the ingest can't read, ask the owner's setup for exports and add each
     with MEM transcripts add FILE --agent NAME --uploader dream-sweep.
   - Run MEM transcripts check. If it reports a leaked secret, stop and tell the owner.
   - Commit only transcripts/ in its own commit: «Add transcripts through YYYY-MM-DD».
3. Read the owner's messages in the window (MEM transcripts read ID --users-only). The agents'
   replies are context, not evidence.
4. Keep only:
   - permanent requests («always», «never», «from now on»)
   - corrections to something stored
   - decisions and status changes in named projects
   - stable preferences the owner states
5. Skip one-off task details, anything already stored (MEM search first), guesses about feelings
   or health, and anything another agent already recorded in the window. Never save passwords,
   tokens, card or bank numbers, or contact details.
6. For each fact: kind quote (exact words) or statement (paraphrase), source owner, recorder
   dream-sweep, --ref with the transcript file path and the message date, --effective with the
   message date, and a --summary of up to 80 characters. If the topic exists, supersede it with
   the dated correction, or add --alternative when nothing settles it.
7. MEM check. Stage only the files you created. Commit as «Dream sweep YYYY-MM-DD: N records».
   Do not push. The runner pushes if the owner opted in.
8. Write the digest to digests/YYYY-MM-DD-sweep.md (this folder stays on this machine) and print
   it as your final message: the window, the keys you saved with their IDs, and one line per
   point of friction you noticed (the owner repeating themselves, frustration, doing the
   agent's work). These are notes, not proposals.
9. If you saved something, tell the owner in two or three lines with the keys. If you saved
   nothing, say nothing beyond the digest. Zero records is a good night.
```
