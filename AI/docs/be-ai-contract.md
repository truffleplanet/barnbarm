# BE ↔ AI Service Contract (Speech + Conversation)

> **최신 갱신 (2026-05-19)**: conversation 응답 컨트랙트에 `drills` 필드가 명시 추가됨
> (Track 3 `BE/Feat/conversation-drills-explicit`). 기존 speech 컨트랙트는 변경 없음.

---

## Conversation 응답 컨트랙트

### `GET /api/ai/v1/conversations/analyze/{jobId}` — DONE 응답 형식

```json
{
  "status": "DONE",
  "userAnswer": "<학습자 발화 원문>",
  "contextEvaluation": {
    "score": 85,
    "grade": "좋음",
    "feedback": "자연스럽고 적절한 표현이에요!"
  },
  "pronunciationEvaluation": {
    "wordResults": [ /* speech 컨트랙트 §정식 응답 스키마와 동일 */ ],
    "drills": [ /* speech 드릴과 동일 형식, optional */ ]
  },
  "nextQuestion": "그럼 음료는 뭘로 하시겠어요?",
  "drills": [
    { "canonical": "ㄹ", "realized": "", "exampleWords": ["달", "물", "겨울"] },
    { "canonical": "ㄱ", "realized": "ㄲ", "exampleWords": ["가", "까"] }
  ]
}
```

**`drills` 필드 명시 이유**: 기존 구현은 conversation-worker / ai-service 모두 drills
를 암묵적으로 통과(pass-through)하거나 생략해 FE ↔ core-service 간 컨트랙트가 불안정했다.
`BE/Feat/conversation-drills-explicit`에서 모든 레이어에 명시적으로 추가:

| 레이어 | 파일 | 변경 내용 |
|---|---|---|
| conversation-worker | `BE/conversation-worker/app/core/models.py` | `DrillItem` 모델 추가, `ConversationResponse.drills: list[DrillItem] = []` |
| ai-service consumer | `BE/ai-service/app/kafka/consumer.py` | `_handle_conversation_message`에서 `drills` 읽어 저장 |
| ai-service service | `BE/ai-service/app/services/conversation_service.py` | `_finalize_if_complete`에서 `drills` finalResult 포함 |
| ai-service model | `BE/ai-service/app/models/conversation.py` | `ConversationDrillItem` Pydantic 모델 추가 |
| core-service DTO | `BE/core-service/.../dto/response/ConversationDrillItem.kt` | Kotlin data class |
| core-service DTO | `BE/core-service/.../dto/response/ConversationAnalyzeResultResponse.kt` | 전체 DONE 응답 DTO |

**drills wire shape** (speech 드릴과 동일):
```json
{ "canonical": "ㄹ", "realized": "", "exampleWords": ["달", "물", "겨울"] }
```

**레거시 호환**: `drills` 필드 absent (mock-ai-worker, 구 conversation-worker) → ai-service가
빈 리스트(`[]`)로 폴백. FE는 `drills?.length > 0`으로 분기하면 안전.

**conversation-worker 생성 여부**: 현재 conversation-worker는 LLM(Gemma Tutor)만 사용하며
bareun_feedback 파이프라인을 실행하지 않으므로 `drills`는 기본값 빈 리스트.
향후 speech-worker 결과를 세션 컨텍스트에서 forwarding하는 통합 경로가 생기면 자동으로 채워진다.

---

# BE ↔ AI Speech Response Contract

## 결정 사항 (이 문서가 정식 컨트랙트)

**BE/FE에 전달되는 speech 평가 응답 스키마는 현재 `BE/mock-ai-worker`가 발행하는 `wordResults` 형식을 정식 컨트랙트로 유지한다.** 후속 통합 브랜치(P4)에서 `bareun-feedback`이 반환하는 `FeedbackResult`는 BE/ai-service 내 **어댑터 레이어**가 `wordResults`로 변환한다.

### 왜 wordResults 형식인가

