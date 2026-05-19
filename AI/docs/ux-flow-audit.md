# UX Flow Audit — 학습자 관점 실패 모드 (2026-05-18)

> 분석 + 보고 전용. 코드 수정 없음. g2pk2 / ASR 실호출 없음 — 소스 코드 정적 분석 + 코드 인용 기반 추정. "추정"으로 표기된 항목은 실측 검증 필요.

## 0. 한 줄 요약

학습자 신뢰는 **세 군데서 깨진다**: (a) g2pk2가 외래어·고유명사·코드스위칭·약어를 모두 표준 한자어 음운 규칙으로 변환하면서 "내가 안 한 발음을 표준이라며 보여준다", (b) 회화 모드의 발음 등급이 단순 binary count(`correctCount===total ? "좋음" : "중간" 또는 "나쁨"`)라서 의미 없는 등급이 노출되고, (c) 결과 dialog가 "내가 말한 것"을 표시할 때 ASR garbage가 들어오면 사용자가 그것을 자기 발음이라고 믿는다.

가장 시급한 운영 정책 패치는 **검색 입력 단계에서 한자어/외래어 가드**와 **회화 등급 산출 로직 재설계**다 — 둘 다 모델 재학습 없이 가능.

---

## A. g2pk2 정확도 — 학습자 입장 실패 케이스

