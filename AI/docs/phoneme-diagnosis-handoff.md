# 음소 진단 파이프라인 인수인계 (2026-05-12)

`AI/packages/` 4개 패키지(common · g2p · asr · scoring · feedback)가 만들어내는
"학습자 발음 → 한국어 피드백" 파이프라인의 현재 구현 상태와 남은 작업을 정리한다.
ASR 학습 자체는 별도 문서 `asr-handoff.md` / `asr-results.md` 참조.

---

## 1. 현재 위치 한 줄

> 음성 → ASR(음소 시퀀스) → 정렬 → 진단 → L1 시그니처 → 한국어 피드백, 전 단계가 동작.
> Native 오탐(FP) 방어 3중 게이트(`surface_policy=l1_only`, GOP ratio, ASR posterior, 그리고 reading-performance 게이트)로 audit 기준 native FP를 약 52% → 14% 수준까지 낮춤. Stage 3 balanced 체크포인트(val PER 4.63%, test PER 8.41%)가 production winner.

---

## 2. 파이프라인 한눈에

```
WAV (16kHz mono)
  │
  ├─ [선택] Whisper word-timestamps ── Reading-performance gate (Part 0)
  │                                      └─ FILLER / RESTART / MUMBLING /
  │                                         LEXICAL_INS/OMI/SUB 감지 시 즉시 종료
  │
  ├─ G2P (g2pk2 + rule_traces) ─► canonical_phonemes (K-SAMPA), rule_traces[]
  │
  └─ ASR (wav2vec2-CTC, K-SAMPA 39 vocab) ─► realized_phonemes, posteriors, logits, emission_frames
            │
            └─ ctc_forced_align(canonical, logits) ─► ForcedAlignSpan[] (선택)
  │
  ▼
diagnose_utterance(...)
  ├─ utterance guard (길이/편차)
  ├─ align_phonemes (jiwer Levenshtein)
  ├─ ASR posterior gate (< 0.55 → suppress)
  ├─ GOP ratio gate (≥ 0.75 → suppress, 또는 forced-align 점수 낮으면 DISTORTION)
  ├─ Forced-align DISTORTION (equal op + 점수 < −1.5 → DISTORTION 발화)
  ├─ rule_trace 매핑 → PHONOLOGICAL_RULE_NONAPPLICATION
  └─ 최종 error rate guard (≥30% AND ≥3 errors → 전체 폐기)
  │
  ▼
attach_l1_signatures(errors, L1) ─► L1 시그니처 매칭 (VI/ZH/JA)
  │
  ▼
build_feedback(errors, input_text, surface_policy="l1_only")
  ├─ surface 정책 적용 (l1_only / l1_plus_process / all)
  ├─ Korean message 템플릿
  ├─ HighlightSpan (한글 char 좌표)
  └─ DrillPair (canonical/realized + example_words, utterance 내 dedupe)
```

---

## 3. 패키지별 책임과 모듈

| 패키지 | 핵심 모듈 | 산출물 |
|---|---|---|
| `bareun-common` | `schemas.py`, `taxonomy.py` | `G2PResult`, `ASRResult`, `ForcedAlignSpan`, `DiagnosisTags`, `FeedbackResult`, `L1Signature`, `PhonologicalProcess` |
| `bareun-g2p` | `g2pk2_wrapper.py` | `G2PResult` + `RuleTrace` (14종 음운 규칙) |
| `bareun-asr` | `inference.py`, `decoding.py`, `forced_align.py` | `PhonemeRecognizer`, `TranscribeOutput(logits, emission_frames)`, `ctc_forced_align` |
| `bareun-scoring` | `alignment.py`, `diagnosis.py`, `confidence.py`, `reading_performance.py` | `UtteranceDiagnosis`, `DiagnosedError`, GOP, Part 0 게이트 |
| `bareun-feedback` | `builder.py`, `l1_signatures.py`, `messages.py` | `FeedbackResult`, L1 시그니처 매칭 + 한국어 메시지 |

---

## 4. Production 체크포인트와 디코딩 설정

