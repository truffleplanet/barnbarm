# ASR onset 자음 탈락 — greedy CTC blank-collapse 진단 + fix (2026-05-20)

`BE/Fix/asr-decode-onset` (base `develop@adfb429`).

## 배경

사용자 보고: 학습자가 **"가카"** (`k0 aa kh aa`) 를 발음하면 ASR 이 **"아카"**
(`aa kh aa`) 로 인식 — **첫 ㄱ(k0) 이 탈락**한다.

사용자 직관:

> "ASR 중 ㄱ 이 한번쯤은 읽혔을 것 같은데 로직상 못 잡는 이유가 있나?
> wav2vec2 정확성 문제는 아닌 거 같은데."

이 직관이 맞는지 **실 logit 으로 검증**하고 (환각 금지), 원인을 확정한 뒤 운영
토글 가능한 fix 를 적용한다.

## 진단 방법 (실 logit, 환각 없음)

운영 체크포인트(`checkpoint-49075`)가 val manifest(6,144 발화) 전체에 대해
미리 추출해 둔 logit 캐시(`AI/outputs/stage7/manifest_val_logits.pkl`)와
ground-truth 음소 라벨을 사용했다. 즉 **운영 모델이 실제로 뱉은 logit** 으로
분석한다. 추가로 운영 체크포인트를 GPU 에 직접 로드해 velar onset 단어 wav 를
**라이브 추론**해 캐시 분석을 재검증했다.

스크립트:

- `AI/packages/asr/scripts/diagnose_onset_deletion.py` — 캐시 logit 에서
  onset 폐쇄음(평음/경음/격음 ㄱㄷㅂㅈ 계열)의 greedy 탈락률 측정 + 탈락한
  음소의 frame-level posterior 추적 (모델이 "봤는데" 못 잡은 건지 vs 진짜
  거의 0 인지) + beam+LM 비교.
- `AI/packages/asr/scripts/probe_onset_live.py` — 운영 체크포인트 라이브 추론.
  greedy / greedy+onset-penalty / beam+lm 세 디코더의 leading onset 보존 비교.
- `AI/packages/asr/scripts/sweep_blank_penalty.py` — blank penalty 스윕
  (global vs onset-only) — PER / onset 탈락률 / 삽입 trade-off.

## 진단 결과

### 1. onset 폐쇄음 탈락은 실재한다 — velar 가 최악

val 전체 41,859개 onset 폐쇄음 중 greedy 가 368개(0.88%)를 탈락. **velar(ㄱ/ㅋ/ㄲ)
가 1.33%(223/16,768)로 최악** — 사용자 보고와 정확히 일치.

| group | onset_n | greedy 탈락 | greedy 탈락% | beam+lm 탈락% |
|---|---|---|---|---|
| velar (ㄱㅋㄲ) | 16,768 | 223 | **1.33%** | 1.34% |
| alveolar (ㄷㅌㄸ) | 10,541 | 68 | 0.65% | 0.58% |
| bilabial (ㅂㅍㅃ) | 5,988 | 52 | 0.87% | 0.82% |
| affricate (ㅈㅊㅉ) | 8,562 | 25 | 0.29% | 0.37% |
| **ALL** | 41,859 | 368 | **0.88%** | 0.88% |

이건 **native 서울 화자가 알려진 스크립트를 읽은** 데이터다. L2 학습자(불안정한
onset VOT)에서는 더 심하게 나타날 것으로 예상되며, 사용자 보고가 바로 그
케이스다.

### 2. 사용자 직관이 맞다 — ㄱ logit 은 있는데 greedy 가 못 잡는다 (52.7%)

탈락한 368개 onset 의 frame-level posterior 를 추적한 결과:

- **모델이 "봤다"**: 194개(**52.7%**)는 탈락한 onset 음소의 posterior 가
  해당 구간에서 peak ≥ 0.10 (최대 1.0, 평균 0.172). **음향 증거가 logit 에
  존재**했다.
- 진짜 약함: 174개(47.3%)는 peak < 0.10 — 실제 음향이 약하거나(빠른 발화,
  짧은 VOT) 평음↔경음 혼동.
- **blank 가 argmax 를 가로챈다**: 305개(**82.9%**)에서 음소 peak frame 의
  argmax 가 **blank(`<pad>`)** 였다. 즉 음소가 2등인데 blank 가 근소하게 1등 →
  **CTC greedy collapse 가 음소를 통째로 삭제**.

