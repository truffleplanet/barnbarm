#!/usr/bin/env bash
# Stage 3 data ablation: seoul_only + balanced (zeroth 2× oversample).
# Eval is full combined val for both runs; baseline is Stage 2 LR=1e-4.
#
# Usage (detached, survives claude / SSH disconnects):
#   tmux new-session -d -s asr_stage3 bash scripts/run_stage3_data_ablation.sh
#
# Monitor:
#   tmux attach -t asr_stage3      # live progress (Ctrl-b d to detach)
#   tail -f /tmp/asr_stage3_seoul_only.log
#   tail -f /tmp/asr_stage3_balanced.log
#   tail -f /tmp/asr_stage3_sweep.log

set -u

cd "$(dirname "$0")/.."   # AI/

SUMMARY=/tmp/asr_stage3_sweep.log
echo "=== stage3 starting at $(date) ===" | tee -a "$SUMMARY"

run_experiment () {
  local exp="$1"
  local log="/tmp/asr_stage3_${exp}.log"
  echo "=== launch ${exp} at $(date) ===" | tee -a "$SUMMARY"
  uv run python scripts/train.py \
       module=asr \
       experiment="asr_stage3_${exp}" 2>&1 | tee "${log}"
  local rc=${PIPESTATUS[0]}
  echo "=== finish ${exp} at $(date) (exit=${rc}) ===" | tee -a "$SUMMARY"
  if [ "${rc}" -ne 0 ]; then
    echo "=== ${exp} failed; aborting ===" | tee -a "$SUMMARY"
    exit "${rc}"
  fi
}

# Faster run first: seoul_only (~2 hr) → balanced (~4 hr).
run_experiment seoul_only
run_experiment balanced

echo "=== stage3 done at $(date) ===" | tee -a "$SUMMARY"