- 체크포인트: `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`
- 베이스: `kresnik/wav2vec2-large-xlsr-korean`
- 메트릭: val PER **4.63%**, test PER **8.41%** (stratified seoul / zeroth_korean — `asr-results.md` "Final winner" 절 참고)
- 정규화: `peak` (~−3 dBFS), 16kHz mono float32
- 인퍼런스 디바이스: 학습 GPU 3 (V100 32GB), 서빙 목표 RunPod L4 24GB (`Pod` 모드)
- vocab: `AI/data/dataset_build/artifacts/combined/vocab.json` (39 entries: `<pad>`, `<unk>`, `|`, 36 K-SAMPA)
- Stage 4 SpecAugment / Stage 5 cosine 둘 다 음수 결과 — Stage 3 balanced가 ceiling 후보

---

## 5. 오탐(FP) 방어 설계 — 가장 중요한 결정

> 학습자 신뢰 위에 모든 게 올라가므로, 잘못된 진단 1건이 놓친 진단 1건보다 훨씬 비싸다.
> 모든 임계값은 false-positive 보수적으로 튜닝되어 있다.

### 5-1. 3단계 게이트

| 단계 | 위치 | 임계값 | 출처 |
|---|---|---|---|
| Utterance guard | `diagnosis._utterance_guard` | 길이 < 3 / 편차 > 50% / 최종 error_rate > 30% AND ≥3 errors | native audit 50 utt |
| ASR posterior | `diagnosis` per-op | < 0.55 → suppress (sub/ins만) | native audit, 0.50도 FP 살아남음 |
| GOP ratio | `confidence.compute_substitution_gop` | canonical/realized ≥ 0.75 → suppress (sub만) | native audit, 0.60→0.75 |
| Reading gate | `reading_performance.detect_reading_performance` | mumble logprob −0.7 / char edit rate 40% | 53% → 3.3% (char-level 전환 후) |
| Surface policy | `bareun_feedback.builder._should_surface` | `l1_only` (default), `l1_plus_process`, `all` | native FP 52% → 14% |

### 5-2. Surface policy 결정 로직

```
l1_only          (default) : L1 시그니처가 붙은 error만 surface
l1_plus_process            : 위 + PhonologicalProcess가 붙은 error
all              (debug)   : 모든 error (generic substitution 포함)
```

UI는 raw `UtteranceDiagnosis`를 별도로 가져갈 수 있다 — surface 정책은 메시지/하이라이트/drill에만 적용됨. dev/QA 도구는 `all`로 호출.

### 5-3. Reading-performance 게이트 (Part 0)

faster-whisper word-level + Silero VAD(선택) 기반, 음소 진단 전에 발화 자체가 분석 가능한지 판별.
**char-level Levenshtein**으로 전환한 게 핵심 — Whisper KO가 어절을 음절 단위로 쪼개기 때문에 word-level은 native에서 53% FP가 났다.

---

## 6. 최근 완료 작업 (2026-05-12 기준)

### `AI/Feat/114-Scoring` 브랜치 산출물 (이 브랜치)

- **Coverage matrix**: [scoring-coverage-matrix.md](scoring-coverage-matrix.md) — 문서 ↔ enum ↔ matcher ↔ template 3축 정합성을 표 한 장으로 enumerate. 빨간 셀(누락)을 모두 enumerate하여 P2/P3 deferred 항목과 구분.
- **BE 응답 컨트랙트 핀**: [be-ai-contract.md](be-ai-contract.md) — `wordResults` 형식을 정식 컨트랙트로 결정. 어댑터 인터페이스(`to_word_results`) 시그니처 + L1Signature/Process → 한국어 type 라벨 룩업표 명세. P4 통합 브랜치가 즉시 구현 시작 가능.
- **Matcher 1건 추가**: `VI_NORTHERN_R_FRICATIVE` ([l1_signatures.py](../packages/feedback/src/bareun_feedback/l1_signatures.py)) — 어두 ㄹ → sibilant.
- **Template 보강**: 누락 drill 8건 + DISTORTION generic 폴백 2건 ([templates.py](../packages/feedback/src/bareun_feedback/templates.py)).
- **신규 unit 테스트 84건**: [test_l1_coverage.py](../packages/feedback/tests/test_l1_coverage.py) (20개 L1 시그니처 fixture 자동 검증 + 누락 가드 4건), [test_template_coverage.py](../packages/feedback/tests/test_template_coverage.py) (process/drill/슬롯/empty drill 가드). 전체 190/190 통과.
- **Foreign baseline audit 완료**: Zeroth 영어권 화자 3명 200 utts. `surface=l1_only`에서 0/200 (0%) FP, `surface=all`에서 12% raw 오류율. 결과 [outputs/audit/foreign_english_baseline_summary.txt](../outputs/audit/foreign_english_baseline_summary.txt), 분석은 [scoring-coverage-matrix.md §8.1](scoring-coverage-matrix.md). 영어 L1은 VI/ZH/JA 매처 외부이므로 매처 recall 검증은 AIHub 505 도착 후 §8.2.