- FE [PronunciationResultItem](../../FE/bareunbaleum/src/speech/types/pronunciation-result.ts), core-service [SaveBookmarkRequest](../../BE/core-service/src/main/kotlin/...) (Kotlin), DB 스키마 `user_practice_feedbacks(pronunciationType, content)` 가 이미 word-level + `{type, content}` 모양에 결합되어 있다. 변경 비용 ~50–100 LOC + DB 마이그레이션.
- 발음 학습 UX가 단어별 hit/miss 표시에 최적화 — utterance-level `FeedbackResult.messages`는 패러다임 자체가 다르다.
- AI 패키지(`bareun-feedback`)는 raw 출력(`FeedbackResult`)을 그대로 반환하도록 두는 게 단일 책임 측면에서 깔끔. 변환 책임은 serving 측인 ai-service에 둔다.

### 거른 옵션

| 옵션 | 거른 이유 |
|---|---|
| A. AI의 `FeedbackResult`를 그대로 응답 | FE/core-service/DB 모두 수정 + 마이그레이션. 통합 브랜치 폭발. |
| C. 둘 다 보내고 FE가 선택 | 분기 복잡도. single source of truth 위반. |

---

## 정식 응답 스키마

Kafka 토픽 `speech_response` 페이로드 (현 mock과 동일):

```json
{
  "jobId": "01HZQ3...uuid",
  "wordResults": [
    {
      "original": "국물",
      "standardPronunciation": "궁물",
      "userPronunciation": "굼물",
      "isCorrect": false,
      "feedback": [
        {
          "type": "비음화",
          "content": "{syllable}에 비음화가 있어요: 받침 [ㄱ/ㄷ/ㅂ] 뒤 [ㄴ/ㅁ]이 오면 받침을 [ㅇ/ㄴ/ㅁ]으로 발음해요."
        }
      ]
    }
  ]
}
```

**Pydantic 모델**: [BE/ai-service/app/models/speech.py](../../BE/ai-service/app/models/speech.py) 의 `WordPronunciationResult` + `WordFeedback`. 변경 없음.

---

## 어댑터 인터페이스 (구현 완료, `AI/Feat/113-Integration`)

**실제 위치**: [BE/speech-worker/app/adapters/feedback_adapter.py](../../BE/speech-worker/app/adapters/feedback_adapter.py)
+ [BE/speech-worker/app/adapters/labels.py](../../BE/speech-worker/app/adapters/labels.py).
어댑터는 응답을 발행하는 worker 쪽에 두는 게 자연스럽다는 판단으로 ai-service가 아닌 speech-worker에 배치 (변경 사유: ai-service는 producer/consumer 라우팅만 담당, 변환은 worker의 책임).

```python
# 시그니처
from bareun_common.schemas import FeedbackResult, G2PResult
from bareun_scoring.diagnosis import DiagnosedError
from app.core.models import WordPronunciationResult


def to_word_results(
    *,
    input_text: str,
    g2p: G2PResult,
    diagnosed: list[DiagnosedError],
    feedback: FeedbackResult,
    surface_policy: str = "l1_only",
    skipped_reason: str | None = None,
) -> list[WordPronunciationResult]:
    """Project utterance-level FeedbackResult down to word-level wordResults.

    Algorithm:
      1. Split input_text by whitespace into words; record each word's
         (char_start, char_end) span.
      2. For each FeedbackMessage / HighlightSpan / DiagnosedError, locate
         the word whose char span contains the error's char_start
         (HighlightSpan) or canonical_syllable_index (DiagnosedError).
      3. For each word, build a WordPronunciationResult:
         - original          = surface word from input_text
         - standardPronunciation = corresponding span in g2p.pronunciation
         - userPronunciation = recognized_text word slice (WS2 한글
                               reconstruction). Empty string when
                               recognition unavailable; NEVER a placeholder
                               label. Reading-performance cause is carried
                               on the separate ``notice`` field.
         - isCorrect         = len(word.errors) == 0
         - feedback          = [{type, content} for each surfaced error]
    """
```

### `feedback[].type` 룩업 (L1Signature → 한국어 라벨)

`FeedbackMessage`가 어떤 진단에서 왔는지를 word-level 응답에서 사용자가 보기 쉬운 한국어 라벨로 표시. ai-service 측 단일 룩업 상수 또는 i18n 키로 둔다.