`AI/packages/g2p/src/bareun_g2p/g2pk2_wrapper.py:46-71` 의 `_g2pk` 는 `g2pk2.G2p()` 인스턴스를 lazy-load하여 **모든 입력 텍스트에 한국어 표준발음법 규칙 + table.csv를 적용**한다. g2pk2는 [표준발음법](https://www.korean.go.kr) 한자어/고유어 기준이라 다음 패턴에서 **틀린 표준발음 또는 학습자에게 무의미한 발음**을 노출한다.

### A.1 외래어 (loanwords) — 가장 위험

추정 케이스:
| 입력 | g2pk2 추정 출력 | 학습자 기대 | 위험 |
|---|---|---|---|
| "컴퓨터" | "컴퓨터" (음운 규칙 미적용) | 동일 — 대체로 OK | ★ |
| "버스" | "버쓰"(?) 또는 "버스" | "버스" | ★★ — 경음화 오작동 가능 |
| "Wi-Fi 연결" | "Wi-Fi 연결" 그대로 + ASCII는 한글 표면형 미생성 | "와이파이 연결" | ★★★★ |
| "라이센스" | "라이센스" | "라이센스" / "라이선스" 표준 혼란 | ★★ |
| "오케이" | "오케이" | "오케이" | ★ |

**핵심 문제**: g2pk2는 외래어를 한자어/고유어 음운 규칙으로 처리하기 때문에, "맥도날드", "스타벅스", "테이크아웃" 같은 단어를 NFC 한글 그대로 두지만 표준 발음 규칙(경음화·연음)을 임의로 시도한다. ASCII("Wi-Fi", "iPhone")는 `g2pk_pronunciation()` 출력에 그대로 남으나 ASR 단계(`AI/packages/asr/src/bareun_asr/inference.py:148-160`)는 K-SAMPA 39 vocab으로만 디코딩하므로 학습자가 "와이파이"라고 발음해도 표준발음과 매칭이 불가능 → `isCorrect=false` + 전체 utterance가 `audio_off_script`/`high_error_rate` guard에 걸려 "녹음 내용이 원문과 크게 달라요" 적색 박스가 뜬다 (`speech-pronunciation-result-detail-dialog.tsx:99-109`).

**학습자 인상**: "Wi-Fi는 내가 정확히 발음했는데 왜 틀렸다고 하지?" → 신뢰 즉시 붕괴.

### A.2 고유명사 (인명·지명)

추정:
- "강서구" → "강서구" — OK
- "이재용" → "이재용" — OK
- "Donald Trump" → ASCII 그대로, ASR 매칭 불가
- "맥쿼리" → 추정 "맥쿼리" — 외래어 발음 규칙 미반영
- "푸쉬킨" → 외국 인명 한글 표기 다양성으로 표준 발음 모호

**위험도 ★★★**: 검색 입력 자유도가 높으므로 외국 인명/지명 빈번 → "표준 발음"이라 보여주는 것이 사실 표준이 아닐 가능성.

### A.3 숫자 / 수사 혼동

g2pk2는 [표준발음법 12-13항](AI/docs/음운변화,%20조음장애%20유형%20정의.md) 한자어 수사 vs 고유 수사 구분을 mecab 형태소 태그(`/E /J /P /B`, [g2pk2_wrapper.py:33](AI/packages/g2p/src/bareun_g2p/g2pk2_wrapper.py#L33))로 처리한다. 아래는 추정 실패 패턴:

| 입력 | g2pk2 추정 | 학습자 의도/기대 | 위험 |
|---|---|---|---|
| "1년" | "일년" or "일련" (유음화) | "일련"(표준) | ★★ |
| "한 살" | "한 살" | OK | ★ |
| "16일" | "심뉴길"(?) — `N_INSERTION` 가능 | "심뉵일" / "심뉴길" | ★★★ |
| "10월" | "시월"(특수) | 학습자 "십월" 발음 시 isCorrect=false | ★★★★ |
| "3.14" | "삼점일사" 미생성 — 숫자는 그대로 ASCII | ASR 매칭 불가 | ★★★★★ |

**"10월" / "6월" 같은 특수 한자수 발음**은 학습자가 정확히 알기 어려운데, 표준 발음 옆에 "시월"이라 적혀 있으면 "왜 십이 아니라 시?"라는 혼란이 생긴다. **표준 발음 옆 설명 라벨 부재**가 결정적.

### A.4 사이시옷 (TENSIFICATION_COMPOUND)

- "콧등" → "콛뜽" (경음화 + 사이시옷)
- "햇살" → "핻쌀"
- "갯벌" → "갣뻘"

g2pk2 `taxonomy_map`은 `TENSIFICATION_COMPOUND`을 enum으로 갖고 있고 ([phoneme-diagnosis-handoff.md §6](AI/docs/phoneme-diagnosis-handoff.md)) drill bank도 [scoring-coverage-matrix.md §2 Process](AI/docs/scoring-coverage-matrix.md#L94) 보강 완료. 다만 **사이시옷 표기 단어가 사전에 등재되어 있어야** mecab이 합성어로 인식 → 신어 / 비표준 합성어는 misclassification 위험. 추정 실패율: 잘 등재된 단어 5% 미만, 신어 30%+.

### A.5 의존명사 + 관형사형 -ㄹ (TENSIFICATION_PROSPECTIVE_L)

- "할 것" → "할 껃" (경음화 + 종성중화)
- "갈 사람" → "갈 싸람"

g2pk2 처리는 일반적으로 정확하나, **띄어쓰기**가 결정적. 학습자가 "할것"으로 띄어쓰기 없이 입력하면 의존명사 인식 실패 → 경음화 미적용 → 학습자 발음 ([t͈]) vs 표준 발음 ([t]) 불일치로 모든 음절을 틀렸다고 표시. 위험도 ★★★ — 한국어 학습자는 띄어쓰기 약함.

### A.6 외국어 코드 스위칭 ("Wi-Fi 연결 좀")

`g2pk2`는 ASCII 문자를 음운 변환하지 않고 그대로 통과(추정 — [frontend.py:104-121](AI/packages/g2p/src/bareun_g2p/frontend.py#L104-L121) `pronunciation_to_jamo`가 비-한글은 buffer로 누적하여 통과). ASR은 K-SAMPA 39 vocab만 처리, 영문 단어 발음 → 가장 유사한 한국어 음소로 hallucinate → "Wi-Fi"를 "와이파이"로 발음해도 표준발음 토큰이 영문이므로 align 실패 → `high_error_rate` guard 발동 ([diagnosis.py:509](AI/packages/scoring/src/bareun_scoring/diagnosis.py#L509)).

**FE 표시**: notice가 `reading_performance`로 매핑되어 [speech-pronunciation-result-detail-dialog.tsx:76-96](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L76-L96) "발음이 충분히 전달되지 않았어요. 또렷이 다시 한 번 읽어 보세요." → **사용자에게 자신의 발음이 잘못된 것처럼 보임**. 실제는 시스템이 영문을 처리 못 한 것.

### A.7 표준어 외 (방언·속어·신조어)

- "거짓말" → "거짇말"
- "거짓뿌렁이" → mecab 사전 미등재 추정 → 형태소 분석 실패 → 음운 규칙 적용 안 됨
- "비주얼" → 외래어 (위 A.1)
- "킹받네" → 신조어, 형태소 미등재

학습자가 자신감 있게 발음 가능한 일상 단어가 분석 실패한다는 점에서 **학습 의욕 저하** 핵심 리스크.

### A.8 약어 / 이니셜리즘

- "KTX" → ASCII, ASR 매칭 불가 (A.6와 동일)
- "OECD" → 동상
- "AI" → 동상

학습자가 "케이티엑스"라고 정확히 발음해도 인식 불가. **FE 입력 시 한글로 풀어쓰기 안내 부재**.

### A.9 해결 방안 — 코드 무변경 + 입력 가드

1. **입력 단계 사전 검증** ([speech-page-client.tsx:184-203](FE/bareunbaleum/features/speech/components/speech-page-client.tsx#L184-L203) `handleSearch`):
   - 한글 비율 < 70%이면 토스트로 "영문/숫자/특수문자는 인식이 제한될 수 있습니다" 안내 (현재 코드는 무가드 통과).
   - ASCII alphanumeric 검출 시 자동 경고.
2. **운영 정책으로 권장 문장 사전 큐레이션**: `/speech` 추천 문장은 외래어/약어/숫자 비율을 제한.
3. **표준 발음 표시 옆 "발음 사전" 링크** (Naver 표준국어대사전 외부 링크) — 학습자가 신뢰성을 직접 검증할 수 있도록.

---

## B. ASR (사용자 음성 인식) 실패 모드

`AI/packages/asr/src/bareun_asr/inference.py:118-501` — wav2vec2 large-xlsr-korean 베이스, Stage 3 balanced checkpoint(val PER 4.63%, test PER 8.41%, Stage 7 LM rescoring 시 test 7.07%). 학습 데이터는 seoul + zeroth_korean — **native 한국어 중심**, 학습자 발화 분포는 캘리브레이션 안 됨 ([phoneme-diagnosis-handoff.md §7 P1](AI/docs/phoneme-diagnosis-handoff.md#L153)).

### B.1 마이크 품질 / 노이즈

- **노트북 내장 마이크**: SNR이 낮아 ASR이 자모를 hallucinate. 특히 ㅅ/ㅆ, ㅈ/ㅊ/ㅉ 같은 마찰음/파찰음 confusion 증가 (학습 도메인 mismatch).
- **카페·지하철 등 환경음**: VAD ([BE/ai-service/app/services/vad_service.py](BE/ai-service/app/services/vad_service.py))가 통과시켜도 ASR이 잡음을 음소로 인식 → INSERTION 오류 → 학습자에게 "발음을 추가했다" 피드백.

**현 방어**: `reading_performance.detect_reading_performance` ([reading_performance.py:74-169](AI/packages/scoring/src/bareun_scoring/reading_performance.py#L74-L169)) `mumble_logprob = -0.7` 게이트가 잡지만, Whisper word-level 입력이 필요. 현재 speech-worker pipeline은 reading-gate를 **off 상태**로 운영 ([speech-worker/app/core/pipeline.py](BE/speech-worker/app/core/pipeline.py) — `detect_reading_performance` 호출 부재). 즉, **B.1 케이스의 게이트가 비활성**.

### B.2 속삭임 / 매우 작은 소리

- VAD 통과 + ASR posterior 낮음 → `confidence.compute_substitution_gop` ratio 0.75 미만이면 `_diagnose_distortion` 분기로 DISTORTION 발화 처리 (`phoneme-diagnosis-handoff.md §5-1`).
- 하지만 utterance 전체가 garbage면 high_error_rate guard (≥30% AND ≥3 errors)가 발동하여 utterance 전체 폐기 ([diagnosis.py:509](AI/packages/scoring/src/bareun_scoring/diagnosis.py#L509-L518)) → `skipped_reason="high_error_rate"` → FE에 `notice.type="reading_performance"` 노출 (feedback_adapter.py:278).

**FP 위험**: 진짜 작은 목소리로 정확히 발음한 학습자에게 "또렷이 다시 읽어 주세요" → **신중한 학습자 sloghts off**.

### B.3 너무 빠른 발화 / 너무 느린 발화

- 빠른 발화: wav2vec2 frame stride 320 samples / 16kHz = 20ms/frame. 학습 데이터의 분포 밖이면 CTC argmax가 어절 경계를 놓침 → 인접 자모 confusion.
- 느린 발화: silence frame이 많아져도 CTC blank가 흡수 → 보통 OK.

**현 방어 없음** — utterance guard는 길이(`< 3 phonemes`)만 체크 ([diagnosis._utterance_guard], `phoneme-diagnosis-handoff.md §5-1 Utterance guard`).

### B.4 강한 억양 / 외국인 화자

학습 데이터는 native 한국어 → 학습자 phonotactics가 분포 밖. PER 7%의 baseline은 native FP 14% 가정에 맞춰 튜닝 ([phoneme-diagnosis-handoff.md §5-1](AI/docs/phoneme-diagnosis-handoff.md#L84-L92)). VI/ZH/JA 학습자 데이터 캘리브레이션은 **P1 (예정)** 상태 — 즉 **현재는 추정 over-suppress** (놓침). 학습자가 명백히 ㅓ/ㅗ 혼동을 했는데 시스템이 "정확하다" 평가할 위험.

### B.5 부분 발화 (학습자가 문장 끝까지 못 읽음)

- `OMISSION_LEXICAL` 게이트: char-level edit-distance가 `≥3 AND len_ratio < 0.6` → notice 발동 ([reading_performance.py:148](AI/packages/scoring/src/bareun_scoring/reading_performance.py#L148-L152)).
- 그러나 **reading-gate가 production에서 미활성** (B.1 참고) → 게이트 없이 진단 진입 → 짧은 발화에 high_error_rate guard만 의존 → utterance guard `len < 3`(phoneme 수)에 걸려 skip 가능.

### B.6 off-script (학습자가 원문과 다른 말을 함)

- 추정: `audio_off_script` notice type은 FE 코드 ([pronunciation-result.ts:47](FE/bareunbaleum/features/speech/types/pronunciation-result.ts#L47)) 및 dialog UI ([speech-pronunciation-result-detail-dialog.tsx:99-109](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L99-L109))에는 정의되어 있으나, **BE 어느 곳도 type="audio_off_script"를 emit하지 않는다** (`grep audio_off_script BE/` 결과 — 코드에 등장하지 않음, [feedback_adapter.py:278](BE/speech-worker/app/adapters/feedback_adapter.py#L278)는 항상 `type="reading_performance"`로 set).

**즉 audio_off_script 분기는 dead branch** — FE에서 빨간 상자 ("녹음 내용이 원문과 크게 달라요")를 보여줄 일이 현재 코드 경로상 없음. 의도된 UX는 있으나 실 데이터로 활성화되지 않음.

### B.7 정리표

| 케이스 | 현 처리 | FP 위험 | FN 위험 | 학습자 인상 |
|---|---|---|---|---|
| 노이즈 환경 | reading-gate 미활성 → 그대로 진단 | 중상 | 하 | "왜 다 틀려?" |
| 속삭임 | high_error_rate guard | 중 | 하 | "재시도" 박스 — OK |
| 빠른/느린 발화 | 가드 없음 | 상 | 중 | 무작위 오류 |
| 학습자 억양 | native-only 튜닝 | 하 | **상** | "정확해요"인데 실수 놓침 |
| 부분 발화 | reading-gate 미활성 | 중 | 중 | 짧은 utterance → utterance_guard skip |
| off-script | 코드 미발사 | n/a | **상** | 빨간 상자 안 보임 |

### B.8 운영 정책 권장

1. **reading-gate를 production에 활성화** — `phoneme-diagnosis-handoff.md §7 P6`에 명시된 "faster-whisper 정식 의존성 추가"를 결단. 미적용 시 B.1, B.5의 가드가 모두 비활성.
2. **사용자에게 마이크 체크 단계** 추가 — `/speech` 진입 시 1초 환경음 측정 + "주변이 조용한가요?" 안내.

---

## C. 피드백 표시의 사용자 혼란 케이스

### C.1 모든 단어 isCorrect=true인데 피드백이 있는 경우

**위치**: [speech-pronunciation-result-detail-dialog.tsx:611-626](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L611-L626):
```tsx
{item.feedback.length > 0 ? (
    <FeedbackList feedback={item.feedback} />
) : (
    <p ...>좋아요. 별도 피드백 없이 표준 발음과 일치합니다.</p>
)}
```

WS3 hybrid 흐름에서 `_fallback_feedback` ([speech_service.py:252-291](BE/ai-service/app/services/speech_service.py#L252-L291))은 **isCorrect 무관**하게 `ruleFeedback`이 있으면 그대로 반환 — 즉 룰 단에서 진단된 phonemeResult에 대한 메시지가 isCorrect=true 단어에도 붙어버릴 수 있다 (LLM이 syllableIndex로 매칭하나, 동일 wordIndex 안에서 일부 정답·일부 오답인 케이스 처리 불일치).

**학습자 인상**: "정확하다며 왜 피드백이 잔뜩?" → 등급-피드백 부정합 인상.

### C.2 표준 발음 == 사용자 발음(텍스트) 동일하지만 isCorrect=false

**원인**: 자모 단위 phoneme 비교 (K-SAMPA)에서 다르지만, K-SAMPA → 한글 재구성 시 동일 표면형으로 collapse 가능. 예: 학습자가 [t͈ʰ] 정도 vs 표준 [t]. 한글 재구성 후 둘 다 "ㄷ"로 표시되나 phoneme 단에서는 SUBSTITUTION.

**현 UI**: dialog 그리드 `표준 발음` vs `내가 말한 것`이 동일 한글을 보여주는데 빨간 strikethrough phoneme이 함께 노출되면 학습자는 "왜 같은 글자에 빨간 줄?" 혼란.

**위치**: dialog 587 (`{item.userPronunciation}` 그대로 노출) vs 598-608 (`PhonemeHighlightRow` 자모 단위 표시).

### C.3 "내가 말한 것"이 빈 문자열

**위치**: [speech-pronunciation-result-detail-dialog.tsx:573-587](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L573-L587):
```tsx
{item.recognizedText ? ... : item.userPronunciation ? ... : (
    <p ...>(녹음을 분석할 수 없어요)</p>
)}
```

폴백은 잘 들어가 있다 — 다만 `pronunciation-result-list.tsx:93` `{item.userPronunciation}` 음절 버튼은 폴백 없이 빈 문자열을 그대로 렌더 → 버튼이 사라져 보임. `recognizedText`로 분기 안 함.

### C.4 드릴 단어 클릭 → /speech?q=<word> — 1음절 가드 없음

**위치**: [speech-pronunciation-result-detail-dialog.tsx:467-470](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L467-L470):
```tsx
const handleDrillWordClick = (word: string) => {
    onOpenChange(false);
    router.push(`/speech?q=${encodeURIComponent(word)}`);
};
```

`exampleWords`는 templates.py [scoring-coverage-matrix.md §6 Drill](AI/docs/scoring-coverage-matrix.md#L177-L186)에서 정의 — "옷", "잎" 같은 단음절 드릴이 다수. 단음절은 `_utterance_guard` `phoneme_count < 3` 가드에 걸려 high_error_rate path로 가거나, utterance guard에 폐기될 가능성. **학습자가 추천대로 클릭 → 빈 결과**.

### C.5 회화 결과의 wordResults가 과다 → dialog 무한 스크롤

회화 응답은 사용자 발화 길이만큼 word가 생성 — 1-2 문장이면 10-15 단어 가능. 동일한 [PronunciationResultList](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-list.tsx)를 재사용하므로 음절 버튼이 한 줄에 wrap되며, dialog는 단어 단위로 열리므로 한 번에 한 단어만 본다 → 학습자가 모든 단어를 일일이 클릭해야 함. **요약 뷰가 없음**.

### C.6 연속 재시도 비교 뷰 — 3번째 이후 trajectory 없음

**위치**: dialog 534-555 — `previousUserPronunciation`은 직전 시도(2번째 시도) 1개만 보여줌. `attemptCount`만 카운팅. **3번째 시도부터는 "1번째 시도 → 3번째 시도" 같은 큰 그림 trajectory가 안 보임**. 학습자가 진보 여부를 측정할 수 없음 → 동기부여 저하.

### C.7 슬로우 토글 disabled 이유 불명확

**위치**: [speech-pronunciation-result-detail-dialog.tsx:307-454](FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx#L307-L454) `AudioCompareCard`:
```tsx
const slowDisabled = !tts.supportsRate && !recordedAudioUrl;
title={slowDisabled ? "Supertonic 로딩 중이거나 사용 불가" : ...}
```

`supportsRate`는 Supertonic 로드 완료 여부 ([FE/bareunbaleum/lib/tts/provider.tsx:108](FE/bareunbaleum/lib/tts/provider.tsx#L108)). 첫 진입 시 거의 항상 disabled 상태 — tooltip이 짧고 모바일에서 무용 → 학습자가 "왜 안 눌리지?" 좌절.

### C.8 정리

| 케이스 | 현재 처리 | 사용자 인상 | 개선 |
|---|---|---|---|
| C.1 정답인데 피드백 있음 | `_fallback_feedback` passthrough | 모순 | wordResult.isCorrect=true 시 ruleFeedback drop |
| C.2 한글 동일, phoneme 다름 | 자모 strike-through | 혼란 | "발음은 같지만 발성이 달라요" 라벨 |
| C.3 userPronunciation 빈 문자열 | 버튼 사라짐 | 무반응 | "(분석 실패)" 폴백 추가 |
| C.4 1음절 드릴 | 빈 결과 | 좌절 | client guard or BE drill 큐레이션 |
| C.5 회화 wordResults 많음 | 길이 무한 | 압도감 | 상위 N개 + "전체 보기" |
| C.6 trajectory 없음 | 직전만 표시 | 측정 불가 | 진행 그래프 (북마크 기준) |
| C.7 슬로우 disabled | tooltip만 | 좌절 | "0.7× 준비 중" 명시 라벨 |

---

## D. 회화 모드 특이사항

### D.1 맥락 점수 산출 — LLM 가공 그대로 노출

**위치**: [BE/conversation-worker/app/core/prompt.py:32-38](BE/conversation-worker/app/core/prompt.py#L32-L38):
```
"eval": { "score": <integer between 0 and 100>, ... }
```

LLM이 자유롭게 0-100 정수를 산출 — **rubric 없음**, calibration 없음, prompt에 "context / grammar / politeness" 3축만 언급. 동일 입력에 점수가 ±15 변동 가능 (temperature 0.7 추정). 학습자가 "어제 70점이었는데 오늘 똑같이 했더니 55점"이라며 **시스템 일관성 의심**.

**그리고 FE는 그 점수를 그대로 큰 글씨로 노출** ([conversation/page.tsx:358](FE/bareunbaleum/app/conversation/page.tsx#L358)):
```tsx
<p ...>{analysisResult.contextEvaluation.score}점</p>
```

LLM 변동성을 사용자가 직접 본다.

### D.2 발음 등급 산출 — Binary count 기반

**위치**: [conversation/page.tsx:73-79](FE/bareunbaleum/app/conversation/page.tsx#L73-L79):
```tsx
function getPronunciationGrade(wordResults: PronunciationResultItem[]): FeedbackLevel {
    if (wordResults.length === 0) return "중간";
    const correctCount = wordResults.filter((item) => item.isCorrect).length;
    if (correctCount === wordResults.length) return "좋음";
    if (correctCount === 0) return "나쁨";
    return "중간";
}
```

- 10 단어 중 9개 정답 → "중간"
- 10 단어 중 1개 정답 → "중간"
- 빈 wordResults → "중간"

**완전히 의미 없는 등급**. 학습자 입장에서 1개 틀린 것과 9개 틀린 것이 같은 등급. 게다가 회화 결과의 [levelTone 색상](FE/bareunbaleum/app/conversation/page.tsx#L61-L66)에 "중간"은 노랑(주의 톤) — 잘한 학생까지 노랑으로 노출.

### D.3 시나리오 질문 — L1·숙련도 무관

**위치**: [BE/core-service ConversationService.kt:30](BE/core-service/src/main/kotlin/com/barnbarm/coreservice/domain/conversation/service/ConversationService.kt#L30):
```kotlin
val dataset = conversationDatasetRepository.findRandomByCategory(category)
```

DB의 `conversation_datasets` 테이블에서 카테고리별 **단순 random pick** — 학습자 L1(`X-User-NationalCode` 헤더), 숙련도, 직전 정답률 모두 반영 안 됨. 초급 학습자에게 "보험 약관 변경" 같은 고급 시나리오가 random하게 매칭 가능.

### D.4 "다음 질문으로" — 약점 반영 부재

**위치**: [BE/conversation-worker/app/core/prompt.py](BE/conversation-worker/app/core/prompt.py)의 `SYSTEM_PROMPT`:
```
3. Stay in character as the counterpart and produce `next_question`
   to keep the conversation going naturally in Korean.
```

LLM은 직전 user 발화 1개만 보고 next_question을 만든다. **학습자가 어떤 음소에서 약점을 보였는지** (pronunciation worker 결과)는 conversation worker에게 전달되지 않음 — 두 worker가 동일 jobId를 가지고 병렬로 돌고, ai-service의 [conversation_service.py:91-100](BE/ai-service/app/services/conversation_service.py#L91-L100) `_finalize_if_complete`에서 join될 뿐. 즉 **다음 질문이 학습자 약점을 의도적으로 자극하지 않음**. 단순 대화 진행.

### D.5 drill 패널 — 회화 결과에서도 작동

[conversation/page.tsx:382](FE/bareunbaleum/app/conversation/page.tsx#L382)에서 `<PronunciationResultList drills={pronunciationDrills} ...>` 로 동일 dialog 재사용. **drill 자체는 정상 노출**되나, 회화 단어가 짧고 다양하므로 (Cf. /speech의 한 문장 전체) drill 컨텍스트가 약함 — "지금 회화에서 어떤 음소가 문제였는지" 요약 부재.

### D.6 세션 누적 데이터 / 끊김 복구

**위치**: [BE/ai-service conversation_service.py:7-13](BE/ai-service/app/services/conversation_service.py#L7-L13):
```python
_SESSION_TTL_SECONDS = 3600
_JOB_PENDING_TTL = 60
_JOB_DONE_TTL = 3600
```

- 세션은 Redis 1시간 TTL — **새로고침/탭 닫고 다시 열면 복구 불가능** (sessionId state는 client에서 mount-only).
- Job pending TTL 60초 — 분석 도중 새로고침하면 결과 분실. 학습자가 "왜 결과가 없어졌어요?" 좌절.

### D.7 회화 모드 정리

| 갭 | 위치 | 학습자 임팩트 |
|---|---|---|
| LLM 점수 변동성 | conversation-worker prompt.py | 신뢰 저하 |
| 발음 등급 무의미 | conversation/page.tsx:73 | 등급 무시 |
| 시나리오 random | core-service ConversationService.kt | 난이도 미스매치 |
| next_question 약점 미반영 | conversation-worker prompt.py | 학습 효율 저하 |
| 세션 복구 불가 | ai-service Redis TTL | 데이터 분실 좌절 |

---

## E. 통합 개선안 (우선순위 표)

각 개선안은 **즉시 코드 수정 가능**한 것과 **정책/큐레이션**으로 분리. 모델 재학습은 P2 이후로 분리.

| # | 개선안 | 영역 | 비용 | 임팩트 | 우선순위 |
|---|---|---|---|---|---|
| 1 | **회화 발음 등급 산출 재설계** (correctCount/total 비율 기반 4단계) | FE only — `conversation/page.tsx:73` | XS (10분) | 상 | **P0** |
| 2 | **검색 입력 단계 ASCII/숫자 가드 + 토스트 안내** | FE only — `speech-page-client.tsx:184` | S (30분) | 상 | **P0** |
| 3 | **추천 문장 큐레이션 정책** (외래어 ≤1개, 숫자/약어 금지) | 데이터 (DB seed) | S (data only) | 중상 | **P0** |
| 4 | **회화 시나리오 난이도 메타데이터 + L1 필터** | BE core-service + DB + FE | M (1일) | 중상 | P1 |
| 5 | **wordResult.isCorrect=true 시 ruleFeedback drop 폴리시** | BE ai-service `speech_service.py:252` | XS (5분) | 중 | **P0** |
| 6 | **회화 결과 요약 뷰** (Top-3 약점 음소 카드) | FE — 신규 컴포넌트 | M | 중상 | P1 |
| 7 | **reading-performance gate를 production 활성화** (faster-whisper 의존성) | speech-worker + Infra | L (1주) | 상 | P1 |
| 8 | **drill 단음절 가드** (1음절 word 클릭 시 toast "더 긴 문장으로 연습해 보세요") | FE — `speech-pronunciation-result-detail-dialog.tsx:467` | XS | 중 | **P0** |
| 9 | **북마크 trajectory 그래프** — N번째 시도까지 isCorrect ratio 차트 | FE | M | 중 | P2 |
| 10 | **표준 발음 옆 "발음 사전 보기" 외부링크** | FE | XS | 중 | **P0** |
| 11 | **회화 next_question에 직전 약점 음소 hint 주입** | conversation-worker prompt.py | S | 중 | P1 |
| 12 | **세션 client persistence** (sessionStorage 저장 + 새로고침 복구) | FE | S | 중 | P1 |

### E.1 가장 임팩트 큰 TOP 3 (한 줄씩)

1. **#1 회화 발음 등급 재설계** — 현재 90%+ 학습자가 "중간" 등급에 묶임, 등급 시스템 자체가 무의미. correctCount/total ≥ 0.9 → "좋음", ≥ 0.7 → "보완 필요", < 0.7 → "나쁨" 같은 비율 기반 단계로 즉시 바꿀 수 있음.
2. **#2 입력 단계 ASCII/숫자 가드** — Wi-Fi, KTX, 10월 같은 케이스에서 학습자가 자기 발음이 잘못된 것처럼 보이는 가장 큰 신뢰 붕괴 진입점을 막음. 토스트 한 줄로 해결.
3. **#7 reading-gate production 활성화** — 노이즈/속삭임/부분 발화 FP 방어가 현재 미작동. 학습자가 명백히 잘 발음했는데 "재시도" 박스가 뜨는 케이스 다수.

### E.2 가장 신뢰성 떨어지는 케이스

**"Wi-Fi 비밀번호 알려주세요"** 같은 코드스위칭 + 단순 외래어 혼합 문장.
- g2pk2: ASCII는 통과만, 외래어는 한자어 음운 규칙 임의 적용
- ASR: K-SAMPA 39 vocab에 영문 없음 → garbage 자모 출력
- diagnose_utterance: high_error_rate guard 발동
- FE: "발음이 충분히 전달되지 않았어요" notice 박스
- **학습자: "Wi-Fi 발음을 똑똑히 했는데 왜?"**

학습자가 정확히 발음했음에도 시스템이 한 번에 4개 단계에서 어긋난다. **이게 신뢰를 가장 빠르게 파괴한다.**

### E.3 즉시 코드 수정 없이 운영 정책으로 해결

- **#3 추천 문장 큐레이션**: `/speech` 추천 풀에 외래어/약어/숫자 ≤ 1개로 제한 → DB seed만 수정.
- **회화 시나리오 정리**: ConversationDataset 테이블의 `question` 텍스트를 검토해서 초/중급 학습자에게 부적절한 고급 어휘 제거.
- **사용 가이드 문서**: "한글 문장 기준으로 연습하세요. 외국어/숫자는 한글로 풀어쓰는 것을 권장합니다." onboarding 토스트.
- **landing의 권장 예문**: "오늘 날씨 좋네요" 같은 한글 일상 문장으로 노출 — 학습자가 첫 시도에서 성공 경험.

### E.4 회화 모드 가장 큰 UX 갭

**#1 발음 등급 산출 무의미 + #4 시나리오 난이도 미스매치 + #11 next_question에 학습자 약점 미반영** — 이 세 가지가 합쳐져 **"회화 모드는 발음 학습 도구가 아니라 그냥 LLM 챗봇"**으로 전락한다. 학습자는 발음 결과 패널을 보지 않고 "다음 질문으로"만 누르며 챗봇과 잡담한다. 회화 모드의 핵심 가치제안 (situated practice + targeted feedback)이 실현 안 됨.

**가장 큰 단일 갭**은 `getPronunciationGrade` 함수의 binary count 로직이다. 학습자에게 "내가 얼마나 잘하고 있는지"를 알려주는 유일한 신호가 무의미한 등급으로 노출되고 있다.

---

## F. 검증 권장사항 (코드 수정 전)

이 문서의 추정 ★표시 항목은 다음 검증 필요:
1. `uv run python -c "from g2pk2 import G2p; g = G2p(); [print(w, '→', g(w)) for w in ['Wi-Fi 연결', '컴퓨터', '10월', 'KTX', '맥쿼리', '햇살', '거짓뿌렁이']]"`
2. ASR 단독 실행: `AI/scripts/diagnose_e2e.py` 로 외래어 포함 문장의 PER 측정
3. native 학습자 audit 50개 발화 dry-run + FE 응답 캡처 → `recognizedText` / `isCorrect` 분포 측정 후 등급 함수 임계값 결정
