# Feedback Zero Surface — 진단 및 hotfix (2026-05-19)

`BE/Hotfix/feedback-zero-surface` (base `develop@4851075`, 트랙 1+2 머지 후).

## 배경

QA 보고: production 발음 평가에서 "**피드백 결과가 제대로 나오는 경우가 현재 전혀 없음**".
이는 트랙 C (`79d8aad` — surface_policy default `l1_only` → `all` 복원) 머지 이후에도
실재한 문제. 즉 default `all` 인데도 wordResults `feedback[]` 가 비어서 FE 가
"피드백 0건" 으로 인식.

## 가능 원인 매트릭스

| 후보 | 검증 | 결과 |
|---|---|---|
| Track 1+2 머지로 builder 호출 깨짐 | git diff + 단위 테스트 | 깨끗 (Track 1·2 모두 backward-compat) |
| surface_policy default 회귀 | settings.py 확인 | default `"all"` 유지 |
| build_feedback / _should_surface 회귀 | 코드 + 실 데이터 replay | 정상; `all`에서 모든 errors surface |
| GOP / posterior gate 과엄격 | 캐시된 ZH/JA/VI 500 utt 데이터 통계 | low-posterior 0건; production posterior 평균 0.8+ |
| **utterance_guard 과엄격** | 동일 데이터 통계 | **ZH 19%, JA 14%, VI 13% 가 high_error_rate 로 wholesale-drop** |
| **attach_l1_signatures 필드 누락** | DiagnosedError 라운드트립 | **forced_align_score 가 L1 attach 후 누락** |
| **to_word_results recognized_text 미전달** | pipeline.py 호출부 확인 | **인자 빠져 있어 userPronunciation="" UX 저하** |

### Replay 통계 (mystifying-kirch-1a408e/AI/outputs)

`surface_policy="all"` 로 build_feedback + to_word_results 실행 시 wordResults 안에
1개 이상의 feedback 메시지가 들어가는 비율:

| L1 | total | skipped_reason 있음 | wordResults 0 feedback | 평균 msgs/utt |
|---|---|---|---|---|
| ZH | 500 | 96 (19%) | 15 (3%)  | 4.97 |
| JA | 500 | 70 (14%) | 12 (2%) | 5.84 |
| VI | 500 | 67 (13%) | 11 (2%)  | 6.15 |

즉 코드 자체는 정상이지만 **15-22% utt 가 통째로 skip** 되어 그 발화의 FE 응답이
`feedback=[]` 로 비어진다. 학습자가 한 번이라도 strong-accent 발화를 하면 그
세션 내 데이터가 "전혀 안 나옴" 으로 보이는 부분이 충분히 발생.

### 회귀 의심점 정리

1. **utterance_guard `MAX_ERROR_RATE=0.70` 의 wholesale-drop**
   `bareun_scoring.diagnosis.diagnose_utterance` 끝부분에서 `errors >= 3` 이고
   `errors / canonical > 0.70` 이면 `errors=[]` + `skipped_reason="high_error_rate"`
   를 반환. 학습자 강세가 강하거나 발화 길이가 짧으면 빈번하게 트리거. 결과적으로
   해당 발화는 wordResults 의 모든 단어가 `feedback=[]` 가 됨.

2. **`attach_l1_signatures` 의 `forced_align_score` 누락**
   L1 매처가 `DiagnosedError` 를 재구성할 때 `forced_align_score` 를 빠뜨림 →
   트랙 1 의 DISTORTION 경로 (forced span score < `DEFAULT_DISTORTION_SCORE`)
   가 L1 매치된 모든 오류에서 silently disabled. 별개 회귀.

3. **`to_word_results` 호출 시 `recognized_text` 인자 누락**
   `BE/speech-worker/app/core/pipeline.py:595` 가 `recognized_text` 를 안 넘김.
   `asr_out.result.recognized_text` 는 line 500 에서 정상 채워졌지만 adapter 가
   받지 못해 `userPronunciation = ""` (UX 손실).

## 채택한 fix

### 1. utterance_guard 의 **wholesale-drop → top-N truncation**

`AI/packages/scoring/src/bareun_scoring/diagnosis.py`:

- 새 상수 `HIGH_ERROR_RATE_TOP_N = int(_env_float("BAREUN_HIGH_ERROR_RATE_TOP_N", 5))`.
- `high_error_rate` 분기에서 top-N (default 5) 최우선 errors 만 유지하고 나머지
  drop. 유지 기준: `asr_posterior` 내림차순 → `canonical_posterior` 오름차순
  (GOP gap 큰 substitution 을 우선).
- `skipped_reason = None` 으로 정상 결과 반환. log 에는 `skipped_reason=
  "high_error_rate_truncated"` 와 `raw_error_count` / `kept_top_n` 을 기록.
- `BAREUN_HIGH_ERROR_RATE_TOP_N=0` 으로 set 시 legacy wholesale-drop 복원
  (rollback 경로).

### 2. `attach_l1_signatures` 의 `forced_align_score` 전파

`AI/packages/feedback/src/bareun_feedback/l1_signatures.py`:

L1 매치된 `DiagnosedError` 재생성 시 `forced_align_score=err.forced_align_score`
명시. 트랙 1 의 DISTORTION 경로가 L1-attached 오류에서도 정상 작동.

### 3. `to_word_results` 의 `recognized_text` 전파 + skipped 시 fallback 메시지

`BE/speech-worker/app/core/pipeline.py`:

```python
word_results = to_word_results(
    ...,
    recognized_text=asr_out.result.recognized_text or "",
)
```

`BE/speech-worker/app/adapters/feedback_adapter.py`:

`skipped_reason` 이 있을 때 첫 단어에 `WordFeedback(type="발음 재시도",
content=notice.message)` 를 추가. FE 가 notice 필드와 무관하게 feedback 컬럼을
표시할 때도 "empty" 대신 안내 메시지가 나타나도록.

## 회귀 검증

```bash
cd AI && uv run pytest packages/feedback packages/scoring -q
# 375 passed, 2 environmental fail (g2pk2 not installed — base에서도 동일, hotfix 무관)

cd BE/speech-worker && uv run pytest -q
# 159 passed
```

신규 e2e 테스트 (이 hotfix 가 가드하는 regression case 5건):

- `AI/packages/scoring/tests/test_feedback_zero_surface.py`
  - `test_high_error_rate_keeps_top_n_messages` — heavy-accent 8/10 미스매치
    utt 에서 surface 1+ 강제
  - `test_high_error_rate_truncation_picks_highest_posterior` — truncation 이
    가장 confident 한 오류를 선택하는지
  - `test_short_canonical_still_short_circuits` — 다른 guard 회귀 방지
  - `test_attach_l1_signatures_preserves_forced_align_score` — 트랙 1
    DISTORTION 경로 보호
  - `test_high_error_rate_top_n_zero_restores_legacy_behaviour` — rollback path

- `BE/speech-worker/tests/test_feedback_adapter.py`
  - `test_h2_heavy_accent_l2_still_surfaces_feedback` — end-to-end:
    diagnose → build_feedback → to_word_results 까지 통과 시 feedback ≥ 1
  - `test_h2_skipped_reason_surfaces_guard_message` — skipped 시 첫 word 에
    안내 메시지 surface
  - `test_h2_recognized_text_propagation_does_not_break_skipped_path` —
    recognized_text 전파 회귀 가드

## 영향 요약

- **production 이 default 그대로 deploy 되어 있다면**: 위 fix 적용 후
  feedback 0건이 발생할 확률은 다음 두 경우로 제한:
  1. canonical phoneme 수 < 3 (`MIN_CANONICAL_LEN` guard) — 정상 동작
  2. realized 가 비어있음 (audio decode 실패) — 정상 동작
- **production env 가 `SURFACE_POLICY=l1_only` 로 set 되어 있을 경우**:
  본 hotfix 와 별개로 env 를 default 또는 `all` 로 명시적 설정 필요. infra
  side 작업.

## Rollback

새 동작에 false-positive 가 확인되면:
- `BAREUN_HIGH_ERROR_RATE_TOP_N=0` env 로 wholesale-drop 복원.
- `attach_l1_signatures` 의 `forced_align_score=` 줄을 제거하면 트랙 1
  DISTORTION 의 L1 attached 경로만 다시 silently 비활성화 (다른 부작용 없음).
- `to_word_results` recognized_text 인자는 default `""` 이므로 추가 인자를
  제거하면 hotfix 이전 동작과 동일.