### `AI/Feat/79-phoneme-seq-training` 브랜치 기준 최근 커밋 10건:

```
a8f5f54 feat: DISTORTION form 활성화 — CTC forced alignment 기반 조음 왜곡 감지
7a93fe1 feat: eval_split 스크립트 — 체크포인트 held-out 평가 (Stage 8 test-set 단일 실행용)
e843c91 docs: asr-results — Stage 4 SpecAugment / Stage 5 cosine 실험 결과 및 최종 winner 정리
ee28838 feat: E2E 진단 스크립트 — reading gate 통합 + surface_policy / whisper 옵션 추가
6c40a57 feat: bareun-scoring — reading-performance gate (Part 0)
1063de6 feat: bareun-feedback — surface_policy 토글로 FP 방어 (기본값 l1_only)
a1dbef8 chore: uv.lock 동기화 + ai-demo extra
085a927 feat: E2E 진단 스크립트 + g2p_trace 프로토타입 (FP audit 포함)
97454ed feat: Stage 5 cosine 스케줄러 ablation experiment
ef2d16b feat: AI 종합 데모 서버 (Phase 1: ASR + G2P 카드)
```

핵심 산출물:

- **L1 시그니처 매처 (VI/ZH/JA 23종)** — `bareun_feedback/l1_signatures.py`
- **한국어 메시지/하이라이트/drill 빌더** — `bareun_feedback/builder.py` (utterance 내 drill dedupe)
- **GOP 근사** — `bareun_scoring/confidence.py` (greedy emission frame의 canonical posterior)
- **Reading-performance gate** — `bareun_scoring/reading_performance.py`, 12 테스트
- **DISTORTION form (2-path)** — `bareun_scoring/diagnosis.py`, 7 테스트
- **CTC forced alignment** — `bareun_asr/forced_align.py` (torchaudio 의존, 실패 시 graceful None)
- **E2E 진단 스크립트** — `AI/scripts/diagnose_e2e.py` (reading gate · surface_policy · whisper 옵션)
- **eval_split** — `AI/scripts/eval_split.py` (Stage 8 held-out PER 단일 실행)

전체 테스트: **190/190 통과** (`uv run pytest packages/`). 직전 baseline은 106개 — `AI/Feat/114-Scoring`에서 84개(coverage + template 가드) 추가.

---

## 7. 남은 작업 (우선순위 순)

### P1. 학습자(L2) 데이터 캘리브레이션 ★ 가장 중요

**문제**: 현재 모든 임계값(`min_posterior=0.55`, `max_gop_ratio_suppress=0.75`, `distortion_score=−1.5`, `lex_swap_rate=0.40`)은 **native 한국어 audit 50건** 기준으로 보수적으로 튜닝됨. 학습자 데이터에서는 over-suppress(놓침)가 발생할 가능성 큼.

**필요한 것**:
- VI/ZH/JA 학습자 발화 30~50건씩 라벨링 (L1 시그니처 정답 + 명백한 오류 / 정상 변이 / 모호 케이스 구분)
- audit 스크립트로 각 임계값을 grid search → recall@precision 곡선 그리기
- 임계값을 학습자 분포에 맞춰 살짝 완화 (`min_posterior` 0.55→0.45 등) 후 FP가 다시 튀지 않는지 확인

