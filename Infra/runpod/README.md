# Infra/runpod

RunPod Pod 운영용 IaC. `deploy.py`가 RunPod SDK로 Pod을 idempotent하게 생성/갱신한다.

## 한눈에

- 운영 모드: **RunPod Pod** (Serverless 아님).
- ai-worker 컨테이너는 Kafka consumer로 동작 — `Infra/main_api`의 ai-service가 publish, GCP Kafka가 큐, 이 Pod이 consume.
- Pod 한 대로 충분 (저트래픽). Pod 다운 시 메시지는 Kafka에 쌓였다가 Pod 부팅 후 자동 소진.
- 비용 절감은 **Pod stop/start** — 야간/주말에 콘솔 또는 cron으로 stop, 사용 시간엔 start.

## 사용

### 로컬에서 한 번 띄우기

```bash
cd Infra/runpod
uv venv && uv sync
cp .env.example .env  # 채움
set -a; source .env; set +a

python deploy.py --image <dh-user>/bareun-ai-worker:latest
# → 처음이면 create, 이후엔 image tag만 다르면 rotate, 같으면 no-op
```

### Jenkins에서

`Jenkinsfile`의 `CD - Build & Push (ai-worker)` 스테이지가 이미지 빌드/푸시 후
`python Infra/runpod/deploy.py --image $IMAGE:$GIT_COMMIT`을 호출하도록 보강
되어 있다. 자격(`RUNPOD_API_KEY`, `KAFKA_BOOTSTRAP_SERVERS`)은 Jenkins
credential store에서 주입.

### Pod stop/start (비용 절감)

```bash
# stop만 (이미지/env 보존, 다시 start하면 그대로 부팅)
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.stop_pod(p['id']) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"

# start
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.resume_pod(p['id'], gpu_count=1) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"
```

야간 자동 정지가 필요해지면 cron + 위 한 줄짜리 스크립트로 충분.

## 환경변수

전체 목록은 `.env.example` 참조. 필수 두 가지:

| 변수 | 출처 |
|---|---|
| `RUNPOD_API_KEY` | RunPod 콘솔 → Settings → API Keys |
| `KAFKA_BOOTSTRAP_SERVERS` | `Infra/main_api/.env`의 `DEV_KAFKA_BOOTSTRAP_SERVERS`와 동일 값 |

## 함정

- **이미지 굽기 + Pod 재생성**: Pod의 running container는 image swap이 안 됨. `deploy.py`는 새 이미지가 들어오면 **stop + terminate + create**로 처리한다 — Kafka 큐에 쌓이는 동안 잠시 다운 (~30~60초). 발음 평가 응답이 그 동안 지연되지만 손실은 없음.
- **stop_pod와 terminate_pod 차이**: stop은 상태 보존, terminate는 디스크까지 제거. `deploy.py`는 이미지 갱신 시 terminate로 가지만, 일상 stop/start는 stop만 쓰는 게 맞다.
- **`POD_VOLUME_GB=0` 기본값**: 영속 볼륨 없음. 모델 가중치는 이미지에 굽혀 있으므로 Pod 재생성에 영향 없음. 추후 모델을 자주 swap하게 되면 볼륨 도입 + `MODEL_CHECKPOINT_DIR`을 볼륨 경로로 가리키면 됨.
- **Community vs Secure**: 비용 차 약 2배. Community에서도 L4는 안정적으로 잡힌다. dev/launch는 Community, 사용자 트래픽 안정 후 검토.

## 관련

- ai-worker 이미지 빌드: `BE/ai-worker/Dockerfile` (HuggingFace에서 모델 자동 다운로드)
- 운영 절차 전반: `BE/ai-worker/DEPLOY.md`
- BE/AI 응답 컨트랙트: `AI/docs/be-ai-contract.md`
