# ai-worker 배포 인수인계

대상: 인프라 운영자. 이 문서를 따라가면 `BE/ai-worker`를 RunPod Pod에 띄우고 운영 Kafka(GCP)와 연결할 수 있다. 코드/추론 로직은 [AI/docs/asr-serving-handoff.md](../../AI/docs/asr-serving-handoff.md) 참고.

## 한눈에 — 전체 흐름

```
                          speech_request
   EC2 ai-service ─────────────────────────▶ ┌──────────────────┐
                                            │  GCP Kafka       │
                ◀───────────────────────── │                  │
                          speech_response   └──────────────────┘
                                                    ▲ ▼
                                    ┌──────────────────────────┐
                                    │  RunPod Pod              │
                                    │   ai-worker (Kafka csm)  │
                                    │   · wav2vec2 (HF baked)  │
                                    │   · 음소 진단 / 어댑터   │
                                    └──────────────────────────┘
```

* **Kafka**: ai-service(EC2), ai-worker(RunPod) 모두 GCP Kafka 브로커 사용 (Infra/kafka, PLAINTEXT)
* **모델 weight**: 빌드 시점에 HF private repo에서 받아 `/models/asr`에 굽힘
* **컨테이너 레지스트리**: Docker Hub private (`<user>/bareun-ai-worker`)
* **운영 모드**: RunPod **Pod** 단일. 자동 배포는 [Infra/runpod/deploy.py](../../Infra/runpod/deploy.py)가 SDK로 처리

## 인계 작업 1회성 셋업

### 1. Docker Hub

- 계정 + private repo `bareun-ai-worker` 생성
- repo 전체 경로: `<dh-user>/bareun-ai-worker`

### 2. HuggingFace 토큰

- https://huggingface.co/settings/tokens — fine-grained token, repo `seunghun9927/bareun-wav2vec2-korean-phoneme` **Read**

### 3. RunPod API 키

- https://www.runpod.io/console/user/settings → API Keys
- Pod write 권한 가진 키 발급

### 4. Jenkins 자격 — JCasC 기반 자동 등록

이 프로젝트의 Jenkins는 **JCasC(Jenkins Configuration as Code)** 패턴으로 운영됩니다 ([Infra/Jenkins/casc/jenkins.yaml](../../Infra/Jenkins/casc/jenkins.yaml)). 모든 자격은 `Infra/Jenkins/.env`에서 환경변수로 들어가 jenkins.yaml의 `${VAR}`로 치환됨. **Jenkins 볼륨이 날아가도 `.env`만 보존하면 자격 전체가 재구성됨**.

ai-worker 배포에 필요한 항목 — `Infra/Jenkins/.env`에 다음 채움:

```bash
# ai-worker용 .env를 base64 인코딩한 값
DEPLOY_ENV_AI_WORKER_B64=<base64>

# Docker Hub 자격
DOCKERHUB_USERNAME=<dh-user>
DOCKERHUB_PASSWORD=<dh-pat>     # 비밀번호 대신 PAT 권장
```

`DEPLOY_ENV_AI_WORKER_B64` 만드는 절차:

1. 로컬에서 `Infra/runpod/.env.example`을 복사해 `.env` 채움 (gitignore됨):
   ```
   HF_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxx
   RUNPOD_API_KEY=rpa_xxxxxxxxxxxxxxxx
   KAFKA_BOOTSTRAP_SERVERS=1.2.3.4:9092
   POD_NAME=bareun-ai-worker
   POD_GPU_TYPE=NVIDIA L4
   POD_CLOUD_TYPE=COMMUNITY
   SURFACE_POLICY=l1_only
   ```
2. base64 인코딩 (한 줄로):
   ```bash
   base64 -w 0 Infra/runpod/.env
   ```
3. 출력을 `Infra/Jenkins/.env`의 `DEPLOY_ENV_AI_WORKER_B64=` 값에 붙임.
4. Jenkins 컨테이너 재시작:
   ```bash
   cd Infra/Jenkins
   docker compose up -d --force-recreate jenkins
   ```
5. JCasC가 자동으로 `deploy_env_ai_worker` (file) + `dockerhub-credentials` (usernamePassword) 등록.

이후 env 항목 추가/변경 시:
- ai-worker용 `.env` 수정 → base64 다시 인코딩 → `Infra/Jenkins/.env`의 `DEPLOY_ENV_AI_WORKER_B64` 값만 교체 → Jenkins 재시작.
- **Jenkins UI 콘솔 작업 0번**. Jenkinsfile도 건드릴 필요 없음.

상태 점검: Jenkins UI → Credentials → `deploy_env_ai_worker` / `dockerhub-credentials` 두 항목 보임.

### 5. 첫 Jenkins 빌드 트리거

develop merge 시 `CD - Build & Deploy (ai-worker)` 스테이지 자동 실행:

```
1. docker build (HF에서 모델 자동 다운로드 + 굽기, ~10분)
2. docker push  <hub>/bareun-ai-worker:<commit-sha>, :latest
3. python Infra/runpod/deploy.py --image <hub>/bareun-ai-worker:<commit-sha>
     → Pod 처음이면 create
     → 같은 image면 no-op
     → 다른 image면 stop + terminate + create
```

