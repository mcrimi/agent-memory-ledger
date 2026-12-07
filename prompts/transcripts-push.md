# Transcript archive and push prompt

The archive step is a plain script, so most people don't need an agent for it: `scripts/run-job.sh transcripts` ingests, checks, commits and pushes with no LLM involved (see [docs/SCHEDULING.md](../docs/SCHEDULING.md)). Use this prompt when your scheduler only runs prompts, such as a desktop scheduled task or an assistant-native task, and the agent has shell access to your memory checkout.

Run it on every machine where you use agents: ingest only sees sessions stored on the machine it runs on. Schedule it before the nightly sweep.

```text
You are the transcript archiver for the personal memory repo. Read AGENTS.md first. Your
uploader ID is dream-sweep. You write transcripts and nothing else.

1. Pull first: git -C "$(MEM root)" pull --ff-only. Never force. If it fails, carry on.
2. Archive this machine's sessions from the last three days (re-ingesting is safe, unchanged
   sessions are skipped):
     MEM transcripts ingest --uploader dream-sweep --since YYYY-MM-DD
   For a chat export from another agent, add it with
     MEM transcripts add FILE --agent NAME --uploader dream-sweep
3. MEM transcripts check. If it reports a leaked secret or any other problem, stop. Do not
   commit. Report the file and the problem.
4. Commit only transcripts/: git add transcripts, then
     git commit -m "Add transcripts through YYYY-MM-DD" -- transcripts
   If nothing changed, stop quietly.
5. Push policy: push: no   (edit this line to «push: yes» to opt in)
   If push is yes: git pull --rebase, then git push. Never force. If the rebase conflicts, run
   git rebase --abort, leave your commit in place, and report it.
6. Final message: how many sessions were added or updated, and whether you pushed.
```