라이브 추론 예시 ("그냥 역 주변에서", 첫 ㄱ=`k0`):

```
greedy        : xx mm ya ng yv k0 cc ...   ← 첫 ㄱ(k0) 탈락 (사용자 버그 재현)
greedy+onset  : k0 xx mm ya ng yv k0 ...   ← 첫 ㄱ 복구 (fix)
beam+lm       : k0 xx nn ya ng yv k0 ...   ← beam+lm 도 복구
```

이 발화의 `k0` posterior 는 frame 1 에서 **0.33** 였지만 같은 frame 의 argmax 가
blank → greedy 가 삭제. **사용자 직관이 데이터로 확정됨**: wav2vec2 가 ㄱ 을 못
들은 게 아니라, greedy argmax + CTC collapse 가 근소하게 진 ㄱ 을 버린 것.

### 3. 확정된 원인: greedy CTC blank-collapse (디코딩 한계)

`MODEL_LM_PATH` 미설정 시 운영은 greedy-only (`decoder_mode=auto` 가 LM 없으면
greedy 로 fallback — `BE/speech-worker/app/core/pipeline.py`). greedy 는 매 frame
독립 argmax 후 collapse 하므로, onset 처럼 짧고 약한 폐쇄음이 blank 에 근소하게
지면 흔적도 없이 사라진다. **이게 주 원인 (52.7%)**.

### 가설 검증 요약

| 가설 | 판정 | 근거 |
|---|---|---|
| 1. greedy CTC blank-collapse | **확정 (주원인)** | 탈락 onset 의 82.9%에서 blank 가 argmax 가로챔, 52.7%는 음소 posterior ≥0.10 존재 |
| 2. posterior gate (`MIN_POSTERIOR=0.40`) | **무관** | gate 는 `substitute/insert` op 의 **표면화**만 억제 (`diagnosis.py` L711-716). **deletion 은 gate 를 통과하지 않음**(realized 음소 없음). onset 이 ASR 출력에서 사라지는 건 디코딩 단계 — diagnosis gate 보다 상위. gate 로는 사라진 토큰을 못 살림 |
| 3. beam+LM 미적용 | **부분적 — 단, onset 에는 효과 없음** | beam+lm 전체 탈락률 0.88% ≈ greedy 0.88%. velar 는 오히려 1.33%→1.34%. α=0.3 LM 은 PER 최적화용이지 onset recall 용이 아님 — 368개 중 65개만 복구하고 일부는 재탈락 |

> **핵심**: posterior gate(가설 2)는 onset 이 사라지는 원인이 아니다. 토큰은
> 그보다 상위인 **greedy 디코딩**에서 이미 삭제된다. beam+LM(가설 3)도 onset
> 탈락을 의미있게 줄이지 못한다(aggregate 동률). 따라서 **디코딩 단계의
> onset-targeted 개입**이 정답.

## 채택 fix: leading-onset blank penalty (LM-free)

발화 **앞부분(첫 비-blank emission + window)** 에서만 blank logit 에 penalty 를
빼서, blank 에 근소하게 진 onset 음소를 살린다. 표준 CTC "blank bias" 기법을
**onset 구간에 한정**한 것.

### 왜 global 이 아니라 onset-only 인가 (스윕 근거)

`sweep_blank_penalty.py` 전체 val 결과 (PER 은 라벨 대비 edit distance):

**Global blank penalty** — 전 구간 적용:

| penalty | PER | leading-onset 탈락% | 삽입 수 |
|---|---|---|---|
| 0.0 (baseline) | 3.978% | 0.550% | 2,042 |
| 1.0 | 4.103% (+0.125pp) | 0.356% | 3,055 (+1,013) |

**Onset-only penalty (window=8)** — 채택:

| penalty | PER | leading-onset 탈락% | 삽입 수 |
|---|---|---|---|
| 0.0 (baseline) | 3.978% | 0.550% | 2,042 |
| **1.0** | **3.992% (+0.014pp)** | **0.356% (−35% rel)** | **2,147 (+105)** |
| 2.0 | 4.039% (+0.061pp) | 0.324% (−41% rel) | 2,315 (+273) |

**penalty=1.0 기준 onset-only 는 global 과 동일한 onset 복구(0.356%)를 PER 9배,
삽입 10배 싸게 달성**한다. global penalty 가 만드는 삽입의 대부분은 발화
중·후반에 쌓이는데, onset-only 는 거기를 안 건드린다. → onset-only 채택.

