# Conversation 400 hotfix — Gemma chat_template 누락 (2026-05-19)

> **2026-05-20 진단 정정 (Track S 참조)** — 본 5/19 문서의 root cause 진단 (`HF_GEMMA_REPO_ID` 가 base 변종으로 빌드됨) 은 **부분적으로만 옳다**. Gemma 4 E4B-it (instruct) 는 chat_template 을 `tokenizer_config.json` 의 필드가 아니라 **별도 `chat_template.jinja` 파일** 에 분리해서 가지고 있다 (멀티모달 모델의 새 패턴). 따라서 instruct 변종으로 굽혀도 5/19 hotfix 의 `_has_chat_template` 가드가 false-positive 로 거절한다. 실제 fix:
> - `_has_chat_template` 가 3 source 모두 검사 (tokenizer_config 필드 / `chat_template.jinja` 파일 / processor_config 필드 중 하나라도 있으면 통과)
> - `_command()` 가 `chat_template.jinja` 발견 시 vLLM 의 `--chat-template <path>` 인자로 자동 전달
> - Dockerfile build-time guard 도 같은 3-way 검사로 보강
>
> Jenkinsfile 의 instruct-only guard 와 .env.example 의 강조 주석은 **다른** 사고 (운영자가 실수로 base 명시) 의 안전망으로 유효 — 그대로 유지.

---


## 증상

운영 conversation Pod (RunPod, `bareun-conversation-worker`) 에서 첫 회화
요청 처리 시 vLLM OpenAI 호환 chat completions 가 400 으로 즉시 거절:

```
openai.BadRequestError: Error code: 400 - {'error': {
  'message': 'As of transformers v4.44, default chat template is no longer
              allowed, so you must provide a chat template if the tokenizer
              does not define one.',
  'type': 'BadRequestError', 'param': None, 'code': 400}}
```

스택은 `AI/packages/conversation/src/bareun_conversation/client.py:104` 의
`self.client.chat.completions.create` 에서 표면화.

## Root cause

- `Jenkinsfile` 의 conversation 빌드 스테이지가 `HF_GEMMA_REPO_ID` 기본값을
  **base** 모델 (`google/gemma-4-E4B`) 로 지정.
- base Gemma 4 의 `tokenizer_config.json` 에는 `chat_template` 필드가 없음.
- transformers v4.44 부터 라이브러리가 내부 default chat template 폴백을
  제거. tokenizer 가 직접 들고 있어야만 chat completions 가 동작.
- vLLM 0.20 은 이 정책을 그대로 따르므로 OpenAI `/v1/chat/completions` 호출
  전부가 400 으로 거절됨.
- Dockerfile ARG 기본값은 `-it` 였으나 Jenkins `--build-arg` 가 base 로
  덮어쓰고 있어서 prod 이미지는 chat_template 없는 base 스냅샷이 굽혀짐.
- 추가로 `--build-arg HF_GEMMA_FILE=gemma-4-e4b.gguf` 는 llama.cpp 시대의
  잔재. 현재 Dockerfile (vLLM 전환 후) 은 이 ARG 를 받지 않으므로 의미
  없는 노이즈.

## 채택한 해결안 — Option 1 (모델 교체) + 안전망 강화

세 가지 선택지 중 가장 낮은 위험을 가진 **모델 교체** 를 택함. 운영 코드
경로 (`client.py`, `pipeline.py`) 는 변경하지 않고 빌드 인자만 고친다.

1. **`Jenkinsfile`** — conversation 빌드 스테이지의 `HF_GEMMA_REPO_ID`
   기본값을 `google/gemma-4-E4B-it` 로 변경. 폐기된 `HF_GEMMA_FILE` ARG
   제거. 가독성 위해 `llama.cpp + GGUF` 주석을 `vLLM + safetensors` 로
   고침.
2. **`Infra/Jenkins/.env.example`**, **`Infra/runpod/.env.example`** —
   동일 단어로 동기화. base 모델 사용 시 chat_template 누락 → 400 이
   라는 경고 주석 추가.
