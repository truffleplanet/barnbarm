#!/usr/bin/env bash
# 3-metric frame daily measurement cron script
#
# 실행 주기: 매일 04:00 KST (UTC 19:00 전날)
# crontab 예시 (monitoring VM에서 편집: crontab -e):
#
#   0 19 * * * /opt/bareun/Infra/monitoring/cron/3metric-daily.sh >> /var/log/bareun/3metric-daily.log 2>&1
#
# 환경 변수 (crontab 또는 /etc/environment 에 설정):
#   BAREUN_REPO      — 레포지토리 루트 경로 (default: /opt/bareun)
#   PUSHGATEWAY_URL  — Prometheus pushgateway 주소 (default: http://pushgateway:9091)
#   SURFACE_POLICY   — all | l1_only (default: all)
#   MIN_POSTERIOR    — float (default: 0.20)
#   OUT_DIR          — 일별 JSON/prom 저장 디렉토리 (default: /var/log/bareun/3metric)
#   PROD_MANIFEST    — 최근 N일 production utterance manifest 경로 (선택)
#   PROD_SAMPLE_N    — production 샘플 수/코호트 (default: 200)
#
# 의존성:
#   - Python 3.11 + uv (monitoring VM에 설치되어 있어야 함)
#   - AI/data/golden/manifest.jsonl (golden manifest)
#   - AI/data/golden/cache/*.npz (ASR cache; 없으면 GPU 필요)
#   - AI/data/dataset_build/artifacts/combined/vocab.json

set -euo pipefail

BAREUN_REPO="${BAREUN_REPO:-/opt/bareun}"
AI_DIR="${BAREUN_REPO}/AI"
SCRIPT="${AI_DIR}/scripts/monitoring_3metric_daily.py"

PUSHGATEWAY_URL="${PUSHGATEWAY_URL:-http://pushgateway:9091}"
SURFACE_POLICY="${SURFACE_POLICY:-all}"
MIN_POSTERIOR="${MIN_POSTERIOR:-0.20}"
OUT_DIR="${OUT_DIR:-/var/log/bareun/3metric}"

VOCAB="${AI_DIR}/data/dataset_build/artifacts/combined/vocab.json"
GOLDEN_MANIFEST="${AI_DIR}/data/golden/manifest.jsonl"
PROD_MANIFEST="${PROD_MANIFEST:-}"
PROD_SAMPLE_N="${PROD_SAMPLE_N:-200}"

RUN_DATE="$(date +%F)"
LOG_PREFIX="[3metric-daily ${RUN_DATE}]"

echo "${LOG_PREFIX} START"

mkdir -p "${OUT_DIR}"

OUT_JSON="${OUT_DIR}/3metric_${RUN_DATE}.json"
OUT_PROM="${OUT_DIR}/3metric_${RUN_DATE}.prom"

# Build base arguments
ARGS=(
    --golden-manifest "${GOLDEN_MANIFEST}"
    --vocab "${VOCAB}"
    --surface-policy "${SURFACE_POLICY}"
    --min-posterior "${MIN_POSTERIOR}"
    --out-json "${OUT_JSON}"
    --out-prom "${OUT_PROM}"
    --pushgateway-url "${PUSHGATEWAY_URL}"
    --job-label "bareun_3metric_daily"
    --run-date "${RUN_DATE}"
)

# Add production manifest if provided
if [ -n "${PROD_MANIFEST}" ] && [ -f "${PROD_MANIFEST}" ]; then
    ARGS+=(--prod-manifest "${PROD_MANIFEST}" --prod-sample-n "${PROD_SAMPLE_N}")
    echo "${LOG_PREFIX} prod manifest: ${PROD_MANIFEST} (sample_n=${PROD_SAMPLE_N})"
else
    echo "${LOG_PREFIX} no prod manifest — golden only"
fi

# If no GPU available (monitoring VM), add --dry-run to use cache only.
# Remove --dry-run if this script is run on a GPU machine with cold cache.
# Detect GPU by checking for nvidia-smi.
if command -v nvidia-smi > /dev/null 2>&1; then
    echo "${LOG_PREFIX} GPU detected — will run ASR forward pass for cache misses"
    # No --dry-run; will use GPU if needed
else
    echo "${LOG_PREFIX} no GPU — using cached ASR only (--dry-run)"
    ARGS+=(--dry-run)
fi

# Run
cd "${AI_DIR}"
uv run python "${SCRIPT}" "${ARGS[@]}"
EXIT_CODE=$?

if [ "${EXIT_CODE}" -eq 0 ]; then
    echo "${LOG_PREFIX} SUCCESS (exit=0)"
    echo "${LOG_PREFIX} JSON: ${OUT_JSON}"
    echo "${LOG_PREFIX} prom: ${OUT_PROM}"
else
    echo "${LOG_PREFIX} FAILED (exit=${EXIT_CODE})" >&2
    exit "${EXIT_CODE}"
fi
