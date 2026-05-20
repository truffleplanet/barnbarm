# Recognized Text 단어별 분배 — 음소 정렬 투영 fix (2026-05-20)

`BE/Fix/recognized-text-word-split` (base `develop@8e9d682`).

## 배경

QA/사용자 보고: 발음 검색에서 ASR 인식 결과가 **단어별로 분리되지 않고 첫 단어에
전부 매칭**됨.

- 표준 발음 가이드: `휴가 때 어디에 여행 가고 싶어요?`
- ASR 인식(재구성): `휴가대거기애여행가고서요` (공백 없는 한 덩어리)
- 증상: 단어별로 짚어줘야 하는데 인식 결과 **전체가 첫 단어 "휴가"** 의
  `userPronunciation` 에 매칭됨. 나머지 단어는 빈 칸.

## 원인

### 1. recognized_text 에 어절 경계가 없다

`recognized_text` 는 `BE/speech-worker/app/core/pipeline.py` 에서
`ksampa_to_hangul(phoneme_tokens, timestamps)` 로 만들어진다. 이 한글 재구성에는
**공백이 한 글자도 없다**. 두 단계에서 어절 경계가 소실되기 때문:

1. **CTC 디코딩이 word delimiter 를 버린다.** wav2vec2 vocab 의 `|` 토큰은
   `bareun_asr.decoding.SPECIAL_TOKENS = {"<pad>", "<unk>", "|"}` 에 포함되어
   `ids_to_phoneme_str` / `phoneme_tokens` 산출 시 필터링된다. 즉 ASR 출력
   `phoneme_tokens` 에는 어절 경계 정보가 살아있지 않다.
2. **g2pk2 → K-SAMPA 변환이 공백을 버린다.** `hangul_to_ksampa` 는
   한글 자모만 음소로 매핑하고 공백/영문/특수기호는 무시한다
   (`# else: 공백/영문/특수기호 — 무시`). 그래서 canonical 음소열에도 어절
   경계가 없다.
3. **`ksampa_to_hangul` 은 음절을 그냥 이어붙인다** (`"".join(out_chars)`).

### 2. fallback 이 "전체를 word 0 에" 였다

`feedback_adapter._recognized_per_word(recognized_text, n_words)` 는
`recognized_text.split()` 의 토큰 수가 `n_words` 와 다르면(= 항상 1 vs N)
구버전에서 다음과 같이 처리했다:

```python
out = [""] * n_words
out[0] = recognized_text.strip()   # ← 전부 첫 단어에
return out
```

→ 매 발화마다 mismatch 가 발생하므로 인식 결과 전체가 첫 단어에 몰린다. 이것이
보고된 버그의 직접 원인.

## 채택 경로: 음소 정렬 투영 (저비용 · 고정확)

세 경로를 비교했다.

| 경로 | 비용 | 정확도 | 결정 |
|---|---|---|---|
| (A) ASR word delimiter `\|` 로 split | 0 (이미 있으면) | — | **불가**: CTC 디코딩이 `\|` 를 이미 버림 |
| (B) **음소 정렬 투영** | **≈0** (정렬 재사용) | 높음 | **채택** |
| (C) forced alignment frame timing | 추가 CTC forced-align inference | 높음 | 불필요 (B 로 충분) |

**(B) 음소 정렬 투영** 을 채택했다. 핵심 근거는 **정렬이 파이프라인에 이미
존재**한다는 것:

- `diagnose_utterance` 가 jiwer Levenshtein 으로 **canonical 음소 ↔ realized 음소
  정렬**을 수행하고 그 결과를 `UtteranceDiagnosis.alignment` (`list[AlignOp]`)
  로 노출한다.
- `AlignOp` 는 각 op 의 `canon_idx`(canonical 음소 인덱스)와 `realized`(실제
  음소)를 담는다.
- canonical 음소 인덱스 → canonical **음절** → **단어** 매핑은 이미 존재하는
  로직(diagnosis 의 `_phoneme_index_to_syllable_index`, adapter 의
  `_build_syllable_to_word`)으로 계산 가능하다.

즉 추가 모델 추론 없이, **각 realized 음소를 자신이 정렬된 canonical 음소의
단어로 귀속**시킨 뒤 단어별 음소 그룹을 `ksampa_to_hangul` 로 다시 한글로
합성하면 recognized_text 를 단어별로 정확히 슬라이스할 수 있다. forced
alignment(경로 C)는 frame timing 까지 동원하지만, 단어 *표시* 정확도 목적에는
정렬 투영으로 충분하고 비용이 거의 0 이다.

## 단어별 분배 알고리즘

`feedback_adapter._recognized_per_word(recognized_text, n_words, *, alignment, pronunciation)`
의 해결 순서:

1. **공백 토큰 수가 `n_words` 와 일치** → `split()` 결과 그대로 반환. (드물게
   경계가 살아있는 경우 + 이미 공백으로 분리된 테스트 픽스처.)
