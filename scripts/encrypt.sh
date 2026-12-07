#!/bin/sh
# Opt-in encryption at rest with git-crypt. GitHub and every clone without the key see ciphertext.
# Unlocked checkouts see plain text, so search, context and the nightly sweep keep working.
#
#   scripts/encrypt.sh init [identity] [transcripts] [all]   set up (default: identity transcripts)
#   scripts/encrypt.sh export-key PATH                        save the key outside the repo
#   scripts/encrypt.sh unlock PATH                            unlock a fresh clone with the key
#   scripts/encrypt.sh verify                                 fail if a file that should be encrypted is not
#
# Read docs/ENCRYPTION.md first. Filenames, topic keys and commit messages stay readable.
set -eu

die() { echo "encrypt: $*" >&2; exit 1; }
command -v git-crypt >/dev/null 2>&1 || die "git-crypt is not installed (brew install git-crypt, apt install git-crypt)"
cd "$(dirname "$0")/.."
git rev-parse --git-dir >/dev/null 2>&1 || die "run this inside your memory checkout"

rule() {
  case "$1" in
    identity)    echo "memories/identity/** filter=git-crypt diff=git-crypt" ;;
    transcripts) echo "transcripts/** filter=git-crypt diff=git-crypt" ;;
    all)         printf '%s\n' "memories/** filter=git-crypt diff=git-crypt" "transcripts/** filter=git-crypt diff=git-crypt" ;;
    *) die "unknown scope $1 (identity, transcripts or all)" ;;
  esac
}

cmd=${1:-}
[ $# -gt 0 ] && shift
case "$cmd" in
  init)
    [ $# -gt 0 ] || set -- identity transcripts
    if [ -d "$(git rev-parse --git-dir)/git-crypt" ]; then
      echo "git-crypt already initialised"
    else
      git-crypt init
    fi
    touch .gitattributes
    for scope in "$@"; do
      rule "$scope" | while IFS= read -r line; do
        grep -qxF "$line" .gitattributes || echo "$line" >> .gitattributes
      done
    done
    # .gitkeep files stay plain so empty folders survive; actors stay plain so check works locked.
    grep -qxF "**/.gitkeep !filter !diff" .gitattributes || echo "**/.gitkeep !filter !diff" >> .gitattributes
    git add .gitattributes
    echo "Encryption rules written to .gitattributes and staged:"
    cat .gitattributes
    if [ -n "$(git ls-files memories/identity transcripts 2>/dev/null | grep -v .gitkeep || true)" ]; then
      echo
      echo "Files already committed in plain text stay readable in history. Re-add them so new commits"
      echo "are encrypted:  git rm --cached -r memories/identity transcripts && git add memories/identity transcripts"
      echo "Old commits still hold the plain text. See docs/ENCRYPTION.md before you share the repo."
    fi
    echo
    echo "Next: scripts/encrypt.sh export-key ~/memory.key  (keep it in your password manager, never in the repo)"
    ;;
  export-key)
    [ $# -eq 1 ] || die "usage: export-key PATH"
    case "$(cd "$(dirname "$1")" && pwd -P)/" in
      "$(pwd -P)"/*) die "keep the key outside the repository" ;;
    esac
    git-crypt export-key "$1"
    chmod 600 "$1"
    echo "Key written to $1. Store a copy in your password manager."
    ;;
  unlock)
    [ $# -eq 1 ] || die "usage: unlock PATH"
    git-crypt unlock "$1"
    echo "Unlocked. Encrypted files are now plain text in this checkout only."
    ;;
  verify)
    out=$(git-crypt status -e 2>&1 || true)
    if git-crypt status 2>&1 | grep -q "WARNING"; then
      git-crypt status 2>&1 | grep -B1 "WARNING" >&2
      die "some files that should be encrypted are committed in plain text (git-crypt status -f re-stages them)"
    fi
    echo "Encrypted files: $(echo "$out" | grep -c "encrypted:"). None committed in plain text."
    ;;
  *)
    sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
