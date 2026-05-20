# 단어 정렬 robust + isCorrect 음소 비교 fix (2026-05-20)

`BE/Fix/word-align-robust` (base: 트랙 AA `1136570` — recognized_text 음소 정렬 투영 포함).

트랙 AA 가 `recognized_text` 를 음소 정렬 투영으로 단어별 분배하도록 바꾼 뒤,
사용자 QA 에서 발견된 두 후속 버그를 수정한다.

- **이슈 1** — 첫 단어를 통째로 빼고 발음하면 정렬이 밀려 단어 표시가 어긋남.
- **이슈 2** — 정확히 발음했는데 "틀렸다"고 표시됨.

수정 범위는 **단어별 표시 투영 + isCorrect 판정**에 한정한다. 음소 진단
(GOP/substitution) 로직, posterior gate 는 건드리지 않는다.

핵심 파일: `BE/speech-worker/app/adapters/feedback_adapter.py`,
`BE/speech-worker/app/adapters/labels.py`.

---

## 이슈 1 — 첫 단어 누락 시 정렬 밀림

### 증상

표준 "휴가 때 어디에 여행 가고 싶어요" 에서 학습자가 **"휴가"를 빼고** "때 어디에
여행 가고 싶어요" 를 발음하면, 정렬 투영이 단어 경계를 잘못 매핑해 뒤 단어가 밀리고
(예: "여행" 이 "휴가" 자리로) 여행 피드백이 사라지는 경우가 보고됐다.

### 원인 분석

AA 의 투영(`_recognized_per_word_from_alignment`)은 jiwer Levenshtein 정렬의 각
realized 음소를, 정렬된 canonical 음소의 단어에 귀속시키고, canonical 앵커가 없는
음소(insert)는 직전 단어로 carry-forward 한다. 두 가지 취약점이 있었다.

1. **leading carry-forward 가 word 0 으로 기본값.** `last_word` 가 `0` 으로
   초기화돼, 첫 canonical 앵커가 나타나기 *전*의 realized 음소(선행 insert, 또는
   필러/노이즈 음소)가 무조건 word 0(첫 단어)에 쌓였다. 첫 단어가 누락된 발화에서
   이는 곧 "비어 있어야 할 첫 단어에 군더더기가 붙는" 결과다.

2. **앵커가 뒤로 갔다가 앞으로 되돌아올 수 있었다.** jiwer 정렬은 `canon_idx` 기준
   단조(monotonic)지만, 코드는 매 op 의 `canon_idx` 단어를 그대로 `last_word` 로
   덮어썼다. 누락된 단어의 canonical 음소가 *뒤* 단어의 realized 음소와 우연히
   equal/substitute-정렬되면, 그 realized 음소가 앞(누락) 단어로 새는 경로가
   열렸다.

실측: "휴가" 를 빼고 "때 어디에 여행 …" 을 또박또박 발음한 **현실적인** 재구성에서는
AA 코드도 이미 첫 단어를 정확히 비웠다(jiwer 가 선행 4음소를 깨끗이 delete). 정렬
밀림은 (a) 첫 단어 앞 군더더기 음소가 word 0 에 붙거나, (b) 누락 단어의 음소가 뒤
단어 음소와 **분절적으로 겹칠 때**(예: 누락된 첫 단어와 후속 단어가 초성 `hh` 를
공유) 발생했다.

### 수정

`_recognized_per_word_from_alignment` 의 carry-forward 를 다음과 같이 바꿨다.

