# Scheduled jobs

**TL;DR:** three jobs keep the memory alive without you. Archive your chats every night, let one agent turn them into records right after, and tidy the store once a week. Jobs commit. They push only if you say so.

## The jobs

| Job | When | What it does | Writes | Pushes |
|---|---|---|---|---|
| **Transcripts** | Nightly, 02:30. On every machine where you use agents | Ingest the sessions on this machine, check for leaked secrets, commit | `transcripts/` | If you opt in (I do) |
| **Nightly sweep** | Nightly, 03:00. On one machine | Archive the day's full transcripts, extract durable records that cite them, write a digest | `transcripts/`, `memories/`, local `digests/` | If you opt in |
| **Weekly cleanup** | Sundays, 04:00. Same machine as the sweep | Fill summaries and aliases, retire duplicates and one-offs, settle or flag conflicts, run `check` | `memories/`, local `digests/` | If you opt in |
| **Check** | On every push (GitHub Actions) | Validate the store | Nothing | No |

The prompts live in `prompts/`: [dream-sweep.md](../prompts/dream-sweep.md), [cleanup.md](../prompts/cleanup.md) and [transcripts-push.md](../prompts/transcripts-push.md). The first two need an LLM. The transcript job doesn't, so `scripts/run-job.sh transcripts` runs it as a plain script. The agent version exists for schedulers that only run prompts.

## Order and the one-writer rule

```mermaid
timeline
    title One night, one week
    02h30 : Transcripts on every machine : commit, push if opted in
    03h00 : Nightly sweep on one machine : archives again (no-op), writes records, digest
    Sunday 04h00 : Weekly cleanup : prunes, merges, flags conflicts
```

- **Transcripts before the sweep.** The sweep cites transcript files as evidence, so the files have to exist first. The sweep archives the window itself as its step one, so it still works when the transcript job didn't run. Re-ingesting an unchanged session does nothing.
- **Sweep before cleanup.** Cleanup works on whatever the sweep wrote during the week.
- **One writer at a time.** The design tolerates parallel writes, because every write is a new file with a random ID. In practice, memories get written by the sweep and, once a week, by the cleanup, both on the same machine and never together. Other machines only add transcripts, which live in paths unique to each session, so their pushes merge without conflicts.
- **Run the sweep and cleanup on one machine.** Two machines sweeping the same chats write the same facts twice.

## Avoid overlapping runs

`scripts/run-job.sh` takes a lock before it does anything. All jobs share it, so a slow sweep makes the cleanup wait instead of colliding with it.

- The lock is a folder at `.git/memory-job.lock` holding the process ID. It sits inside `.git`, so it can never be committed.
- A job waits up to `MEMORY_LOCK_WAIT` seconds (900 by default). After that it logs «another job is running» and exits cleanly.
- If the process that held the lock is gone (a reboot, a crash), the next job removes the stale lock and carries on.
- Every job starts with `git pull --ff-only`, and never forces anything.

If you schedule an agent without the runner, say the same thing in the prompt: pull first, and stop if another run is in progress.

## Pushing

The jobs commit. They never push on their own.

- **Opt in with `MEMORY_PUSH=1`.** Then the runner, after a job succeeds and `check` passes, runs `git pull --rebase` and `git push`. It never uses `--force`. If the rebase hits a conflict, it aborts, leaves your commits in place and tells you.
- **The runner pushes, not the agent.** Headless agents often run in a sandbox without network access, and keeping the push outside the agent means the model never holds your credentials or decides what to publish.
- **It won't push a dirty tree.** If a job leaves uncommitted changes, the runner prints them, exits with status 3 and pushes nothing.
- **Which jobs to opt in.** I push transcripts, so another machine and my backups see them. I leave the sweep and cleanup local for the first weeks and read their digests, then turn pushing on. A private repo is the minimum for pushing anything. For transcripts and identity records, [encrypt them first](ENCRYPTION.md), and unlock the key on the machine that runs the jobs.

Native schedulers that can't use the runner (a desktop or cloud task) follow the `Push policy` line in the prompt. Edit it before you schedule the task.

## Digests

The sweep and the cleanup write a short digest to `digests/` and print it as their final message. The folder is gitignored, so it stays on that machine. Read it in the morning. It lists what was saved, with the topic keys, and what annoyed you: a question you had to repeat, a correction. Those lines are the best source of ideas for new instructions.

## Set up a scheduler

Pick one. In each case the job is the same line: `scripts/run-job.sh sweep`, `cleanup`, `transcripts` or `check`. Everything below is copy-paste, with `~/my-memory` as your checkout.

First test by hand, once per job:

```sh
cd ~/my-memory
MEMORY_AGENT=claude scripts/run-job.sh sweep      # or codex, gemini
```

### cron (Linux, and macOS if you prefer it to launchd)

`scripts/schedule-example.crontab` is a ready crontab. Edit the two paths, then:

```sh
mkdir -p ~/my-memory/digests
crontab -e        # paste the contents of scripts/schedule-example.crontab
```

cron starts with a nearly empty environment, so the `PATH` line at the top matters. Find your folders with `command -v claude git python3`. The agent CLI must already be logged in as the same user.

### launchd (macOS)

Save as `~/Library/LaunchAgents/memory.sweep.plist`, replacing `YOU`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>memory.sweep</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/sh</string>
    <string>/Users/YOU/my-memory/scripts/run-job.sh</string>
    <string>sweep</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin:/Users/YOU/.local/bin</string>
    <key>MEMORY_AGENT</key><string>claude</string>
    <key>MEMORY_PUSH</key><string>1</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>/Users/YOU/my-memory/digests/launchd.log</string>
  <key>StandardErrorPath</key><string>/Users/YOU/my-memory/digests/launchd.log</string>
