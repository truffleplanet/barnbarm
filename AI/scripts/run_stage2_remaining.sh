#!/usr/bin/env bash
# Stage 2 follow-up: run the two remaining LRs (3e-5, 3e-4) sequentially.
# Designed to be launched inside a detached tmux session so it survives
# claude-code session terminations and SSH disconnects.
#
# Usage:
#   tmux new-session -d -s asr_lr_sweep bash scripts/run_stage2_remaining.sh
#
# Monitor:
#   tmux attach -t asr_lr_sweep        # live progress (Ctrl-b d to detach)
#   tail -f /tmp/asr_stage2_lr3e-5.log
#   tail -f /tmp/asr_stage2_lr3e-4.log
#   tail -f /tmp/asr_stage2_sweep.log  # high-level start/end markers
#
# The LR=1e-4 run is treated as final at epoch 4 — see asr-results.md.

set -u

cd "$(dirname "$0")/.."   # AI/

SUMMARY=/tmp/asr_stage2_sweep.log
echo "=== sweep starting at $(date) ===" | tee -a "$SUMMARY"

for lr in 3e-5 3e-4; do
  log=/tmp/asr_stage2_lr${lr}.log
  echo "=== launch LR=${lr} at $(date) ===" | tee -a "$SUMMARY"
  uv run python scripts/train.py \
       module=asr \
       experiment=asr_stage2_lrsweep \
       trainer.learning_rate="${lr}" 2>&1 | tee "${log}"
  rc=${PIPESTATUS[0]}
  echo "=== finish LR=${lr} at $(date) (exit=${rc}) ===" | tee -a "$SUMMARY"
  if [ "${rc}" -ne 0 ]; then
    echo "=== LR=${lr} failed; aborting remaining sweep ===" | tee -a "$SUMMARY"
    exit "${rc}"
  fi
done

echo "=== sweep done at $(date) ===" | tee -a "$SUMMARY"