- **선행 음소 look-ahead.** 첫 앵커 이전의 realized 음소는 word 0 기본값 대신
  *다음* canonical 앵커의 단어에 귀속시킨다. (각 op 에 대해 "이후 가장 가까운 앵커의
  단어"를 역방향 1패스로 미리 계산.)
- **앵커 단조 클램프.** `last_word = max(last_word, canon_word)` — 앵커를 절대 뒤로
  되돌리지 않는다. 뒤 단어의 음소가 앞(이미 지난·누락된) 단어로 새는 것을 막는다.
- insert 는 종전대로 직전 앵커 단어로 carry-forward.

이로써 누락된 첫 단어는 빈 문자열로 남고, 뒤 단어는 자기 음소 구간만 받으며, 첫 단어
앞 군더더기가 뒤 단어를 밀어내지 않는다. AA 가 추가한 기존 단어 분리 동작(휴가 정상
케이스, 가운데 단어 탈락, 삽입 음소 등)은 그대로 유지된다.

---

## 이슈 2 — 정확히 발음해도 "틀렸다"

### 증상

학습자가 "노타" 를 "노타" 로 정확히 발음하고 ASR 도 음소를 정확히 인식했는데도
isCorrect=False 로 표시되는 케이스. "노타" 단독은 round-trip 이 깨끗하지만, ee/ye/we
계열 모음이 섞인 흔한 어구에서 광범위하게 재현된다.

### 원인 분석

근본 원인은 **`ksampa_to_hangul` 역변환의 모호성**이다. K-SAMPA → 한글 역변환은
단일 "preferred" 음절을 고르는데, NUCLEUS `ee`/`ye`/`we` 등은 표준과 다른(그러나
타당한) 음절로 복원된다.

| 입력 | 표준 발음형 | K-SAMPA | 역변환(recognized_text) |
|---|---|---|---|
| 계세요 | 계세요 | k0 ye s0 ee yo | **걔새요** |
| 세계 | 세계 | s0 ee k0 ye | **새걔** |
| 뭐예요 | 뭐예요 | mm wv ye yo | **뭐얘요** |
| 어디에 | 어디에 | vv t0 ii ee | **어디애** |
| 할게요 | 할게요 | hh aa ll k0 ee yo | **할개요** |

AA 머지 다음 날 들어온 `2b67c28`(isCorrect false-positive floor)은 ASR+LM 이 큰
mismatch 를 canonical 로 흡수해 `errors=[]` 가 되는 회귀를 막으려고
`recognized_text`(한글) 과 `input_text`(한글)의 **char-level edit rate**를 비교했다.
그런데 `recognized_text` 는 위 역변환으로 만들어지므로, 음소가 완벽해도 한글이
달라져(걔새요 ≠ 계세요) char-edit-rate 가 floor(0.40)를 넘어 floor 가 오발동 →
정확한 발음을 "틀렸다"고 뒤집었다.

즉 **한글 비교는 역변환 모호성에 취약**하다. 음소가 진단이 실제로 정렬한 단위이므로,
정답/오답 판정도 음소에서 해야 한다.

### 수정

isCorrect 판정과 safety floor 를 모두 **음소 레벨**로 전환했다.

1. **per-word isCorrect (음소 정렬 기반).** 새 헬퍼 `_word_phoneme_mismatch` 가 raw
   canonical↔realized 음소 정렬을 보고, 각 단어의 canonical 음소에 `substitute`/
   `delete` op 가 걸리거나 `insert` op 가 그 단어로 carry-forward 되면 그 단어를
   mismatch 로 표시한다. 판정:

   ```
   isCorrect = (feedback_items 비어 있음) AND (그 단어 음소 정렬에 mismatch op 없음)
   ```

   `ksampa_to_hangul` 재구성은 전혀 보지 않는다 → 역변환 모호성과 무관.

2. **safety floor (음소 비율 기반).** `_detect_false_positive_mismatch` 가 한글
   char-edit-rate 대신 음소 정렬의 mismatch 비율
   (`substitute+delete+insert` / 정렬된 canonical 위치)을 본다. 진단 메시지가 하나도
   surface 되지 않았는데(게이트 억제 등) 발화 전체 음소 mismatch 비율이 floor 를
   넘으면 첫 단어에 `audio_off_script`/`reading_performance` notice + "발음 재시도"
   메시지를 부착한다.

   - 임계: `FALSE_POSITIVE_PHONEME_MISMATCH_FLOOR=0.50`(reading_performance),
     `OFF_SCRIPT_PHONEME_MISMATCH_THRESHOLD=0.70`(audio_off_script).
   - env 토글: `BAREUN_FP_FLOOR_ENABLED=0`(floor 비활성),
     `BAREUN_FP_PHONEME_MISMATCH_FLOOR=<float>`.
   - 기존 한글 기반 상수(`FALSE_POSITIVE_EDIT_RATE_FLOOR`,
     `FALSE_POSITIVE_LENGTH_RATIO_FLOOR`)와 env(`BAREUN_FP_EDIT_RATE_FLOOR`,
     `BAREUN_FP_LENGTH_RATIO_FLOOR`)는 제거.

   floor 의 트리거 조건은 "모든 word isCorrect" → "surface 된 feedback 메시지 없음"
   으로 바뀌었다. per-word 음소 mismatch 가 이미 isCorrect 를 뒤집으므로, floor 는
   *왜 틀렸는지* 설명할 notice/메시지가 비는 것을 막는 역할만 남는다.

> ⚠️ 동작 변화: `BAREUN_FP_FLOOR_ENABLED=0` 은 이제 **utterance-level floor(notice
> 부착)만** 끈다. per-word 음소 mismatch 에 의한 isCorrect 판정은 항상 적용되므로,
> 음소가 실제로 다르면 word 는 floor 와 무관하게 isCorrect=False 가 될 수 있다.

`_classify_skipped_notice`(스킵 발화 off-script 분류)는 한글 char-level 비교를 그대로
둔다 — 그건 발음 정오답이 아니라 "원문과 다른 내용을 읽었는지"를 보는 별개 신호이고,
스킵 경로는 애초에 음소 진단이 없다.

---

## 검증

### 이슈별 케이스

`BE/speech-worker/tests/test_feedback_adapter.py`:

- 이슈 1
  - `test_word_split_first_word_dropped_keeps_alignment` (parametrize:
    spaced/no_space) — "휴가" 누락 → word0 빈 문자열, "여행"은 word3 유지, 뒤 단어
    제자리, 음절 손실/발명 없음.
  - `test_word_split_leading_fragment_does_not_shift_words` — 첫 단어 앞 필러(음)
    음소가 붙어도 뒤 단어 안 밀림.
- 이슈 2
  - `test_issue2_perfect_phonemes_correct_despite_recon_ambiguity` (parametrize:
    노타/계세요/세계 여행/뭐예요/어디에 가요/할게요) — 음소 완벽 일치 → 한글 역변환이
    걔새요·새걔 등으로 달라져도 isCorrect=True, notice 없음.
  - `test_issue2_phoneme_mismatch_without_feedback_flips_iscorrect` — feedback
    메시지가 없어도 음소 정렬에 mismatch op 있으면 isCorrect=False.
  - `test_false_positive_floor_fires_on_large_phoneme_mismatch` — diagnosed=[]
    인데 음소 mismatch 비율 높으면 floor 발동(첫 word notice).
  - `test_false_positive_floor_skips_on_perfect_phonemes_despite_ambiguous_recon`
    — 음소 완벽 시 역변환이 달라도 floor 미발동.
  - `test_false_positive_floor_disabled_by_env` — env 토글로 floor(notice) 비활성.

### 회귀

- `BE/speech-worker`: **180 passed**(기존 170 + 이슈별 신규; mock 기반
  `test_recognizer_lm_load.py` 3건은 새 floor 가 mock alignment 를 만나
  ZeroDivisionError 를 내던 것을 `_coerce_alignment` 방어로 함께 정상화).
- `AI packages/scoring · packages/feedback`: 744 passed / 2 skipped.
  (`test_scoring_result.py` 2건은 `g2pk2` 미설치로 인한 **사전 환경 실패** — base
  커밋에서도 동일하게 실패하며 본 변경과 무관.)

음소 진단(GOP·substitution) 코드와 posterior gate 는 미수정.

---

## 한계

1. **단어 경계 음소의 분절 겹침(이슈 1 잔존).** 누락된 단어의 canonical 음소가 *뒤*
   단어의 realized 음소와 우연히 equal/substitute-정렬되면(예: 누락된 첫 단어와
   후속 단어가 초성을 공유), jiwer 가 그 realized 음소를 누락 단어의 canonical 구간에
   귀속시켜 표시 슬라이스가 어긋날 수 있다. 이는 jiwer 전역 정렬의 본질적 모호성으로,
   재정렬 없이는 투영 단계에서 교정 불가하다. 단조 클램프/look-ahead 는 *현실적인*
   누락(학습자가 단어를 빼고 나머지를 정상 발음)을 정확히 처리하며, 본질적 모호 케이스
   (단어 순서를 바꿔 읽는 등)는 트랙 AA 한계 §1 과 동일하게 잔존한다. **음소 진단 결과
   자체는 영향받지 않고 단어 *표시* 슬라이스에만 ±1 음절 차이가 생길 수 있다.**

2. **floor 와 per-word 검사의 중복.** per-word 음소 mismatch 가 isCorrect 를 이미
   정확히 판정하므로, utterance-level floor 는 사실상 "설명 메시지 부착" 역할만
   한다. 두 신호 모두 동일한 음소 정렬을 보므로 모순되지 않는다.

3. **`ksampa_to_hangul` 재구성 자체의 모호성(표시).** isCorrect 는 더 이상 역변환에
   의존하지 않지만, `userPronunciation`(화면에 보이는 학습자 발음)은 여전히
   `ksampa_to_hangul` 결과다. 따라서 정확히 발음해도 표시 한글이 표준과 다르게
   보일 수 있다(계세요 → 걔새요). 정오답 판정은 옳지만 표시 문자열의 모호성은
   별도 후속(역변환 후보·timestamp 활용)으로 남긴다.
