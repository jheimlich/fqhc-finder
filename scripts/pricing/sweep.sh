#!/bin/bash
# Nationwide sweep: for each state, crawl → discovery agent → two-pass transcription.
# Resumable: a state is skipped once .cache/pricing/sweep/done_<ST> exists (delete it to redo).
# On exit code 3 (subscription usage limit) it waits and retries the same step.
# Nothing is published: drafts land in pricing/drafts/ and reports in pricing/reports/ for review.
#
#   nohup scripts/pricing/sweep.sh [ST ...] > .cache/pricing/sweep/log.txt 2>&1 &
set -u
cd "$(dirname "$0")/../.."
SWEEP=.cache/pricing/sweep
mkdir -p "$SWEEP"
WAIT=${SWEEP_WAIT:-1800}   # seconds between retries after a usage limit

# Largest states first; TN, KY, AL were done by hand in Dec 2026.
DEFAULT="CA TX NY OH FL IL PA NC MI IN LA MA GA OR WV MO AK WA VA NJ AZ SC OK PR KS CO MS ME NM WI MN CT MD ID IA HI MT UT AR VT NH RI NV DC NE WY SD ND FM DE VI PW MP MH GU AS"
STATES=${*:-$DEFAULT}

step() {  # step <label> <command...>: retries on exit 3, returns other failures
  local label=$1; shift
  while true; do
    echo "$(date '+%F %T') $label: $*"
    "$@"; local rc=$?
    if [ $rc -eq 3 ]; then
      echo "$(date '+%F %T') $label: usage limit, waiting ${WAIT}s"; sleep "$WAIT"; continue
    fi
    return $rc
  done
}

for st in $STATES; do
  [ -e "$SWEEP/done_$st" ] && { echo "skip $st (done)"; continue; }
  step "$st crawl"      python3 scripts/pricing/discover.py --state "$st"       || { echo "$st: crawl failed"; touch "$SWEEP/failed_$st"; continue; }
  step "$st agent"      python3 scripts/pricing/agent_discover.py --state "$st" || { echo "$st: agent failed"; touch "$SWEEP/failed_$st"; continue; }
  step "$st transcribe" python3 scripts/pricing/transcribe.py --state "$st"     || { echo "$st: transcribe failed"; touch "$SWEEP/failed_$st"; continue; }
  rm -f "$SWEEP/failed_$st"; touch "$SWEEP/done_$st"
  echo "$(date '+%F %T') $st: done"
done
echo "$(date '+%F %T') sweep finished"