수동 트리거도 가능 — Jenkins UI에서 develop 빌드 재실행.

## 일상 운영

### 새 코드 배포

develop에 머지 → Jenkins 자동 실행 → Pod 자동 갱신. 콘솔 작업 0번.

### 비용 절감 (stop/start)

야간/주말 등 트래픽 0인 시간엔 Pod stop. 사용 시간엔 start.

```bash
# stop (상태 보존, 빠른 재개)
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.stop_pod(p['id']) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"

# start
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.resume_pod(p['id'], gpu_count=1) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"
```

stop 동안 ai-service의 speech_request는 Kafka 큐에 쌓였다가 start 후 자동 소진. **요청 손실 없음**, 대기 시간만 늘어남.

Cron 예시 — 매일 22:00 stop, 09:00 start (운영 안정화 후 도입 권장):
```cron
0 22 * * * /path/to/runpod-stop.sh
0  9 * * * /path/to/runpod-start.sh
```

### Pod 로그 확인

RunPod 콘솔 → Pod 클릭 → Logs 탭. 실시간 tail / 검색.

부팅 직후 정상 로그 시퀀스:
1. `Loading PhonemeRecognizer checkpoint=/models/asr ... device=cuda`
2. `PhonemeRecognizer ready (sample_rate=16000)`
3. `ai-worker (kafka) consuming 'speech_request' group='ai-worker-group-speech' bootstrap=...`
4. 첫 요청 시 `Received speech_request: jobId=...` → `Published to speech_response: jobId=...`

## 환경변수 정리

### `Infra/main_api/.env` (Jenkins credential `deploy_env_main_api`)

이번 변경으로 추가할 항목 **없음**. `DEV_KAFKA_BOOTSTRAP_SERVERS` 기존 값 그대로 사용. ai-service가 같은 Kafka에 publish하면 RunPod ai-worker가 받음.

### Jenkins credentials

위 §4. 자격 store에 등록.

### RunPod Pod env

`Infra/runpod/deploy.py`가 자동 주입. 수동 설정 불필요. 추가하려면 `deploy.py` 의 `_build_pod_env()`에 키 추가.

### `BE/ai-worker/.env` (로컬 dev)

운영 무관. 로컬에서 Kafka 직접 호출로 디버깅할 때만.

## 트러블슈팅

- **Pod 시작 후 `FileNotFoundError: MODEL_CHECKPOINT_DIR does not exist`**
  - 빌드 단계 HF download 실패. Jenkins 로그에서 `huggingface-cli download` 확인. HF_TOKEN 권한이 read인지, repo id 정확한지.

- **컨테이너 `NoBrokersAvailable` / Kafka timeout**
  - `KAFKA_BOOTSTRAP_SERVERS`가 RunPod에서 도달 가능한 주소인지. GCP 방화벽이 RunPod outbound IP 대역을 허용하는지 (초기 테스트엔 0.0.0.0/0 9092 임시 허용 후 좁히는 방식 권장).

- **메시지는 받지만 응답 안 감** (`Received` 만 있고 `Published` 없음)
  - 추론 중 예외. `pipeline failed jobId=...` 로그 확인.
  - 가장 흔한 원인: 오디오 base64 디코딩 실패 (ai-service 측이 wav 아닌 컨테이너로 인코딩) → soundfile 에러.
  - 두 번째: GPU OOM (L4 24GB는 충분하지만 잠재 leak 확인).

- **모든 word가 `(불명확)` + `읽기 오류`**
  - utterance 가드 트리거. canonical/realized 음소 길이 차이 큼.
  - 마이크 품질 / SNR / 사용자가 다른 문장 읽음 등이 원인. 해결책은 모델/임계값 영역.

- **Jenkins `deploy.py` 에서 `runpod.get_pods()` 가 비어있다는데 콘솔엔 Pod 존재**
  - `RUNPOD_API_KEY`가 다른 workspace 키. 콘솔에서 키 발급 시 올바른 workspace에 있는지 확인.

- **`deploy.py` 가 rotate 후 새 Pod가 즉시 healthy 안 됨**
  - 모델 굽힌 이미지라 첫 ASR 호출 시 transformers init + CUDA warmup ~10초. 정상.

## 후속 작업 시점

다음 마일스톤 (이 MR 외):

1. **stop/start 자동화 cron 도입** — 운영 사용 패턴 안정화 후
2. **Pod 다중 (HA)** — Pod 한 대 SPOF가 문제될 만큼 트래픽 늘면. consumer group 같은 그룹 ID로 N대 띄우면 partition 분산
3. **Network Volume 도입** — 모델 자주 swap할 필요 생기면 (현재는 이미지에 굽혀서 swap=재빌드)
4. **Conversation worker 신설** — 실제 Gemma 와이어링, mock-ai-worker 자리에
5. **Loki 로그 통합** — `python-logging-loki` 추가 + `LOKI_PUSH_URL` 환경변수