2. **음소 정렬 투영** (`alignment` + `pronunciation` 제공 시) —
   `_recognized_per_word_from_alignment`:
   - `_canonical_phoneme_to_word(pronunciation)`: g2pk2 가 공백을 보존하고 한국어
     음운규칙이 음절 수·단어 경계를 바꾸지 않으므로, canonical **발음형** 의 NFD 를
     걸으며 각 음소(묵음 초성 ㅇ 제외)에 단어 인덱스를 부여한다. 이 단어 축은
     `input_text.split()` 과 1:1 로 대응한다(테스트로 검증).
   - `alignment` 를 순회하며 각 op 의 `canon_idx` 로 단어를 결정하고, 그 단어에
     `op.realized` 음소를 적재한다.
     - `delete` (realized 없음) → 음소 적재 없이 단어 앵커만 갱신.
     - `insert` (`canon_idx` 없음) → 직전 음소의 단어로 **carry-forward**.
   - 단어별 음소 그룹을 `ksampa_to_hangul` 로 재합성 → 단어별 한글 슬라이스.
   - 투영 불가(정렬 없음 / 발음형 빈 문자열 / realized 음소 0) 시 `None` 반환.
3. **음절 비례 분배** (`_recognized_per_word_proportional`) — 최후 fallback. 정렬이
   없는 경우(예: 초기 길이 가드로 진단 자체가 스킵된 발화)에도 "전체 word 0" 대신
   recognized_text 의 음절을 단어별 음절 점유 비율로 연속 슬라이스한다.

세 경로 모두 **WS1 보장**을 지킨다: recognizer 가 내지 않은 텍스트를 발명하지
않으며, `recognized_text` 가 비면 모든 단어가 빈 문자열(`(불명확)` 절대 미출현).

### 배선

`pipeline.process_speech_request` 가 `diag.alignment` 를
`to_word_results(..., alignment=diag.alignment)` 로 전달한다. `high_error_rate`
스킵 경로도 `alignment=ops` 를 채워 반환하므로 그 경우에도 투영이 동작한다. 초기
가드 스킵(`length_deviation` 등)은 `alignment=[]` 이라 음절 비례 분배로 떨어진다.

## 검증

보고된 케이스 `휴가 때 어디에 여행 가고 싶어요` / `휴가대거기애여행가고서요`:

| word | 표준 | 정렬 투영 결과 |
|---|---|---|
| 0 | 휴가 | 휴가 |
| 1 | 때 | 댁 |
| 2 | 어디에 | 어기애 |
| 3 | 여행 | 여행 |
| 4 | 가고 | 가고 |
| 5 | 싶어요 | 서요 |

구버그(전체가 word 0 "휴가" 에 몰림)가 해소되고 각 단어가 자기 음소 구간만
표시한다.

## 단위 테스트

`BE/speech-worker/tests/test_feedback_adapter.py`:

- `test_recognized_text_word_split_via_phoneme_alignment` — 보고된
  "휴가…" 케이스. 전부 첫 단어 미집중, 정렬된 단어 정확 복원, 음절 손실/발명 없음.
- `test_recognized_text_mismatch_no_alignment_distributes_proportionally` —
  정렬 미제공 시 음절 비례 분배(구버그 회귀 가드). 구
  `test_recognized_text_token_mismatch_attaches_to_first_word` 를 대체.
- `test_word_split_alignment_with_dropped_syllable` — 가운데 단어 통째 탈락 →
  해당 단어 빈 문자열, 나머지 정확.
- `test_word_split_alignment_with_inserted_phoneme` — 삽입 음소 carry-forward.
- `test_word_split_empty_recognized_with_alignment_stays_empty` — 빈
  recognized_text 는 정렬이 있어도 전부 빈 문자열(WS1).
- `test_word_split_whitespace_preserved_takes_precedence` — 공백이 살아 토큰 수가
  맞으면 정렬 투영보다 우선.

회귀: `BE/speech-worker` 170 passed; `AI packages/scoring · packages/feedback`
746 passed / 2 skipped (음소 진단 GOP·substitution 코드는 미수정).

## 한계

1. **단어 경계 음소의 귀속 모호성.** 정렬상 단어 경계에 걸치거나 삽입된 음소는
   직전 단어로 흡수된다(예: 보고 케이스의 "때"→"댁"). 음소 진단(GOP/substitution)
   결과 자체는 영향받지 않고, 단어 *표시* 슬라이스에서만 인접 단어로 ±1 음절
   차이가 생길 수 있다.
2. **정렬 품질 의존.** jiwer Levenshtein 정렬이 어긋나면 투영도 어긋난다. 다만
   동일 정렬을 음소 진단이 이미 사용하므로 진단과 표시의 정합은 유지된다.
3. **`ksampa_to_hangul` 재합성의 모호성.** K-SAMPA → 한글 역변환은
   onset/coda 경계 추정을 포함하므로(특히 자음 클러스터) 단어 단위로 재합성할 때
   전역 합성과 음절 분해가 미세하게 달라질 수 있다. 단어 경계는 항상 음절
   경계이므로 실제 영향은 작다.
4. **음절 비례 fallback 의 근사성.** 정렬이 전혀 없는 스킵 발화에서는 음절을
   기계적으로 비례 분배하므로 단어와 음절의 대응이 정확하지 않을 수 있다. 그래도
   "전체 word 0" 보다는 항상 낫고, 음절을 버리거나 발명하지 않는다.