3. **`BE/conversation-worker/Dockerfile`** — 기존 `-it` 기본값 위에
   설명 주석을 추가해 future operator 가 base 변종으로 회귀하지 않도록
   기록.
4. **`BE/conversation-worker/app/core/vllm_server.py`** — Pod 부팅 단계
   에 `_has_chat_template(GEMMA_MODEL_DIR)` 검사 추가. base 스냅샷을
   잘못 굽거나 `GEMMA_MODEL_DIR` 가 잘못된 디렉토리를 가리키면 `start()`
   가 `RuntimeError` 로 즉시 실패한다. 운영 트래픽이 들어와 첫 400 을
   맞기 전에 health endpoint 가 DOWN 으로 떨어지므로 orchestrator 가
   Pod 을 재시작 / alert 한다.
5. **`tests/test_vllm_chat_template_guard.py`** — `_has_chat_template` 의
   true/false/permissive 케이스 + `start()` 가 chat_template 누락 시
   `RuntimeError` 를 던지는 회귀 가드.

API 호출 방식 변경 (Option 3) 은 폐기. raw `/v1/completions` 로 바꾸려면
프롬프트 직조 + JSON 모드 + 재시도 로직을 모두 다시 만들어야 해 위험 대비
이득이 없다. base 모델에 강제로 `--chat-template` 을 주입하는 Option 2 는
"강제 폴백" 이므로 잘 검증된 instruct 변종으로 교체하는 게 우선.

## 검증

```bash
source ~/.local/bareun-env.sh 2>/dev/null || true
(cd BE/conversation-worker && uv run pytest -q)
# → 51 passed (44 기존 + 7 신규 가드)
```

local smoke (vLLM + GGUF 직접 띄우기) 는 V100 점유 중이라 생략. 다음 단계는
Jenkins 의 conversation 빌드를 한 번 돌려 다음을 확인하는 것:

1. Pod log 에 `tokenizer_config.json chat_template` 관련 RuntimeError 없음.
2. 첫 회화 요청이 200 으로 응답 (FE `conversation` 페이지에서 메시지 한
   번 보내면 충분).
3. RunPod console 에서 `desiredStatus=RUNNING` 유지 + health `UP`.

## 롤백

문제가 생기면 다음 한 줄이면 원상복구 — 단, base 모델로 돌아가면 다시 400
이 재발하므로 의미 있는 롤백은 **이전 Pod 이미지 tag 로 되돌리는 것** 이
다. RunPod console 에서 직접 image rotate 하거나:

```bash
# 이전 stable image tag (Jenkins 빌드 history 에서 확인 후 적용).
HF_GEMMA_REPO_ID=google/gemma-4-E4B-it \
  python Infra/runpod/deploy.py create --image <prev-tag>
```

Jenkinsfile / Dockerfile 변경 자체를 되돌리고 싶다면 `git revert
<hotfix-commit-sha>` 로 충분. 그렇게 해도 다음 빌드에서 다시 base 모델로
회귀해 400 이 재발한다는 점만 기억할 것.

## 영향 범위

| 컴포넌트 | 변경 |
| --- | --- |
| `Jenkinsfile` | conversation 빌드 stage default 변경 |
| `BE/conversation-worker/Dockerfile` | 주석 보강 |
| `BE/conversation-worker/app/core/vllm_server.py` | 부팅 가드 추가 |
| `BE/conversation-worker/tests/test_vllm_chat_template_guard.py` | 신규 |
| `Infra/Jenkins/.env.example`, `Infra/runpod/.env.example` | 주석 동기화 |
| `AI/docs/conversation-chat-template-hotfix-2026-05-19.md` | 본 문서 |

`AI/packages/conversation/...` 및 `BE/conversation-worker/app/core/pipeline.py`
는 무수정 — 회화 데이터 컨트랙트 / mock-ai-worker 호환성 영향 없음.
