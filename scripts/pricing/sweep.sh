#!/bin/bash
# Nationwide sweep: for each state, crawl → discovery agent → two-pass transcription → verify.
# Resumable: a state is skipped once $SWEEP_DIR/done_<ST> exists (delete it to redo).
# Exit code 3 (subscription usage limit): wait SWEEP_WAIT seconds and retry the same step, as often as needed.
# Exit code 4 (dropped connection / DNS): wait SWEEP_NET_WAIT seconds and retry, up to SWEEP_NET_TRIES times.
# Nothing is published: verify.py leaves verdicts in pricing/reviews/<ST>-verify.json; publish.py needs a person.
#
#   nohup scripts/pricing/sweep.sh [ST ...] > .cache/pricing/sweep/log.txt 2>&1 &
set -u
cd "$(dirname "$0")/../.."
SWEEP=${SWEEP_DIR:-.cache/pricing/sweep}
PY=${SWEEP_PY:-python3}
mkdir -p "$SWEEP"
WAIT=${SWEEP_WAIT:-1800}         # seconds between retries after a usage limit
NET_WAIT=${SWEEP_NET_WAIT:-120}  # seconds between retries after a network failure
NET_TRIES=${SWEEP_NET_TRIES:-10}

# Largest states first; TN, KY, AL were done by hand in Dec 2026.
DEFAULT="CA TX NY OH FL IL PA NC MI IN LA MA GA OR WV MO AK WA VA NJ AZ SC OK PR KS CO MS ME NM WI MN CT MD ID IA HI MT UT AR VT NH RI NV DC NE WY SD ND FM DE VI PW MP MH GU AS"
STATES=${*:-$DEFAULT}

step() {  # step <label> <command...>: retries on exit 3 (forever) and 4 (NET_TRIES times), returns other failures
  local label=$1; shift
  local net=0
  while true; do
    echo "$(date '+%F %T') $label: $*"
    "$@"; local rc=$?
    if [ $rc -eq 3 ]; then
      echo "$(date '+%F %T') $label: usage limit, waiting ${WAIT}s"; sleep "$WAIT"; continue
    fi
    if [ $rc -eq 4 ]; then
      net=$((net + 1))
      if [ $net -ge "$NET_TRIES" ]; then
        echo "$(date '+%F %T') $label: network failures ${net} times in a row, giving up on this state"; return 4
      fi
      echo "$(date '+%F %T') $label: network failure, retrying in ${NET_WAIT}s (${net}/${NET_TRIES})"; sleep "$NET_WAIT"; continue
    fi
    return $rc
  done
}

for st in $STATES; do
  [ -e "$SWEEP/done_$st" ] && { echo "skip $st (done)"; continue; }
  step "$st crawl"      $PY scripts/pricing/discover.py --state "$st"       || { echo "$st: crawl failed"; touch "$SWEEP/failed_$st"; continue; }
  step "$st agent"      $PY scripts/pricing/agent_discover.py --state "$st" || { echo "$st: agent failed"; touch "$SWEEP/failed_$st"; continue; }
  step "$st transcribe" $PY scripts/pricing/transcribe.py --state "$st"     || { echo "$st: transcribe failed"; touch "$SWEEP/failed_$st"; continue; }
  step "$st verify"     $PY scripts/pricing/verify.py --state "$st"         || { echo "$st: verify failed"; touch "$SWEEP/failed_$st"; continue; }
  rm -f "$SWEEP/failed_$st"; touch "$SWEEP/done_$st"
  echo "$(date '+%F %T') $st: done"
done
echo "$(date '+%F %T') sweep finished"