| L1Signature | type 라벨 |
|---|---|
| `ZH_LARYNGEAL_3WAY_CONFUSION` / `JA_LARYNGEAL_3WAY_CONFUSION` | 평·경·격 구분 |
| `ZH_CODA_OBSTRUENT_LOSS` | 종성 폐쇄음 |
| `ZH_CODA_NASAL_CONFUSION` / `VI_CODA_NASAL_MERGER` | 종성 비음 |
| `ZH_LIQUID_RETROFLEX` / `JA_LIQUID_LATERAL` / `VI_NORTHERN_R_FRICATIVE` | ㄹ 발음 |
| `VI_CODA_LIQUID_LOSS` | 종성 ㄹ |
| `ZH_VOWEL_EO_O_MERGER` / `JA_VOWEL_EO_O_MERGER` | ㅓ·ㅗ 구분 |
| `ZH_VOWEL_EU_U_MERGER` / `JA_VOWEL_EU_U_MERGER` | ㅡ·ㅜ 구분 |
| `VI_VOWEL_BACK_MERGER` | 후설 모음 구분 |
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | 모음 첨가 |
| `JA_SIBILANT_TENSE_CONFUSION` | ㅅ·ㅆ 구분 |
| `JA_GLIDE_DROP` | 이중모음 활음 |
| `VI_INITIAL_PLAIN_VOICED` | 어두 평음 |
| `VI_TENSE_CONSONANT_FAILURE` | 경음 발음 |
| `VI_DIPHTHONG_UI_FAILURE` | ㅢ 발음 |

`PhonologicalProcess`는 enum 자체가 한국어 명칭과 대응되므로 (`NASALIZATION → "비음화"` 등) [bareun_common.taxonomy.PHONOLOGICAL_PROCESS_TO_STANDARD_RULES](../packages/common/src/bareun_common/taxonomy.py) 와 같은 별도 매핑을 사용:

| Process | type 라벨 |
|---|---|
| `NASALIZATION` | 비음화 |
| `LATERALIZATION` | 유음화 |
| `PALATALIZATION` | 구개음화 |
| `ASPIRATION` | 격음화 |
| `TENSIFICATION_*` (5종) | 경음화 |
| `H_DELETION` | ㅎ 탈락 |
| `RESYLLABIFICATION` | 연음 |
| `CLUSTER_SIMPLIFICATION` | 자음군 단순화 |
| `CODA_NEUTRALIZATION` | 종성 평음화 |
| `N_INSERTION` | ㄴ 첨가 |
| `READING_PERFORMANCE` (utterance-level) | 읽기 오류 |

Generic 폴백(`(Domain, Form)` 만 매칭된 경우):

| Domain × Form | type 라벨 |
|---|---|
| `SEGMENTAL_CONSONANT × *` | 자음 발음 |
| `SEGMENTAL_VOWEL × *` | 모음 발음 |
| `SUPRASEGMENTAL_SYLLABLE_STRUCTURE × INSERTION` | 음절 구조 |

### `content` 매핑

`FeedbackMessage.text`를 그대로 `WordFeedback.content`로 사용한다. 슬롯(`{canonical}`, `{realized}`, `{syllable}`)은 [bareun_feedback.builder._render_message](../packages/feedback/src/bareun_feedback/builder.py)가 이미 채워서 반환하므로 추가 가공 불필요.

---

## 정보 손실 처리 방침

`FeedbackResult`에는 wordResults에 직접 매핑되지 않는 두 필드가 있다.

### highlights (HighlightSpan)

- `char_start` / `char_end`는 input_text 기준 절대 좌표.
- **현재(이 컨트랙트)**: 어댑터는 highlights를 단어 어떤 글자 단위로 매핑하지 않고, `isCorrect=false`로 표시되는 word 자체가 시각적 highlight 역할을 한다.
- **후속 확장 여지**: word-level 응답에 `wordResults[].highlight: {char_start, char_end} | null` 필드 추가 가능. 이 컨트랙트 버전에서는 미포함.

### drills (DrillPair) — ✅ 활성화 (drill-activation 브랜치)

- 후속 연습 단어 리스트는 word 단위로 1:1 매핑이 어색 (한 단어에 drill이 여러 개일 수도, 없을 수도).
- **현재(이 컨트랙트, 활성화됨)**: utterance-level `response.drills` 필드를 `wordResults` 옆에 형제로 추가. FE dialog에서 "이런 단어도 연습해 보세요" 섹션으로 노출하며, 각 단어를 클릭하면 `/speech?q=<word>`로 라우팅된다.
- **wire shape**:
  ```json
  {
    "jobId": "...",
    "wordResults": [...],
    "drills": [
      { "canonical": "ll", "realized": "nn", "exampleWords": ["달·난", "물·문"] },
      { "canonical": "k0", "realized": "ng", "exampleWords": ["국·궁"] }
    ]
  }
  ```
