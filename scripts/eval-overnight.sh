#!/usr/bin/env bash
# Runs a whole eval round unattended: one step per model and suite, each retried
# (results resume), Mac kept awake, OpenJev server started and stopped.
# Usage: scripts/eval-overnight.sh [run-id]     DRY_RUN=1 prints the plan only.
set -uo pipefail
cd "$(dirname "$0")/.."

RUN_ID=${1:-round2}
ATTEMPTS=${ATTEMPTS:-3}
OPENJEV=alanhuangya/OpenJev-1.7B
OPENJEV_URL=http://127.0.0.1:8009
CLASSIFIERS=(
  ollama:qwen3.5:4b ollama:frontierinfra/jebadiah:4b ollama:gemma4:12b
  systemone:tev1 systemone:nimble "systemone:$OPENJEV@$OPENJEV_URL"
)
ASSISTANTS=(ollama:qwen3.5:9b ollama:gemma4:12b ollama:granite4.2:8b ollama:qwen2.5:7b)
CLASSIFY_VARIANTS=batch1-per_topic,batch1-per_topic-1shot,batch1-per_topic-3shot,decision-per_topic
DIGEST_VARIANTS=chunk1,chunk1-v2,chunk1-v2-1shot,chunk1-v2-3shot
ASSISTANT_VARIANTS=conversation,conversation-v2,conversation-v2-1shot,conversation-v2-3shot,revision

LOG_DIR=evals/results/$RUN_ID
mkdir -p "$LOG_DIR"
exec > >(tee -a "$LOG_DIR/overnight.log") 2>&1
FAILED=()
START=$(date +%s)

run() {
  if [ -n "${DRY_RUN:-}" ]; then echo "would run: $*"; return 0; fi
  "$@"
}

step() {
  local label=$1; shift
  echo "=== $(date '+%H:%M:%S') $label"
  for attempt in $(seq "$ATTEMPTS"); do
    run uv run python -m evals.run --run-id "$RUN_ID" "$@" && return 0
    echo "--- $label failed (attempt $attempt/$ATTEMPTS)"
    [ -z "${DRY_RUN:-}" ] && sleep 30
  done
  FAILED+=("$label")
}

echo "== preflight"
curl -sf http://localhost:11434/api/version >/dev/null || { echo "Ollama isn't running"; exit 1; }
missing=()
for spec in "${CLASSIFIERS[@]}" "${ASSISTANTS[@]}"; do
  model=${spec#*:}
  [[ $model == *@* ]] && continue
  ollama show "$model" >/dev/null 2>&1 || missing+=("$model")
done
[ ${#missing[@]} -eq 0 ] || { echo "Pull these first: ${missing[*]}"; exit 1; }
swap=$(sysctl -n vm.swapusage | sed -E 's/.*used = ([0-9.]+)M.*/\1/')
echo "Swap in use: ${swap} MB. Close Chrome, VS Code and Claude, keep the Mac plugged in, lid open."

[ -z "${DRY_RUN:-}" ] && caffeinate -i -w $$ &

WEV_PID=
if ! curl -s -o /dev/null "$OPENJEV_URL"; then
  echo "== starting OpenJev server"
  run wev serve --model "$OPENJEV" --port "${OPENJEV_URL##*:}" > "$LOG_DIR/wev.log" 2>&1 &
  WEV_PID=$!
  trap '[ -n "$WEV_PID" ] && kill "$WEV_PID" 2>/dev/null' EXIT
  for _ in $(seq 120); do
    curl -s -o /dev/null "$OPENJEV_URL" && break
    [ -n "${DRY_RUN:-}" ] && break
    sleep 5
  done
fi

for model in "${CLASSIFIERS[@]}"; do
  step "classification $model" --suites classification --repeats 2 --variants "$CLASSIFY_VARIANTS" --models "$model"
done
[ -n "$WEV_PID" ] && kill "$WEV_PID" 2>/dev/null && WEV_PID=
for model in "${ASSISTANTS[@]}"; do
  step "digest $model" --suites digest --repeats 2 --variants "$DIGEST_VARIANTS" --models "$model"
done
for model in "${ASSISTANTS[@]}"; do
  step "assistant $model" --suites assistant --variants "$ASSISTANT_VARIANTS" --models "$model"
done
run uv run python -m evals.run --run-id "$RUN_ID" --report-only

elapsed=$(( ($(date +%s) - START) / 60 ))
if [ ${#FAILED[@]} -eq 0 ]; then
  summary="Eval $RUN_ID finished in ${elapsed} min, all steps done."
else
  summary="Eval $RUN_ID finished in ${elapsed} min; failed: ${FAILED[*]}"
fi
echo "== $summary"
echo "Report: $LOG_DIR/report.md"
[ -z "${DRY_RUN:-}" ] && osascript -e "display notification \"$summary\" with title \"Evals\"" 2>/dev/null
[ ${#FAILED[@]} -eq 0 ]
