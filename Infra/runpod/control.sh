#!/bin/bash
# RunPod 워커(speech-worker / conversation-worker) 운영 wrapper.
#
# 같은 deploy.py를 호출하지만 어떤 Pod에 작용할지는 셸의 POD_NAME 값으로 결정.
# 기본값(.env에서도 비어있으면) deploy.py DEFAULTS의 bareun-speech-worker.
#
# 사용법:
#   control.sh start                                     기본 Pod(:latest)
#   control.sh stop                                      기본 Pod terminate
#   control.sh status                                    기본 Pod 상태
#   POD_NAME=bareun-conversation-worker control.sh status   conversation Pod 조회
#   control.sh start --image X                           특정 tag로 생성/갱신
#
# 자동화 (EC2 crontab 예시 — 평일 9시 시작, 19시 정지):
#   0  9 * * 1-5  /home/ubuntu/S14P31A302/Infra/runpod/control.sh start >> /var/log/runpod-speech.log 2>&1
#   0 19 * * 1-5  /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod-speech.log 2>&1
#   0  9 * * 1-5  POD_NAME=bareun-conversation-worker IMAGE=$DH/bareun-conversation-worker:latest /home/ubuntu/S14P31A302/Infra/runpod/control.sh start >> /var/log/runpod-conv.log 2>&1
#   0 19 * * 1-5  POD_NAME=bareun-conversation-worker /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod-conv.log 2>&1
#
# 환경변수: 같은 디렉토리의 .env가 자동 로드 (RUNPOD_API_KEY, KAFKA_BOOTSTRAP_SERVERS).
# POD_NAME / IMAGE 는 .env 두면 두 Pod 분리가 안 되니 셸에서 명시.

set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] && set -a && . .env && set +a

: "${RUNPOD_API_KEY:?RUNPOD_API_KEY missing (define in .env or export)}"
# POD_NAME 에 따라 기본 IMAGE 결정.
case "${POD_NAME:-}" in
    bareun-conversation-worker)
        IMAGE_DEFAULT="${IMAGE:-truffleplanet/bareun-conversation-worker:latest}"
        ;;
    bareun-whisper-worker)
        IMAGE_DEFAULT="${IMAGE:-truffleplanet/bareun-whisper-worker:latest}"
        ;;
    *)
        IMAGE_DEFAULT="${IMAGE:-truffleplanet/bareun-speech-worker:latest}"
        ;;
esac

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