- **dedupe 규칙**: `(canonical, realized)` 키가 동일한 DrillPair는 하나로 병합, exampleWords 내 중복 단어도 제거.
- **정렬 기준**: exampleWords 수 내림차순 (더 많은 연습 예시를 가진 contrast가 위).
- **빈 exampleWords**: drop — FE에서 클릭할 것이 없는 drill은 전달하지 않음.
- **레거시 호환**: drills 필드는 optional(`None` / absent). drills가 없는 legacy 응답도 FE 깨지지 않음.

### reading_performance gate

- `UtteranceType.READING_PERFORMANCE`로 진단된 발화는 음소-레벨 분석이 없으므로 wordResults는 어떻게 구성하나?
- **방침**: 각 word를 `isCorrect=true`로 두지 말고, **`isCorrect=false` + `feedback=[{type: "읽기 오류", content: "(reading_performance에 해당하는 안내 문구)"}]`** 형태로 일괄 발행. utterance-level 사유(MUMBLING vs FILLER vs RESTART)는 `feedback.content`에 명시.

---

## 후속 확장 여지 (이 브랜치에서 변경 없음, 명시만)

| 필드 | 추가 가치 | 우려 |
|---|---|---|
| `wordResults[].severity: "info" \| "warn" \| "error"` | FeedbackMessage.severity 정보 전달 | FE 디자인 토큰 정의 필요 |
| `wordResults[].l1Signature: string \| null` | 어떤 L1 시그니처가 발화됐는지 raw enum value 노출 | 통계/분석용; 사용자에게는 노출 안 함 |
| `response.drills: DrillPair[]` | 연습 단어 리스트 | ✅ 활성화 (drill-activation 브랜치) |
| `wordResults[].highlight: {char_start, char_end} \| null` | 단어 내 글자 단위 강조 | input_text 좌표 vs word 좌표 변환 |

**규칙**: 새 필드는 모두 optional로 추가. 기존 필드는 절대 제거/리네임하지 않는다 (FE/core-service 무수정 보장).

---

## WS0 신규 필드 (2026-05 — AI 평가/피드백 라인 복구)

기존 `wordResults` 컨트랙트를 깨지 않고 phoneme-level 진단 + 사용자 발음 한글 재구성을 흘려보내기 위한 optional 필드들. 후속 워크스트림(WS1~WS5)이 채우고 소비한다.

### 1. `ASRResult.recognized_text: str` (default `""`)

AI 패키지 내부 데이터 클래스. K-SAMPA 음소 시퀀스의 한글 표면형 재구성.

```
pipeline.py (WS2)
    └─ ksampa_to_hangul(asr_out.result.phoneme_tokens) → asr_out.result.recognized_text
        └─ feedback_adapter (WS1)
            └─ word slice → WordPronunciationResult.userPronunciation
                └─ FE renders (WS5)
```

### 2. `FeedbackMessage.{error_form, error_domain, l1_signature, phonological_process, canonical, realized, posterior}`

AI/common/schemas.py — 전부 optional. `bareun_feedback.builder.build_feedback`(WS3)가 채움. BE/ai-service가 LLM 프롬프트로 전달.

```
bareun_feedback.builder (WS3)
    └─ DiagnosedError.tags/posterior → FeedbackMessage.{error_form,…,posterior}
        └─ BE/ai-service/services/speech_service._generate_word_feedback (WS3)
            └─ LLM prompt: [errorForm=SUBSTITUTION, l1Signature=VI_CODA_LIQUID_LOSS, …]
                └─ richer feedback content → FE (WS5)
```

### 3. `WordPronunciationResult.phonemeResults: list[PhonemeResult] | None`

```python
class PhonemeResult(BaseModel):
    canonical: str              # 정답 자모, e.g. "ㄴ"
    realized: str | None        # 실현 자모; OMISSION일 때 None
    isCorrect: bool
    syllableIndex: int          # 0-based, 단어 내 음절 인덱스
    errorForm: str | None       # ErrorForm.value
    l1Signature: str | None     # L1Signature.value
    posterior: float | None     # (P1.8) ASR posterior — see §7
```

