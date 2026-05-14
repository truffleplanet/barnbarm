#!/bin/bash
# RunPod ai-worker 운영 wrapper.
#
# 사용법:
#   control.sh start              현재 :latest 이미지로 Pod 생성/갱신
#   control.sh stop               Pod terminate
#   control.sh status             현재 Pod 상태 한 줄 출력
#   control.sh start --image X    특정 tag로 생성/갱신
#
# 자동화 (EC2 crontab 예시 — 평일 9시 시작, 19시 정지):
#   0  9 * * 1-5  /home/ubuntu/S14P31A302/Infra/runpod/control.sh start >> /var/log/runpod.log 2>&1
#   0 19 * * 1-5  /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod.log 2>&1
#   0  0 * * 0,6  /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod.log 2>&1
#
# 환경변수: 같은 디렉토리의 .env가 자동 로드 (RUNPOD_API_KEY,
# KAFKA_BOOTSTRAP_SERVERS, IMAGE 등). .env가 없으면 호출 측 셸에서
# export해도 됨.

set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] && set -a && . .env && set +a

: "${RUNPOD_API_KEY:?RUNPOD_API_KEY missing (define in .env or export)}"
IMAGE_DEFAULT="${IMAGE:-truffleplanet/bareun-ai-worker:latest}"

# uv 또는 시스템 python — 둘 다 OK. .venv 있으면 우선.
if [ -d .venv ]; then
    PY=.venv/bin/python
else
    PY=python3
fi

# runpod SDK가 없으면 한 번 깔아둠.
"$PY" -c "import runpod" 2>/dev/null || "$PY" -m pip install --quiet runpod

CMD="${1:-help}"
shift || true

case "$CMD" in
    start)
        # 운영자가 직접 start를 누른 거라 hours 체크 안 함 (--respect-hours 미사용).
        IMAGE="${1:-$IMAGE_DEFAULT}"
        "$PY" deploy.py create --image "$IMAGE"
        ;;
    stop)
        "$PY" deploy.py stop
        ;;
    status)
        "$PY" deploy.py status
        ;;
    help|--help|-h)
        sed -n '2,20p' "$0"
        ;;
    *)
        echo "unknown command: $CMD"
        echo "usage: $0 {start|stop|status} [--image TAG]"
        exit 1
        ;;
esac
