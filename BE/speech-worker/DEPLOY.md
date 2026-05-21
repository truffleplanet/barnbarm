# speech-worker 배포 인수인계

대상: 인프라 운영자. 이 문서를 따라가면 `BE/speech-worker`를 RunPod Pod에 띄우고 운영 Kafka(GCP)와 연결할 수 있다. 코드/추론 로직은 [AI/docs/models/asr-serving-handoff.md](../../AI/docs/models/asr-serving-handoff.md) 참고.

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
                                    │   speech-worker (Kafka csm)  │
                                    │   · wav2vec2 (HF baked)  │
                                    │   · 음소 진단 / 어댑터   │
                                    └──────────────────────────┘
```

* **Kafka**: ai-service(EC2), speech-worker(RunPod) 모두 GCP Kafka 브로커 사용 (Infra/kafka, PLAINTEXT)
* **모델 weight**: 빌드 시점에 HF private repo에서 받아 `/models/asr`에 굽힘
* **컨테이너 레지스트리**: Docker Hub private (`<user>/bareun-speech-worker`)
* **운영 모드**: RunPod **Pod** 단일. 자동 배포는 [Infra/runpod/deploy.py](../../Infra/runpod/deploy.py)가 SDK로 처리

## 인계 작업 1회성 셋업

### 1. Docker Hub

- 계정 + private repo `bareun-speech-worker` 생성
- repo 전체 경로: `<dh-user>/bareun-speech-worker`

### 2. HuggingFace 토큰

- https://huggingface.co/settings/tokens — fine-grained token, repo `seunghun9927/bareun-wav2vec2-korean-phoneme` **Read**

### 3. RunPod API 키

- https://www.runpod.io/console/user/settings → API Keys
- Pod write 권한 가진 키 발급

### 4. Jenkins 자격 — JCasC 기반 자동 등록

이 프로젝트의 Jenkins는 **JCasC(Jenkins Configuration as Code)** 패턴으로 운영됩니다 ([Infra/Jenkins/casc/jenkins.yaml](../../Infra/Jenkins/casc/jenkins.yaml)). 모든 자격은 `Infra/Jenkins/.env`에서 환경변수로 들어가 jenkins.yaml의 `${VAR}`로 치환됨. **Jenkins 볼륨이 날아가도 `.env`만 보존하면 자격 전체가 재구성됨**.

RunPod 워커 배포 자격은 **하나의 공유 file credential `deploy_env_runpod`** 으로 통합돼 있음 (speech-worker / conversation-worker 둘 다 같은 .env에서 RUNPOD_API_KEY / HF_TOKEN / KAFKA_BOOTSTRAP_SERVERS / HF_GEMMA_* 를 가져옴). Pod별로 달라지는 값(`POD_NAME`, `POD_CONTAINER_DISK_GB`)은 Jenkinsfile stage에서 export.

`Infra/Jenkins/.env`에 다음 채움:

```bash
# 공유 runpod .env (speech-worker + conversation-worker) base64
DEPLOY_ENV_RUNPOD_B64=<base64>