```
feedback_adapter.to_word_results (WS1)
    └─ DiagnosedError 버킷팅 → WordPronunciationResult.phonemeResults
        └─ Kafka → ai-service consumer (WS4)
            └─ Redis cache + JPA feedback_json 저장 (WS4)
                └─ FE PronunciationResultItem.phonemeResults (WS5)
                    └─ jamo-level highlight 렌더링
```

### 4. `WordPronunciationResult.notice: ReadingPerformanceNotice | None`

```python
class ReadingPerformanceNotice(BaseModel):
    type: str       # "reading_performance" | "audio_off_script" | ...
    message: str    # FE에 그대로 노출
```

`skipped_reason`이 발생한 utterance의 **첫 word**에만 부착. WS1에서 기존 `userPronunciation="(불명확)"` 라벨은 코드에서 제거됐고, `userPronunciation`은 `recognized_text` word slice(또는 비어 있을 때 빈 문자열)를 사용. 사유는 `notice.type` + `notice.message`로 분리.

```
feedback_adapter (WS1) when diagnosis.skipped_reason is not None
    └─ word_results[0].notice = ReadingPerformanceNotice(type=…, message=…)
        └─ FE branches by notice.type, falls back to notice.message (WS5)
```

### 5. `to_scoring_result(diagnosis) -> ScoringResult` 어댑터 (스텁)

위치: `AI/packages/scoring/src/bareun_scoring/diagnosis.py`. WS0에서 시그니처 잠금, 본문은 `NotImplementedError`. WS1이 `UtteranceDiagnosis → ScoringResult` 투영을 구현하여 wire-shape `ScoringResult`를 실제로 채움.

### 6. `response.drills: DrillPairResponse[] | null` (drill-activation 브랜치)

utterance-level 연습 단어 세트. `wordResults` 옆에 형제 키로 위치.

```python
class DrillPairResponse(BaseModel):
    canonical: str        # target phoneme / jamo
    realized: str         # erroneous realization
    exampleWords: list[str]  # camelCase wire; minimal-pair words
```

```
bareun_feedback.builder.build_feedback (AI)
    └─ FeedbackResult.drills: list[DrillPair]
        └─ feedback_adapter.to_drill_pairs (BE/speech-worker)
            └─ dedupe by (canonical, realized) + sort by len(exampleWords)
                └─ SpeechResponse.drills: list[DrillPairResponse] | None
                    └─ Kafka → ai-service consumer (passthrough, no transform)
                        └─ GET /speech/records/{job_id} → { wordResults, drills }
                            └─ FE normalizeAnalyzeResult extracts drills
                                └─ PronunciationResultDetailDialog DrillSection
                                    └─ click → /speech?q=<word> router push
```

### 7. `PhonemeResult.posterior: float | None` (P1.8)

ASR 모델이 realized phoneme 토큰을 emit할 때의 확률(0.0–1.0). `DiagnosedError.asr_posterior`를 직접 surface.

```python
# speech-worker feedback_adapter._build_phoneme_results + pipeline._phoneme_results_per_word
PhonemeResult(
    ...
    posterior=err.asr_posterior,   # DiagnosedError.asr_posterior
)
```

**의미**:
- 높을수록 ASR 모델이 확신. `>= 0.55` → 진단 신뢰 가능.
- `< 0.55` → ASR 자체가 이 token 분류에 낮은 확신; FE는 "확신 낮음" 칩 렌더.
- `None` → omission(realized phoneme 없음) 또는 posterior 계산 skip.

**FE 동작**: `PhonemeResult.posterior !== null && posterior < 0.55` → "확신 낮음" 칩 렌더 (FE에서 optional로 처리).

**wire 예시**:
```json
{
  "phonemeResults": [
    { "canonical": "ll", "realized": null,  "isCorrect": false, "syllableIndex": 0, "errorForm": "OMISSION",     "l1Signature": "VI_CODA_LIQUID_LOSS", "posterior": null },
    { "canonical": "k0", "realized": "ng",  "isCorrect": false, "syllableIndex": 1, "errorForm": "SUBSTITUTION", "l1Signature": null,                  "posterior": 0.42 }
  ]
}
```