</dict>
</plist>
```

Load it with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/memory.sweep.plist`. Make one plist per job: change the label and the job argument, and for the weekly cleanup add `<key>Weekday</key><integer>0</integer>` (Sunday) to the interval. The Mac has to be awake at that time. A run missed during sleep is not replayed by cron, and launchd runs it at wake.

### Windows

Use WSL (see the README). Inside WSL, use cron: `sudo service cron start`, then the crontab above. To start it from Windows, open Task Scheduler, create a daily task, and set the action to `wsl.exe` with the arguments `-- sh ~/my-memory/scripts/run-job.sh sweep`.

### Which headless flags the runner uses

I checked these against each tool's current docs in December 2026. They move fast, so run `--help` after an update. `MEMORY_AGENT_ARGS` replaces the defaults without editing the script.

| Agent | Command the runner executes | Why |
|---|---|---|
| Claude Code | `claude -p "PROMPT" --permission-mode dontAsk --allowedTools "Read,Write,Edit,Bash(git *),Bash(python3 *),Bash(*/mem *)"` | `-p` (`--print`) runs once and exits. `dontAsk` denies anything not pre-approved, so an unattended run can't wait on a prompt, and the allow-list covers only files, git and the memory CLI. `--dangerously-skip-permissions` also works but is meant for sandboxes. |
| Codex | `codex exec --sandbox workspace-write "PROMPT"` | `exec` is the non-interactive mode. `workspace-write` lets it edit the checkout. `--full-auto` was removed in 0.147. The sandbox has no network by default, which suits a job where the runner pushes. Add `--skip-git-repo-check` only outside a repo. |
| Gemini CLI | `gemini -p "PROMPT" --approval-mode=yolo` | `-p` runs headless. `--approval-mode=yolo` approves every tool call and enables the sandbox by default, and replaces the deprecated `--yolo`. The runner sets `GEMINI_CLI_TRUST_WORKSPACE=true` so a headless run doesn't stop on the folder-trust check. |

All three need to be logged in as the user the scheduler runs as, or have their API key in the environment.

### Claude Code scheduled tasks

Claude Code has two built-in schedulers, and both start a fresh session per run.

- **Desktop task (my pick for the sweep).** In the Claude Code desktop app, open **Scheduled**, click **New task**, and make it local (Advanced settings, «Only on this computer»), so it can read your files and the other agents' sessions. Paste the text block from `prompts/dream-sweep.md`, replace `MEM` with your wrapper path, set the folder to `~/my-memory`, and choose **Daily** at 03:00. It runs only while the app is open and the computer is awake. Turn on «Keep computer awake» if the machine sleeps overnight. The form's minimum interval is one hour, which suits a nightly job.
- **Cloud task.** `/schedule` in a session creates one that runs on Anthropic's infrastructure with a fresh clone of your repo, even with your laptop off. It can't see transcripts on your machine, so use it for the weekly cleanup, and give it the repository and `Push policy: push: yes` if you want it to push (it works on a clone, so it has to). It's a research preview, so check the current limits.

For both, put the lock and pull rules into the prompt, since there's no runner: «Pull first. If another run is in progress, stop.»

### ChatGPT and other assistant-native tasks

In ChatGPT, open **Scheduled** in the sidebar, choose **New task**, and paste the cleanup prompt with a weekly time, or ask in a chat: «Schedule this every Sunday at 4 am.» Plan limits on active tasks apply (3 on Free, 5 on Plus, 15 on Pro at the time of writing). These tasks run in OpenAI's environment, which can't reach a git repo on your computer or its transcripts. They work only if the assistant has a connector to your repository. Where it doesn't, use one of the local options above, and keep these assistants as readers: paste `mem context` into their custom instructions.

The same applies to any assistant with a built-in scheduler. If it can't run a shell command in your checkout, it can't run these jobs.

### GitHub Actions: only for `check`

Actions run on GitHub's machines, with no access to your chats and no logged-in agent. That makes them right for the non-LLM job and wrong for the sweep. Copy `ci/github-actions-memory-check.yml` to `.github/workflows/check.yml` in your private memory repo. It runs `memory.py check` and `transcripts.py check` on every push and once a week. It needs no secrets. With git-crypt on, the runner has no key and reports encrypted records as locked, which is what you want.

Don't put an LLM job in Actions unless you're happy storing an API key as a repository secret and sending your memory to that API from a CI runner.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Nothing ran | Run the job by hand first. In cron, add the full `PATH`. In launchd, check `digests/launchd.log`. |
| `claude is not installed or not on PATH` | The scheduler's `PATH` differs from your shell. Add the folder `command -v claude` prints. |
| The agent stops on a permission | Headless runs deny what isn't allowed. Widen `MEMORY_AGENT_ARGS` by one tool at a time. |
| Exit status 3 | The job left uncommitted changes. Run `git status`, commit or discard, and the next run continues. |
| «pull --rebase hit a conflict» | Two machines changed the same file. Your commits are safe. Resolve by hand, then `git push`. |
| `mem check` fails after a job | Read the error, fix or supersede the record, and rerun. Nothing is pushed while `check` fails. |
| Locked records during the sweep | The machine has no git-crypt key. Run `scripts/encrypt.sh unlock KEYFILE` there. |