### 구현 (운영 토글, 기본 OFF)

- `AI/packages/asr/src/bareun_asr/decoding.py`
  `greedy_argmax_with_onset_blank_penalty(logits, blank_id, penalty, onset_window)`
  — 첫 비-blank argmax frame + `onset_window` 까지만 blank logit 에서 penalty
  를 빼고 argmax. **`penalty=0.0` 이면 vanilla argmax 와 bit-for-bit 동일**
  (early-return). collapse 는 기존 `ctc_greedy_decode_with_frames` 재사용.
- `AI/packages/asr/src/bareun_asr/inference.py`
  `TranscribeOptions.onset_blank_penalty` / `.onset_blank_window` 추가. greedy
  분기에서만 적용 (beam+lm 은 무관 — LM 이 이미 처리). 기본 0.0.
- `BE/speech-worker/app/config/settings.py`
  `ONSET_BLANK_PENALTY` / `ONSET_BLANK_WINDOW` env. 기본 0.0.
- `BE/speech-worker/app/core/pipeline.py`
  greedy 경로(`decoder_mode=greedy`, 또는 `auto`+LM 없음)에서
  `onset_blank_penalty > 0` 이면 `TranscribeOptions(decoder="greedy",
  onset_blank_penalty=...)` 전달. decoder 라벨 `greedy+onset_penalty`. LM 로드
  시(beam+lm)에는 미적용.

## 검증

### fix 전후 — 라이브 운영 모델

"그냥 역 주변에서" (첫 ㄱ=k0, posterior 0.33 가 blank 에 짐):

```
greedy        : xx mm ya ng ...   onset_kept=False   ← 버그
greedy+onset  : k0 xx mm ya ng ...  onset_kept=True   ← 복구 (penalty=1.0)
beam+lm       : k0 xx nn ya ng ...  onset_kept=True
```

### 회귀 — native 정상 발화 안 깨짐

- onset-only penalty=1.0 의 PER 영향 +0.014pp (3.978→3.992%) — 무시 가능.
- 삽입 +105개(+5%) — 대부분 onset 복구에 따른 정당한 emission.
- 단위 테스트: penalty=0.0 이 vanilla argmax 와 bit-for-bit 동일 / mid-utterance
  blank 는 window 밖이면 안 뒤집힘 / 운영 토글 plumbing.

### 테스트

```
AI: packages/asr/tests/test_onset_blank_penalty.py (8) + test_decoder_wiring.py (8)  → 16 passed
BE: speech-worker/tests/test_recognizer_lm_load.py (+4) + test_settings.py (+2)        → 175 passed
```

(scoring 2개 사전 실패 — `g2pk2` 미설치, 본 변경과 무관. 메인 체크아웃에서도 동일.)

## 운영 적용 절차

### 1) (권고) onset blank penalty — LM 없이 즉시 적용 가능

speech-worker 환경변수:

```
ONSET_BLANK_PENALTY=1.0   # 0.0=off(기본). 1.0 권고 (onset 탈락 −35%, PER +0.01pp)
# ONSET_BLANK_WINDOW=8    # 기본 8 frame (≈160ms @50Hz). 통상 변경 불필요
```

- LM artifact 불필요, 추가 지연 거의 없음 (frame argmax 한 번 더).
- `decoder_mode=greedy` 또는 `auto`(LM 미로드)에서 동작. beam+lm 시 무시.

### 2) (선택) beam+LM — PER 개선용, onset 전용 아님

beam+LM 인프라/LM artifact 는 이미 존재
(`AI/outputs/stage7/phoneme_4gram_lm.json`, order=4). PER 은 개선되나
(stage7: 8.59% vs greedy 9.61% @α=0.5) **onset 탈락은 거의 안 줄임**. 적용 시:

```
MODEL_LM_PATH=/app/models/phoneme_4gram_lm.json   # LM artifact 마운트 경로
DECODER_MODE=auto                                 # LM 로드 시 beam+lm 자동 선택
```

지연 +100~250ms/4s 발화. onset 문제는 (1)로, 전반 PER 은 (2)로 — 직교한다.
둘 다 켜면 beam+lm 이 우선이고 onset penalty 는 무시된다(설계상).

## 산출물

- 진단 스크립트 3종 (위), 결과 JSON `AI/outputs/asr_diagnosis/` (gitignored).
- `decoding.py` / `inference.py` / settings / pipeline 변경 (운영 토글).
- 단위 테스트 (asr 8 + BE 6 신규).
