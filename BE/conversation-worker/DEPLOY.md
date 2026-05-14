# conversation-worker 배포 인수인계

대상: 인프라 운영자. speech-worker와 같은 RunPod Pod + Kafka 구조의 자매 워커.
[BE/speech-worker/DEPLOY.md](../speech-worker/DEPLOY.md)와 1:1 미러이므로 여기에는
**다른 부분만** 적는다. 공통 운영(자격 등록, cron, 트러블슈팅)은 speech-worker
문서를 따른다.

## 한눈에 — 전체 흐름

```
   EC2 ai-service ────conversation_request───▶ ┌─────────────────┐
                                                │  GCP Kafka      │
                  ◀──conversation_response──── │                 │
                                                └─────────────────┘
                                                      ▲ ▼
                                  ┌──────────────────────────────────┐
                                  │  RunPod Pod (별개)               │
                                  │   conversation-worker            │
                                  │   ├─ vllm (subprocess)           │
                                  │   │    Gemma 4 E4B-it bf16, GPU  │
                                  │   └─ Kafka consumer / producer   │
                                  └──────────────────────────────────┘
```

* **Kafka 토픽**: `conversation_request` / `conversation_response` (speech-worker는 `speech_*`)
* **모델**: `google/gemma-4-E4B-it`의 safetensors snapshot이 빌드 시 `/models/gemma`에 굽힘 (vLLM이 디렉토리에서 로드)
* **컨테이너 레지스트리**: Docker Hub private (`<user>/bareun-conversation-worker`)
* **Pod 이름**: `bareun-conversation-worker` (speech-worker Pod은 `bareun-speech-worker` — 같은 RunPod 계정에서 공존)

## 인계 작업 1회성 셋업

speech-worker와 자격을 공유하므로 추가 셋업은 두 가지뿐:

### A. HuggingFace 토큰 — Gemma 라이센스 동의

1. https://huggingface.co/google/gemma-4-E4B-it 에서 **계정으로 라이센스 동의** (gated).
2. 기존 `deploy_env_runpod` .env의 `HF_TOKEN`이 가리키는 fine-grained token에 이 repo **Read** 권한 추가. 토큰을 새로 발급할 필요 없음 — speech-worker도 같은 토큰을 사용.

### B. Docker Hub repo 생성

`<dh-user>/bareun-conversation-worker` private repo. speech-worker repo와 동일한 계정/팀.

JCasC credential / Jenkins env (`DEPLOY_ENV_RUNPOD_B64`, `dockerhub-credentials`) 은 이미 등록돼 있음 — **추가 작업 없음**.

## 빌드 & 배포 — Jenkinsfile

develop merge 시 `CD - Build & Deploy (conversation-worker)` 스테이지가
speech-worker stage와 **병렬로** 돈다. 둘은 같은 `deploy_env_runpod`
credential을 받지만 stage 자체에서 `POD_NAME` / `POD_CONTAINER_DISK_GB`
를 export해 각자의 Pod을 다룬다.

```
1. docker build (HF에서 Gemma safetensors snapshot 다운로드 + 굽기, ~5-10분 / ~16GB)
2. docker push  <hub>/bareun-conversation-worker:<commit-sha>, :latest
3. POD_NAME=bareun-conversation-worker python Infra/runpod/deploy.py create --image ... --respect-hours
     → conversation Pod만 rotate. speech Pod은 무관.
```

## 일상 운영

speech-worker와 동일. control.sh를 수동 실행할 때만 `POD_NAME` 셸 prefix:

```bash
cd Infra/runpod
POD_NAME=bareun-conversation-worker ./control.sh status
POD_NAME=bareun-conversation-worker ./control.sh stop
POD_NAME=bareun-conversation-worker ./control.sh start    # IMAGE 기본값이 conversation으로 자동 결정
```

cron도 speech-worker 항목 옆에 `POD_NAME=` 접두만 다른 라인 추가.

## Pod 부팅 시 로그 시퀀스

```
1. Starting conversation-worker kafka=... gemma=/models/gemma vllm=127.0.0.1:8000
2. Starting vllm: /usr/local/bin/vllm serve /models/gemma --served-model-name gemma-4-e4b ...
3. vllm pid=...
4. vllm ready at http://127.0.0.1:8000/health   # 보통 30~60초 (weight load + CUDA graph)
5. GemmaTutorClient bound to http://127.0.0.1:8000 (model=gemma-4-e4b)
6. conversation-worker (kafka) consuming 'conversation_request' group='conversation-worker-group-conversation' ...
```

`/actuator/health`(포트 8003)은 vllm이 살아있어야 200을 반환한다.
죽으면 503 → orchestrator가 Pod 재시작.

## 트러블슈팅 (speech-worker 문서에 없는 것만)

- **`FileNotFoundError: GEMMA_MODEL_DIR does not exist: /models/gemma`**
  - 빌드 시점 HF 다운로드 실패. Jenkins 로그에서 `huggingface-cli download` 단계 확인.
  - 99%는 `HF_TOKEN`이 Gemma 라이센스 동의 안 한 계정의 토큰. 위 §A 참조.

- **`TimeoutError: vllm not ready within 300s`**
  - vLLM cold-start가 느린 경우. L4 24GB에서 E4B bf16 + CUDA graph 캡처는 30~60초가 정상.
    300초 넘어가면 GPU 미할당 또는 OOM 의심.
  - RunPod 콘솔에서 Pod의 GPU 표시 확인. OOM이면 `VLLM_GPU_MEMORY_UTILIZATION`을 0.85로,
    또는 `VLLM_MAX_MODEL_LEN`을 4096으로 낮춰 KV cache 예약을 줄인다.

- **tutor 응답 매번 `pipeline failed` 또는 `tutor JSON parse failed`**
  - 모델이 JSON 모드를 못 따라가는 경우. `bareun_conversation.client`는 1회 재시도까지 한다.
  - 빈도가 높으면 `TUTOR_TEMPERATURE`를 낮추거나 시스템 프롬프트(`app/core/prompt.py`)를 조정.

- **두 Pod이 같은 RunPod 계정에 떠 있는데 `deploy.py status`가 한 쪽만 보임**
  - `deploy.py`는 `POD_NAME` env로 찾는 단일-Pod 도구. 양쪽 보려면 두 번 호출
    (`./control.sh status` for speech, `POD_NAME=bareun-conversation-worker ./control.sh status` for conversation).

## mock-ai-worker와의 공존

신규 워커가 뜨면 같은 Kafka에 mock-ai-worker도 같은 토픽을 consume 중일
수 있음. consumer group이 다르므로 (`mock-ai-worker-group` vs
`conversation-worker-group-conversation`) **둘 다 응답을 publish해서
ai-service가 같은 jobId에 두 번 결과를 받음** — 마지막에 도착하는 게
이김. 운영 전환 시점에 로컬 compose에서:

```bash
# Infra/main_api/.env
MOCK_CONVERSATION_ENABLED=false
```

로 mock 측 conversation 컨슈머를 끄면 깔끔. speech-worker가 떴을 때
`MOCK_SPEECH_ENABLED=false`로 한 것과 같은 패턴.

## 후속 작업

1. **scenario / category forwarding** — 현재 worker는 시스템 프롬프트를 generic으로 prepend. ai-service가 category를 페이로드에 함께 publish하기 시작하면 `app/core/prompt.py`에 lookup table 추가만으로 시나리오 특화 가능.
2. **HA** — Pod 하나가 SPOF가 될 만큼 트래픽 늘면 같은 consumer group으로 N대. partition 분산은 자동.