# Docker Hub 자격
DOCKERHUB_USERNAME=<dh-user>
DOCKERHUB_PASSWORD=<dh-pat>     # 비밀번호 대신 PAT 권장
```

`DEPLOY_ENV_RUNPOD_B64` 만드는 절차:

1. 로컬에서 `Infra/runpod/.env.example`을 복사해 `.env` 채움 (gitignore됨):
   ```
   RUNPOD_API_KEY=rpa_xxxxxxxxxxxxxxxx
   HF_TOKEN=hf_xxxxxxxxxxxxxxxx        # wav2vec2 + Gemma 둘 다 read 가능한 토큰
   KAFKA_BOOTSTRAP_SERVERS=1.2.3.4:9092
   ```
2. base64 인코딩 (한 줄로):
   ```bash
   base64 -w 0 Infra/runpod/.env
   ```
3. 출력을 `Infra/Jenkins/.env`의 `DEPLOY_ENV_RUNPOD_B64=` 값에 붙임.
4. Jenkins 컨테이너 재시작:
   ```bash
   cd Infra/Jenkins
   docker compose up -d --force-recreate jenkins
   ```
5. JCasC가 자동으로 `deploy_env_runpod` (file) + `dockerhub-credentials` (usernamePassword) 등록.

이후 env 항목 추가/변경 시:
- `Infra/runpod/.env` 수정 → base64 다시 인코딩 → `Infra/Jenkins/.env`의 `DEPLOY_ENV_RUNPOD_B64` 값만 교체 → Jenkins 재시작.
- **Jenkins UI 콘솔 작업 0번**. Jenkinsfile도 건드릴 필요 없음.

상태 점검: Jenkins UI → Credentials → `deploy_env_runpod` / `dockerhub-credentials` 두 항목 보임.

### 5. 첫 Jenkins 빌드 트리거

develop merge 시 `CD - Build & Deploy (speech-worker)` 스테이지 자동 실행:

```
1. docker build (HF에서 모델 자동 다운로드 + 굽기, ~10분)
2. docker push  <hub>/bareun-speech-worker:<commit-sha>, :latest
3. python Infra/runpod/deploy.py --image <hub>/bareun-speech-worker:<commit-sha>
     → Pod 처음이면 create
     → 같은 image면 no-op
     → 다른 image면 stop + terminate + create
```

수동 트리거도 가능 — Jenkins UI에서 develop 빌드 재실행.

## 일상 운영

### 새 코드 배포

develop에 머지 → Jenkins 자동 실행 → Pod 자동 갱신. 콘솔 작업 0번.

### 비용 절감 운영 — Terminate ↔ Recreate 패턴

야간/주말 비용 절감을 위해 운영시간 외엔 Pod을 **terminate**(완전 정지)하고, 다음 아침 cron이 새로 **create**한다. Stop/Resume이 아닌 이유: RunPod의 stopped Pod이 며칠 후 resume 실패하는 사례(GPU 재할당 실패, 데이터센터 사정 등)를 회피하기 위함. Recreate는 매번 2~3분 부팅이지만 가용성 측면에서 훨씬 안정적.

#### 수동 조작

`Infra/runpod/control.sh` 한 줄로 모든 조작.

```bash
cd Infra/runpod