**시작 지점**: `AI/scripts/diagnose_e2e.py --surface all --audit-out audit.jsonl` 결과를 라벨링 도구로 옮기는 게 가장 빠름. raw `UtteranceDiagnosis`까지 audit JSON에 포함되어 있어 후처리에서 threshold 재계산 가능.

### P2. 운율 시그니처 3종 활성화

`L1Signature`에 정의는 있으나 매처가 비어있음:
- `ZH_TONAL_INTERFERENCE`
- `JA_MORA_TIMING`
- `VI_TONAL_INTERFERENCE`

이들은 segment 수준이 아니라 **prosody**(F0 곡선, 음절 duration, 강세) 신호가 필요. 현재 파이프라인에 prosody feature가 없으므로 다음 중 하나가 필요:

- 옵션 A: `bareun_scoring`에 F0 추출(`librosa.pyin` 또는 `pyworld`) + 음절 duration ratio 계산 모듈 추가
- 옵션 B: 일단 ASR posterior 기반 heuristic으로 시작 (예: ZH_TONAL = 모든 vowel posterior 0.45~0.65 사이로 균질하면 의심)

L2 learner data가 있어야 어느 쪽이든 검증 가능 — P1과 함께 진행 권장.

### P3. DISTORTION 서브도메인 분류

현재 `_diagnose_distortion()`은 `ConsonantSubdomain`/`VowelSubdomain`을 `None`으로 둠. 다음이 가능해지면 세분화:
- `LARYNGEAL_3WAY_DISTORTION` — 같은 triplet 안에서 VOT만 drift (예: 평음을 약간 강하게)
- `VOWEL_FORMANT_SHIFT` — F1/F2 측정 필요 → librosa formant 추출

P1 learner data + formant 추출 모듈이 같이 필요.

### P4. BE / FE 통합 (`AI/Feat/113-Integration`에서 진행)

응답 컨트랙트는 [be-ai-contract.md](be-ai-contract.md)에서 핀 박혔다 (`wordResults` 형식 유지 + speech-worker 측 어댑터).

**완료**:
- `BE/speech-worker/` 신설 — mock-ai-worker와 동렬에 위치하는 Kafka consumer + transport-agnostic 코어. `bareun_*` 패키지를 path 의존성으로 import.
- 어댑터 + L1/Process 한국어 라벨 룩업 → [BE/speech-worker/app/adapters/](../../BE/speech-worker/app/adapters/).
- mock-ai-worker에 `MOCK_SPEECH_ENABLED` / `MOCK_CONVERSATION_ENABLED` env 토글 추가 — local compose에서는 speech가 ai-worker로, conversation은 mock으로 분담.
- docker-compose.local.yaml에 `speech-worker` 서비스 + 체크포인트/vocab 볼륨 마운트.
- In-process E2E smoke (실 wav 파일 + 실 ASR) 통과 — CPU 5초/10초 음성, wordResults 응답 형식 정확.
- speech-worker 자체 unit 50건 + AI 패키지 회귀 222건 모두 통과.

**후속**:
- 사용자 환경에서 `docker compose up` 검증 (이 워크트리에는 docker 부재).
- RunPod Pod 이미지 빌드 + 모델 weight 배포 (`Infra/Feat/runpod-deploy`).
- L4 24GB 추론 latency 측정 (목표 end-to-end < 3s for 5-second utterance).
- Conversation worker 실제 AI 와이어링 (`AI/Feat/conversation-worker`, Whisper + LLM 튜터).

FE/core-service는 wordResults 컨트랙트가 동일하므로 무수정.

### P5. Stage 6+ ASR 모델 실험 (선택)

Stage 3 balanced가 ceiling 후보지만, 만약 학습자 데이터에서 코너 케이스 PER가 살아남으면:
- `facebook/wav2vec2-xls-r-300m` 또는 `1b` 시도
- 코드 변경 없음 — Hydra config `model=...`만 바꾸면 됨
- 단, V100 32GB로 1b 학습은 batch=4 + grad_accum 권장

### P6. faster-whisper 의존성 결정

