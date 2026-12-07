#!/bin/sh
# The transcript job without an LLM: ingest recent sessions, check them, commit only transcripts/.
# Run it through scripts/run-job.sh transcripts, which adds the lock, the pull and the optional push.
set -eu
cd "$(dirname "$0")/.."
uploader=${MEMORY_UPLOADER:-dream-sweep}
# Three days back catches sessions you resumed later. Re-ingesting unchanged sessions does nothing.
since=${MEMORY_SINCE:-$(date -d '3 days ago' +%F 2>/dev/null || date -v-3d +%F)}
python3 transcripts.py ingest --uploader "$uploader" --since "$since"
python3 transcripts.py check
mkdir -p transcripts
git add transcripts
if git diff --cached --quiet -- transcripts; then
  echo "no new transcripts"
else
  git commit -q -m "Add transcripts through $(date +%F)" -- transcripts
  echo "committed transcripts"
fi