./control.sh status              # 현재 Pod 상태 확인
./control.sh start               # 지금 즉시 Pod 생성 (`:latest` 사용)
./control.sh stop                # Pod terminate
./control.sh start --image truffleplanet/bareun-speech-worker:abc123  # 특정 tag로
```

전제: 같은 디렉토리에 `.env` (`RUNPOD_API_KEY`, `KAFKA_BOOTSTRAP_SERVERS`) 또는 셸 export. `python3` + venv면 자동 설치.

운영자가 수동으로 누르는 `start`는 **운영시간 체크를 안 함** — 운영자 의지를 그대로 따름. 새벽에도 띄울 수 있음.

#### 자동화 (EC2 crontab)

```cron
# 평일 9시 start, 19시 stop (KST)
0  9 * * 1-5 /home/ubuntu/S14P31A302/Infra/runpod/control.sh start >> /var/log/runpod.log 2>&1
0 19 * * 1-5 /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod.log 2>&1
# 주말 0시에도 stop (혹시 떠있으면)
0  0 * * 0,6 /home/ubuntu/S14P31A302/Infra/runpod/control.sh stop  >> /var/log/runpod.log 2>&1
```

처음 등록 시: `ubuntu` 유저로 `crontab -e`. 로그는 `tail -f /var/log/runpod.log`로 모니터링.

#### CI/CD와의 정합성

`Jenkinsfile`의 speech-worker 스테이지는 `deploy.py create --respect-hours`를 호출:

- **이미 Pod이 떠 있으면** (운영시간 내): 이미지 rotate (다운타임 ~30~60초)
- **Pod이 없고 운영시간 외**: 이미지만 Docker Hub에 push하고 **Pod 생성은 건너뜀**. 다음 아침 9시 cron이 `:latest`로 자동으로 새 이미지를 받아 띄움.
- **Pod이 없고 운영시간 내**: 즉시 새 Pod 생성

야간 머지가 cron schedule을 침범하지 않음.

#### Stop 동안 트래픽

ai-service의 speech_request는 Kafka 큐에 쌓였다가 다음날 9시 Pod 시작 후 자동 소진. **요청 손실 0**. Kafka retention (기본 7일) 안에 들어오면 됨.

### Pod 로그 확인

RunPod 콘솔 → Pod 클릭 → Logs 탭. 실시간 tail / 검색.

부팅 직후 정상 로그 시퀀스:
1. `Loading PhonemeRecognizer checkpoint=/models/asr ... device=cuda`
2. `PhonemeRecognizer ready (sample_rate=16000)`
3. `speech-worker (kafka) consuming 'speech_request' group='speech-worker-group-speech' bootstrap=...`
4. 첫 요청 시 `Received speech_request: jobId=...` → `Published to speech_response: jobId=...`

## 환경변수 정리

### `Infra/main_api/.env` (Jenkins credential `deploy_env_main_api`)

이번 변경으로 추가할 항목 **없음**. `DEV_KAFKA_BOOTSTRAP_SERVERS` 기존 값 그대로 사용. ai-service가 같은 Kafka에 publish하면 RunPod speech-worker가 받음.

### Jenkins credentials

위 §4. 자격 store에 등록.

### RunPod Pod env

`Infra/runpod/deploy.py`가 자동 주입. 수동 설정 불필요. 추가하려면 `deploy.py` 의 `_build_pod_env()`에 키 추가.

### `BE/speech-worker/.env` (로컬 dev)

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

- **모든 word가 `userPronunciation=""` + `notice.type="reading_performance"`** (WS1 이후)
  - utterance 가드 트리거. canonical/realized 음소 길이 차이 큼.
  - 마이크 품질 / SNR / 사용자가 다른 문장 읽음 등이 원인. 해결책은 모델/임계값 영역.
  - WS1 이전 버전이라면 동일 증상이 `userPronunciation="(불명확)"` + `feedback[0].type="읽기 오류"`로 나타남.

- **Jenkins `deploy.py` 에서 `runpod.get_pods()` 가 비어있다는데 콘솔엔 Pod 존재**
  - `RUNPOD_API_KEY`가 다른 workspace 키. 콘솔에서 키 발급 시 올바른 workspace에 있는지 확인.

- **`deploy.py` 가 rotate 후 새 Pod가 즉시 healthy 안 됨**
  - 모델 굽힌 이미지라 첫 ASR 호출 시 transformers init + CUDA warmup ~10초. 정상.

- **콘솔에서 stop된 Pod이 resume 안 됨 (며칠 후)**
  - GPU 가용성 문제 or 데이터센터에서 stopped Pod이 evict됨. 정상이며, 본 운영 패턴(terminate↔recreate)이 이 문제를 회피하기 위해 채택됨. 콘솔에서 stop된 Pod을 terminate한 후 `./control.sh start` 호출 → 새 Pod 생성. 동작 무관.

- **cron이 안 도는 듯**
  - `tail /var/log/runpod.log` 확인. cron이 실행은 했는데 실패한다면 보통 `.env` 미발견 또는 `RUNPOD_API_KEY` 미설정. `Infra/runpod/.env`가 EC2 deploy 디렉토리에 있는지 확인. 또는 cron 환경엔 PATH가 좁아 `python3` 못 찾으면 절대 경로(`/usr/bin/python3`) 명시.

## 후속 작업 시점

다음 마일스톤 (이 MR 외):

1. **stop/start 자동화 cron 도입** — 운영 사용 패턴 안정화 후
2. **Pod 다중 (HA)** — Pod 한 대 SPOF가 문제될 만큼 트래픽 늘면. consumer group 같은 그룹 ID로 N대 띄우면 partition 분산
3. **Network Volume 도입** — 모델 자주 swap할 필요 생기면 (현재는 이미지에 굽혀서 swap=재빌드)
4. **Conversation worker 신설** — 실제 Gemma 와이어링, mock-ai-worker 자리에
5. **Loki 로그 통합** — `python-logging-loki` 추가 + `LOKI_PUSH_URL` 환경변수
