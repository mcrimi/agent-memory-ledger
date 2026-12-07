#!/bin/sh
# Run one scheduled memory job safely. Usage: scripts/run-job.sh JOB
#
#   transcripts        archive this machine's agent sessions (no LLM): ingest, check, commit
#   sweep              nightly sweep, runs prompts/dream-sweep.md in a headless agent
#   cleanup            weekly cleanup, runs prompts/cleanup.md
#   transcripts-agent  the transcript job as an agent prompt (prompts/transcripts-push.md)
#   check              validate the store, no LLM, writes nothing
#
# Every job takes the same lock, so two jobs never write at once, and starts with git pull --ff-only.
# Jobs commit. The runner pushes only when MEMORY_PUSH=1, with pull --rebase and never --force.
#
# Settings (environment):
#   MEMORY_HOME        checkout to use (default: the repo this script lives in)
#   MEMORY_AGENT       claude (default), codex or gemini
#   MEMORY_AGENT_ARGS  replace the default flags for that agent
#   MEMORY_PUSH        1 to push after a successful job
#   MEMORY_LOCK_WAIT   seconds to wait for another job to finish (default 900)
#   MEMORY_UPLOADER    actor ID for transcripts (default dream-sweep)
set -eu

die() { printf 'run-job: %s\n' "$*" >&2; exit 1; }
log() { printf '%s run-job: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

job=${1:-}
[ -n "$job" ] || { sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
here=$(cd "$(dirname "$0")/.." && pwd -P)
repo=${MEMORY_HOME:-$here}
repo=$(cd "$repo" && pwd -P) || die "no such checkout: $repo"
cd "$repo"
[ -f memory.py ] || die "$repo has no memory.py"
git rev-parse --git-dir >/dev/null 2>&1 || die "$repo is not a git checkout"
mem="$repo/skills/personal-memory/scripts/mem"

case "$job" in
  transcripts|check) prompt="" ;;
  sweep) prompt=prompts/dream-sweep.md ;;
  cleanup) prompt=prompts/cleanup.md ;;
  transcripts-agent) prompt=prompts/transcripts-push.md ;;
  *) die "unknown job: $job" ;;
esac

# One lock per checkout, inside .git so it is never committed. mkdir is atomic on every system.
lock="$(git rev-parse --absolute-git-dir)/memory-job.lock"
wait=${MEMORY_LOCK_WAIT:-900}
waited=0
while ! mkdir "$lock" 2>/dev/null; do
  holder=$(cat "$lock/pid" 2>/dev/null || true)
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
    log "removing stale lock from process $holder"
    rm -rf "$lock"
    continue
  fi
  if [ "$waited" -ge "$wait" ]; then
    log "another job is running (process ${holder:-unknown}); skipping $job"
    exit 0
  fi
  [ "$waited" -gt 0 ] || log "another job is running, waiting up to ${wait}s"
  sleep 5
  waited=$((waited + 5))
done
echo $$ > "$lock/pid"
trap 'rm -rf "$lock"' EXIT INT TERM

log "start $job in $repo"
if git remote | grep -q .; then
  git pull --ff-only -q || log "pull --ff-only failed, carrying on with the local copy"
fi

if [ -n "$prompt" ]; then
  text=$(python3 - "$prompt" "$mem" <<'PY'
import re, sys
body = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"```text\n(.*?)```", body, re.S)
if not m:
    sys.exit("no ```text block in " + sys.argv[1])
print(re.sub(r"\bMEM\b", sys.argv[2], m.group(1)).rstrip())
print()
print("Runner: today is " + __import__("datetime").date.today().isoformat() + ". Do not push. The runner pushes if the owner opted in.")
PY
  )
  agent=${MEMORY_AGENT:-claude}
  case "$agent" in
    claude)
      command -v claude >/dev/null 2>&1 || die "claude is not installed or not on PATH"
      if [ -n "${MEMORY_AGENT_ARGS:-}" ]; then
        # shellcheck disable=SC2086
        set -- $MEMORY_AGENT_ARGS
      else
        set -- --permission-mode dontAsk --allowedTools "Read,Write,Edit,Bash(git *),Bash(python3 *),Bash(*/mem *)"
      fi
      claude -p "$text" "$@" ;;
    codex)
      command -v codex >/dev/null 2>&1 || die "codex is not installed or not on PATH"
      if [ -n "${MEMORY_AGENT_ARGS:-}" ]; then
        # shellcheck disable=SC2086
        set -- $MEMORY_AGENT_ARGS
      else
        set -- --sandbox workspace-write
      fi
      codex exec "$@" "$text" ;;
    gemini)
      command -v gemini >/dev/null 2>&1 || die "gemini is not installed or not on PATH"
      GEMINI_CLI_TRUST_WORKSPACE=true
      export GEMINI_CLI_TRUST_WORKSPACE
      if [ -n "${MEMORY_AGENT_ARGS:-}" ]; then
        # shellcheck disable=SC2086
        set -- $MEMORY_AGENT_ARGS
      else
        set -- --approval-mode=yolo
      fi
      gemini -p "$text" "$@" ;;
    *) die "unknown MEMORY_AGENT: $agent (claude, codex or gemini)" ;;
  esac
elif [ "$job" = transcripts ]; then
  sh "$here/scripts/transcripts-push.sh"
fi

"$mem" check
if [ -d transcripts ]; then "$mem" transcripts check; fi
if [ -n "$(git status --porcelain --untracked-files=all)" ]; then
  log "warning: the job left uncommitted changes (git status to see them); nothing will be pushed"
  git status --short
  exit 3
fi

if [ "${MEMORY_PUSH:-0}" = 1 ] && [ "$job" != check ]; then
  if ! git remote | grep -q .; then
    log "no remote configured, nothing to push"
  elif [ -z "$(git log '@{u}..' --oneline 2>/dev/null || git log --oneline -1)" ]; then
    log "nothing new to push"
  else
    if ! git pull --rebase -q; then
      git rebase --abort 2>/dev/null || true
      die "pull --rebase hit a conflict. Your commits are safe locally. Resolve by hand, then push."
    fi
    git push -q
    log "pushed"
  fi
fi
log "done $job"