현재 reading gate는 외부 word-level 결과만 받는 구조 — Whisper 자체는 demo extra에만 들어가 있다. Production에서 reading gate를 켜려면 `bareun-feedback` 혹은 ai-service에 `faster-whisper`를 정식 의존성으로 추가해야 한다. 분량(~1.5GB CTranslate2 모델 + RAM) 영향 검토 필요.

---

## 8. 빠른 시작 (다음 작업자용)

```bash
# 환경 점검
make setup                           # uv sync + pre-commit
uv run pytest packages/              # 106 tests, 모두 통과해야 정상

# 단일 발화 E2E 진단
uv run python scripts/diagnose_e2e.py \
    --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \
    --vocab data/dataset_build/artifacts/combined/vocab.json \
    --wav some_learner.wav --text "안녕하세요" --l1 VI \
    --surface l1_only

# Stage 8 held-out 평가 (test set, 한 번만 사용)
uv run python scripts/eval_split.py \
    --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \
    --manifest data/dataset_build/artifacts/combined/manifest_test.jsonl \
    --device cuda:3 --batch-size 16

# Reading gate audit
uv run python scripts/diagnose_e2e.py \
    --reading-gate --whisper-model small \
    --audit-out audit.jsonl --surface all   # 모든 진단 통과시킨 raw 결과
```

---

## 9. 핵심 함정 (Gotchas)

1. **Python 3.11 고정** (3.12 금지) — Hydra 호환성. `requires-python = ">=3.11,<3.12"`로 모든 패키지에 명시되어 있음.
2. **vocab.json 분리 배포** — 체크포인트 디렉토리에 vocab.json을 함께 두지 말 것. `data/dataset_build/artifacts/combined/vocab.json`이 single source. `asr-dataset-handoff.md` §2 참고.
3. **manifest source 분기** — `seoul`은 `seoul_processed/` prefix, `zeroth_korean`은 `data/` prefix. 한쪽만 사용하면 데이터 절반이 silent drop.
4. **DISTORTION는 op.op=="equal"** — `DiagnosedError.op.op == "equal"`이지만 `tags.error_form == DISTORTION`인 케이스가 있다. ErrorForm으로만 분기할 것, AlignOp의 op로 분기하면 distortion이 누락된다.
5. **`logits`는 raw (pre-softmax)** — `TranscribeOutput.logits`는 softmax 적용 전. `ctc_forced_align`은 내부에서 log_softmax 처리. 외부에서 또 softmax 적용하지 말 것.
6. **DiagnosedError 재빌드 시 conf 필드 누락 주의** — `attach_l1_signatures`가 새 `DiagnosedError`를 만들 때 `asr_posterior`, `canonical_posterior`, `forced_align_score`를 빼먹지 말 것 (severity 판정 실패함). 과거 실제로 회귀 났음.
7. **rule_trace char_span은 NFD 좌표가 아닌 composed 한글 좌표** — `_build_char_to_phoneme_ranges`가 변환을 담당. 초성 ㅇ은 phoneme을 생성하지 않으므로 ranges가 비어있는 character가 있다.
8. **GPU 인덱스 고정** — 학습은 `CUDA_VISIBLE_DEVICES=3` (V100 32GB)로 하드 코딩. inference/평가 스크립트도 학습이 idle한지 확인하고 GPU 3을 재사용하는 게 안전.

---

## 10. 참고 문서

| 주제 | 문서 |
|---|---|
| 진단 taxonomy 정의 (음운 변화 + 조음 장애) | `docs/음운변화, 조음장애 유형 정의.md` |
| ASR 데이터셋 / wav 경로 함정 | `docs/asr-dataset-handoff.md` |
| ASR 학습 결과 / Stage 별 ablation | `docs/asr-results.md` |
| ASR Stage 1.5 전처리 ablation | `docs/asr-stage1.5-preprocessing.md` |
| 서빙 핸드오프 (RunPod L4) | `docs/asr-serving-handoff.md` |
| TTS 평가 프로토콜 | `docs/tts-evaluation-protocol.md` |
| 프로젝트 setup | `docs/setup-guide.md` |
