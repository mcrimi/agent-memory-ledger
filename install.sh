#!/bin/sh
# Install the personal-memory skill for your AI agents.
#
# From your own copy (after "Use this template" and a clone):
#   ./install.sh                 link the skill for Claude Code (~/.claude/skills) and other agents (~/.agents/skills)
#   ./install.sh --hooks         also load the memory brief at the start of every Claude Code session
#   ./install.sh --uninstall     remove the links and hooks
#
# In one go, with the GitHub CLI (gh) logged in:
#   curl -fsSL https://raw.githubusercontent.com/mcrimi/agent-memory-ledger/main/install.sh | sh -s -- --create my-memory
#     creates a PRIVATE repo my-memory from the template, clones it to ~/my-memory, and installs it
#   curl -fsSL https://raw.githubusercontent.com/mcrimi/agent-memory-ledger/main/install.sh | sh -s -- you/my-memory
#     clones a memory repo you already have, and installs it
set -eu

TEMPLATE=mcrimi/agent-memory-ledger
NAME=personal-memory
say() { printf '%s\n' "$*"; }
die() { printf 'install: %s\n' "$*" >&2; exit 1; }

here=$(cd "$(dirname "$0")" 2>/dev/null && pwd -P || true)
if [ -z "$here" ] || [ ! -f "$here/memory.py" ]; then
  # Running from curl: get a checkout first, then hand over to its own install.sh.
  command -v git >/dev/null 2>&1 || die "git is missing. Install it first (https://git-scm.com/downloads)."
  command -v python3 >/dev/null 2>&1 || die "python3 is missing. Install Python 3.8 or later."
  [ $# -gt 0 ] || die "tell me which repo: --create NEW-NAME, or OWNER/REPO"
  if [ "$1" = "--create" ]; then
    [ $# -ge 2 ] || die "usage: --create NEW-NAME"
    command -v gh >/dev/null 2>&1 || die "--create needs the GitHub CLI (https://cli.github.com), logged in with gh auth login"
    repo=$2; shift 2
    dest="${MEMORY_HOME:-$HOME/$repo}"
    [ ! -e "$dest" ] || die "$dest already exists"
    gh repo create "$repo" --private --template "$TEMPLATE" --description "My personal memory for AI agents" >/dev/null
    say "created  private repo $repo"
    # A repo made from a template can take a few seconds to be ready.
    n=0; until gh repo clone "$repo" "$dest" -- -q 2>/dev/null; do
      n=$((n+1)); [ $n -lt 10 ] || die "could not clone $repo"; sleep 2; done
  else
    repo=$1; shift
    dest="${MEMORY_HOME:-$HOME/$(basename "$repo" .git)}"
    if [ ! -d "$dest" ]; then
      if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then gh repo clone "$repo" "$dest" -- -q
      else git clone -q "https://github.com/$repo.git" "$dest"; fi
    fi
  fi
  say "cloned   $dest"
  exec sh "$dest/install.sh" "$@"
fi

skill="$here/skills/$NAME"
mem="$skill/scripts/mem"
targets="${MEMORY_SKILL_DIRS:-$HOME/.claude/skills $HOME/.agents/skills}"
mode=install hooks=no
for arg in "$@"; do
  case "$arg" in
    --uninstall) mode=uninstall ;;
    --hooks) hooks=yes ;;
    *) die "unknown option $arg" ;;
  esac
done

for dir in $targets; do
  link="$dir/$NAME"
  if [ "$mode" = uninstall ]; then
    if [ -L "$link" ] && [ "$(readlink "$link")" = "$skill" ]; then rm "$link" && say "removed  $link"; fi
    continue
  fi
  if [ ! -d "$(dirname "$dir")" ]; then
    say "skipped  $link (that agent is not installed)"
    continue
  fi
  mkdir -p "$dir"
  if [ -L "$link" ] && [ "$(readlink "$link")" = "$skill" ]; then
    say "ok       $link"
  elif [ -e "$link" ] || [ -L "$link" ]; then
    die "$link already exists and is not this skill. Remove it, then rerun."
  else
    ln -s "$skill" "$link" && say "linked   $link -> $skill"
  fi
done

settings="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"
if [ "$hooks" = yes ] || { [ "$mode" = uninstall ] && [ -f "$settings" ]; }; then
  python3 - "$settings" "$mem" "$mode" <<'PY'
import json, sys
from pathlib import Path
path, mem, mode = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
wanted = {"SessionStart": f'"{mem}" context', "UserPromptSubmit": f'"{mem}" recall --stdin-json'}
data = json.loads(path.read_text()) if path.exists() and path.read_text().strip() else {}
hooks = data.setdefault("hooks", {})
for event, command in wanted.items():
    groups = [g for g in hooks.get(event, [])
              if not any(h.get("command") == command for h in g.get("hooks", []))]
    if mode == "install":
        groups.append({"hooks": [{"type": "command", "command": command}]})
    if groups:
        hooks[event] = groups
    else:
        hooks.pop(event, None)
if not hooks:
    data.pop("hooks")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(data, indent=2) + "\n")
print(("hooks    " if mode == "install" else "unhooked ") + str(path))
PY
fi

if [ "$mode" = install ]; then
  "$mem" check
  say ""
  say "Done. Open your agent and say: «Set up my personal memory. Read AGENTS.md in $here first.»"
fi