**레거시 호환**: optional(`None` default). 기존 소비자가 필드를 모르더라도 안전.

---

### 명세 적용 파일

| 영역 | 파일 |
|---|---|
| AI 공통 스키마 | `AI/packages/common/src/bareun_common/schemas.py` |
| AI scoring 어댑터 (stub) | `AI/packages/scoring/src/bareun_scoring/diagnosis.py` |
| BE speech-worker 응답 모델 | `BE/speech-worker/app/core/models.py` |
| BE speech-worker drill 추출 | `BE/speech-worker/app/adapters/feedback_adapter.py` (`to_drill_pairs`) |
| BE speech-worker 파이프라인 | `BE/speech-worker/app/core/pipeline.py` |
| BE ai-service 응답 모델 (동기화) | `BE/ai-service/app/models/speech.py` |
| BE ai-service Kafka consumer | `BE/ai-service/app/kafka/consumer.py` |
| BE ai-service speech router | `BE/ai-service/app/api/routes/speech_router.py` |
| FE TS 타입 | `FE/bareunbaleum/features/speech/types/pronunciation-result.ts` |

**호환성**: 모든 신규 필드가 default(`None` / `""`) optional. 기존 wordResults JSON 페이로드를 새 Pydantic 모델로 역직렬화해도 깨지지 않음 — `phonemeResults`, `notice`, `recognizedText`, `posterior` 모두 누락 시 자동으로 빈/None.

---

## 어댑터 위치/책임 정리

| 책임 | 위치 | 비고 |
|---|---|---|
| 음성 → 음소 진단 (`DiagnosedError`) | [bareun_scoring.diagnosis](../packages/scoring/src/bareun_scoring/diagnosis.py) | 변경 없음 |
| L1 시그니처 attach (`tags.l1_signature`) | [bareun_feedback.l1_signatures.attach_l1_signatures](../packages/feedback/src/bareun_feedback/l1_signatures.py) | 변경 없음 |
| 한국어 메시지/하이라이트/드릴 (`FeedbackResult`) | [bareun_feedback.builder.build_feedback](../packages/feedback/src/bareun_feedback/builder.py) | 변경 없음 |
| **`FeedbackResult` → `wordResults` 변환** | **[BE/speech-worker/app/adapters/feedback_adapter.py](../../BE/speech-worker/app/adapters/feedback_adapter.py)** | type 라벨 룩업 + word span 매핑. 구현 완료 |
| Kafka publish | [BE/ai-service/app/kafka/producer.py](../../BE/ai-service/app/kafka/producer.py) | 변경 없음 |
| FE / core-service 처리 | 기존 코드 무수정 | wordResults 컨트랙트가 동일하기 때문 |

---

## P4 진행 상태 (`AI/Feat/113-Integration`)

| 항목 | 상태 |
|---|---|
| 어댑터 + 라벨 룩업 구현 (`BE/speech-worker/app/adapters/`) | ✅ |
| Worker 코어 파이프라인 — G2P → ASR → Scoring → L1 attach → Feedback → 어댑터 | ✅ |
| 모델 싱글톤 로더 (lazy, 컨테이너 1회 로드) | ✅ |
| Kafka transport (mock-ai-worker 패턴 1:1 대체) | ✅ |
| HTTP transport (Serverless 가능성 열어두기, placeholder) | ✅ |
| Transport-agnostic 코어 구조 (Kafka/HTTP/RunPod handler 재사용) | ✅ |
| mock-ai-worker `MOCK_SPEECH_ENABLED` / `MOCK_CONVERSATION_ENABLED` 토글 | ✅ |
| docker-compose.local.yaml에 speech-worker 서비스 추가 | ✅ |
| In-process E2E smoke (실 wav + 실 ASR + adapter) | ✅ — 12 words, ~5s CPU |
| 도커 컨테이너 E2E (compose up) | ⏸ — 사용자 환경에서 확인 필요 (이 워크트리에 docker 없음) |
| RunPod Pod 이미지 빌드 + 배포 | 후속 (`Infra/Feat/runpod-deploy`) |
| L4 24GB latency 측정 (목표: < 3s for 5s utterance) | 후속 |
| Conversation worker 실제 AI 와이어링 (Whisper + LLM) | 후속 (`AI/Feat/conversation-worker`) |
