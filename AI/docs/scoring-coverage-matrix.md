# Scoring Coverage Matrix (doc ↔ enum ↔ matcher ↔ template)

## 목적

`음운변화, 조음장애 유형 정의.md`(SoT 분류체계)와 `bareun-common.taxonomy`(enum), `bareun-feedback.l1_signatures`(L1 매처), `bareun-feedback.templates`(메시지/드릴) 사이의 3축 정합성을 한 장의 표로 확인하기 위한 문서. 본 문서는 **빨간 셀(누락)**을 명시적으로 enumerate하여 (a) 이 브랜치에서 보강할 항목, (b) 후속 브랜치로 deferred할 항목을 구분한다.

축 정의:
- **Doc** — `AI/docs/음운변화, 조음장애 유형 정의.md` 에 항목으로 정의되어 있는가
- **Enum** — `AI/packages/common/src/bareun_common/taxonomy.py` 에 enum member로 있는가
- **Matcher** — 진단 파이프라인이 그 태그를 채울 수 있는가 (scoring/diagnosis.py + feedback/l1_signatures.py)
- **Msg** — `templates.py`의 `L1_MESSAGES` / `PROCESS_MESSAGES` / `GENERIC_MESSAGES`에 한국어 문구가 있는가
- **Drill** — `templates.py`의 `DRILL_BANK`에 연습 단어가 있는가

기호: ✅ 존재 · ❌ 누락 · ⏸ deferred(설계상 비활성) · — N/A

---

## 1. L1 시그니처 (Part II-C, 23종)

### Mandarin (ZH, 7)

| 시그니처 | Doc | Enum | Matcher | Msg | Drill |
|---|---|---|---|---|---|
| `ZH_LARYNGEAL_3WAY_CONFUSION` | ✅ | ✅ | ✅ ([l1_signatures.py:181-189](../packages/feedback/src/bareun_feedback/l1_signatures.py#L181-L189)) | ✅ | ✅ |
| `ZH_CODA_OBSTRUENT_LOSS` | ✅ | ✅ | ✅ ([l1_signatures.py:109-128](../packages/feedback/src/bareun_feedback/l1_signatures.py#L109-L128)) | ✅ | ✅ |
| `ZH_CODA_NASAL_CONFUSION` | ✅ | ✅ | ✅ ([l1_signatures.py:131-139](../packages/feedback/src/bareun_feedback/l1_signatures.py#L131-L139)) | ✅ | ✅ |
| `ZH_LIQUID_RETROFLEX` | ✅ | ✅ | ✅ ([l1_signatures.py:143-158](../packages/feedback/src/bareun_feedback/l1_signatures.py#L143-L158)) | ✅ | ✅ |
| `ZH_VOWEL_EO_O_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:161-168](../packages/feedback/src/bareun_feedback/l1_signatures.py#L161-L168)) | ✅ | ✅ |
| `ZH_VOWEL_EU_U_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:170-177](../packages/feedback/src/bareun_feedback/l1_signatures.py#L170-L177)) | ✅ | ✅ |
| `ZH_TONAL_INTERFERENCE` | ✅ | ✅ | ⏸ ([P2](#deferred)) | ⏸ | ⏸ |

### Japanese (JA, 8)

| 시그니처 | Doc | Enum | Matcher | Msg | Drill |
|---|---|---|---|---|---|
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | ✅ | ✅ | ✅ ([l1_signatures.py:196-202](../packages/feedback/src/bareun_feedback/l1_signatures.py#L196-L202)) | ✅ | ✅ |
| `JA_LARYNGEAL_3WAY_CONFUSION` | ✅ | ✅ | ✅ ([l1_signatures.py:262-270](../packages/feedback/src/bareun_feedback/l1_signatures.py#L262-L270)) | ✅ | ✅ |
| `JA_LIQUID_LATERAL` | ✅ | ✅ | ✅ ([l1_signatures.py:215-230](../packages/feedback/src/bareun_feedback/l1_signatures.py#L215-L230)) | ✅ | ✅ |
| `JA_SIBILANT_TENSE_CONFUSION` | ✅ | ✅ | ✅ ([l1_signatures.py:205-212](../packages/feedback/src/bareun_feedback/l1_signatures.py#L205-L212)) | ✅ | ✅ |
| `JA_VOWEL_EO_O_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:233-240](../packages/feedback/src/bareun_feedback/l1_signatures.py#L233-L240)) | ✅ | ✅ |
| `JA_VOWEL_EU_U_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:242-249](../packages/feedback/src/bareun_feedback/l1_signatures.py#L242-L249)) | ✅ | ✅ |
| `JA_GLIDE_DROP` | ✅ | ✅ | ✅ ([l1_signatures.py:252-259](../packages/feedback/src/bareun_feedback/l1_signatures.py#L252-L259)) | ✅ | ✅ |
| `JA_MORA_TIMING` | ✅ | ✅ | ⏸ ([P2](#deferred)) | ⏸ | ⏸ |

### Vietnamese (VI, 8)

| 시그니처 | Doc | Enum | Matcher | Msg | Drill |
|---|---|---|---|---|---|
| `VI_INITIAL_PLAIN_VOICED` | ✅ | ✅ | ⚠ ([l1_signatures.py:348-356](../packages/feedback/src/bareun_feedback/l1_signatures.py#L348-L356), GOP 도입 전 실 매칭 거의 0) | ✅ | ❌ |
| `VI_TENSE_CONSONANT_FAILURE` | ✅ | ✅ | ✅ ([l1_signatures.py:296-303](../packages/feedback/src/bareun_feedback/l1_signatures.py#L296-L303)) | ✅ | ✅ |
| `VI_CODA_LIQUID_LOSS` | ✅ | ✅ | ✅ ([l1_signatures.py:275-293](../packages/feedback/src/bareun_feedback/l1_signatures.py#L275-L293)) | ✅ | ✅ |
| `VI_NORTHERN_R_FRICATIVE` | ✅ | ✅ | ❌ (패턴 누락) | ✅ | ❌ |
| `VI_CODA_NASAL_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:306-323](../packages/feedback/src/bareun_feedback/l1_signatures.py#L306-L323)) | ✅ | ✅ |
| `VI_VOWEL_BACK_MERGER` | ✅ | ✅ | ✅ ([l1_signatures.py:336-343](../packages/feedback/src/bareun_feedback/l1_signatures.py#L336-L343)) | ✅ | ✅ |
| `VI_DIPHTHONG_UI_FAILURE` | ✅ | ✅ | ✅ ([l1_signatures.py:326-333](../packages/feedback/src/bareun_feedback/l1_signatures.py#L326-L333)) | ✅ | ✅ |
| `VI_TONAL_INTERFERENCE` | ✅ | ✅ | ⏸ ([P2](#deferred)) | ⏸ | ⏸ |

### L1 시그니처 갭 요약

- **Drill 누락**: `VI_INITIAL_PLAIN_VOICED`, `VI_NORTHERN_R_FRICATIVE` → 이 브랜치 보강 대상.
- **Matcher 누락**: `VI_NORTHERN_R_FRICATIVE` 패턴이 [l1_signatures.py](../packages/feedback/src/bareun_feedback/l1_signatures.py)에 정의되어 있지 않음. 어두 ㄹ → 마찰음 변환을 K-SAMPA로 식별할 수 있는 패턴(예: canon=`ll` & position=`onset` → realized∈sibilants)이 필요. **이 브랜치에서 추가**.
- **Matcher 약함**: `VI_INITIAL_PLAIN_VOICED`은 패턴은 있으나 ASR이 voiced를 plain으로 catch하는 한계 때문에 거의 발사 안 됨. GOP 기반 재판정이 후속(P1) 작업. **이 브랜치에서 변경 없음**, 매트릭스에 ⚠로만 표시.
- **Prosody 3종** (`*_TONAL_INTERFERENCE`, `JA_MORA_TIMING`): enum/문서 존재, 매처/메시지/드릴 모두 의도된 비활성. [P2 prosody 브랜치](#deferred)로 deferred.

---

## 2. Phonological Process (Part I, 14종)

| Process | Doc | Enum | Diagnosis 채움 | Msg | Drill |
|---|---|---|---|---|---|
| `CODA_NEUTRALIZATION` | ✅ | ✅ | ✅ (rule_trace) | ✅ | ❌ |
| `NASALIZATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `LATERALIZATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `PALATALIZATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `ASPIRATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `TENSIFICATION_OBSTRUENT` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `TENSIFICATION_NASAL_STEM` | ✅ | ✅ | ✅ | ✅ | ❌ |
| `TENSIFICATION_SINOKOREAN_L` | ✅ | ✅ | ✅ | ✅ | ❌ |
| `TENSIFICATION_PROSPECTIVE_L` | ✅ | ✅ | ✅ | ✅ | ❌ |
| `TENSIFICATION_COMPOUND` | ✅ | ✅ | ✅ | ✅ | ❌ |
| `H_DELETION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `RESYLLABIFICATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `CLUSTER_SIMPLIFICATION` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `N_INSERTION` | ✅ | ✅ | ✅ | ✅ | ❌ |

### Process 갭 요약

- **Msg**: 14/14 ✅
- **Drill 누락 6종**: `CODA_NEUTRALIZATION`, `TENSIFICATION_NASAL_STEM`, `TENSIFICATION_SINOKOREAN_L`, `TENSIFICATION_PROSPECTIVE_L`, `TENSIFICATION_COMPOUND`, `N_INSERTION` → 이 브랜치 보강 대상.

---

## 3. ErrorDomain × ErrorForm (Generic fallback)

`GENERIC_MESSAGES`는 L1·Process 둘 다 매칭 안 됐을 때의 폴백. 모든 조합을 채울 필요는 없지만, **사용자가 받을 가능성이 있는 조합**은 커버해야 한다.

| Domain × Form | 발생 가능성 | 현재 |
|---|---|---|
| SEGMENTAL_CONSONANT × SUBSTITUTION | 자주 (3-way 미매칭 시) | ✅ |
| SEGMENTAL_CONSONANT × OMISSION | 자주 (종성 탈락) | ✅ |
| SEGMENTAL_CONSONANT × INSERTION | 드묾 | ❌ |
| SEGMENTAL_CONSONANT × DISTORTION | DISTORTION form 활성화 후 가능 | ❌ |
| SEGMENTAL_VOWEL × SUBSTITUTION | 자주 | ✅ |
| SEGMENTAL_VOWEL × OMISSION | 드묾 | ❌ |
| SEGMENTAL_VOWEL × INSERTION | 드묾 (JA epenthesis 미매칭 시) | ❌ |
| SEGMENTAL_VOWEL × DISTORTION | DISTORTION 활성화 후 가능 | ❌ |
| SUPRASEGMENTAL_SYLLABLE_STRUCTURE × INSERTION | JA 화자 (epenthesis) | ✅ |
| PHONOLOGICAL_RULE_NONAPPLICATION × {SUB, OMI} | 규칙 미적용 | ✅ |
| PHONOLOGICAL_RULE_OVERAPPLICATION × SUBSTITUTION | 과잉 적용 | ✅ |

### Generic 갭 요약

- **DISTORTION × {Consonant, Vowel}** 폴백 누락. `bareun-scoring`이 DISTORTION ErrorForm을 채우는데 generic 메시지가 없으면 [builder.py:144](../packages/feedback/src/bareun_feedback/builder.py#L144)의 `GENERIC_MESSAGES.get(...)`이 `None`을 반환하고 → 메시지가 생략됨. **이 브랜치 보강 대상**.
- 그 외 빈 조합은 매처/시그니처가 잘 잡고 있으므로 폴백이 굳이 필요 없음 → 의도된 ❌로 둠.

---

## 4. UtteranceType + ReadingPerformanceError (Part 0)

| 항목 | Doc | Enum | 진단 | 비고 |
|---|---|---|---|---|
| `UtteranceType.VALID_ATTEMPT` | ✅ | ✅ | ✅ (default) | |
| `UtteranceType.READING_PERFORMANCE` | ✅ | ✅ | ✅ ([reading_performance.py:74-169](../packages/scoring/src/bareun_scoring/reading_performance.py#L74-L169)) | |
| `ReadingPerformanceError.FILLER` | ✅ | ✅ | ✅ | |
| `INSERTION_LEXICAL` | ✅ | ✅ | ✅ | |
| `OMISSION_LEXICAL` | ✅ | ✅ | ✅ | |
| `SUBSTITUTION_LEXICAL` | ✅ | ✅ | ✅ | |
| `RESTART` | ✅ | ✅ | ✅ | |
| `MUMBLING` | ✅ | ✅ | ✅ | |

**Note**: `READING_PERFORMANCE` 발화는 사용자-피드백 경로에서는 메시지 후보가 아니다 (pronunciation 분석을 건너뛰기 때문). 사용자에게 "다시 또박또박 읽어 주세요" 같은 reading-gate 전용 메시지가 BE 응답에 노출되는지는 별도 [be-ai-contract.md](be-ai-contract.md) 결정 사항.

---

## 5. Subdomain 태그 (ConsonantSubdomain / VowelSubdomain / OmissionPosition / InsertionKind)

| 태그 | Doc | Enum | 채워지나? | 비고 |
|---|---|---|---|---|
| `ConsonantSubdomain.LARYNGEAL_3WAY` | ✅ | ✅ | ❌ | scoring/diagnosis.py가 현재 None으로만 둠 — P3 deferred |
| `ConsonantSubdomain.LIQUID_VARIANT` | ✅ | ✅ | ❌ | 동상 |
| `ConsonantSubdomain.CODA_RELEASE` | ✅ | ✅ | ❌ | 동상 |
| `ConsonantSubdomain.SIBILANT` | ✅ | ✅ | ❌ | 동상 |
| `VowelSubdomain.MONOPHTHONG/DIPHTHONG_GLIDE/VOWEL_QUALITY` | ✅ | ✅ | ❌ | 동상 |
| `OmissionPosition.*` | ✅ | ✅ | ❌ | P3에 통합 |
| `InsertionKind.*` | ✅ | ✅ | ❌ | P3에 통합 |

**결정**: 이 브랜치에서는 subdomain 자체를 활성화하지 않는다. L1 시그니처가 이미 더 구체적인 식별(예: `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE`)을 제공하므로 사용자 피드백 품질에는 단기적 영향 없음. P3에서 LARYNGEAL_3WAY_DISTORTION / VOWEL_FORMANT_SHIFT 세분화와 함께 활성화.

---

## 6. 이 브랜치에서의 보강 계획 (Step 2 작업 항목)

### Templates.py 보강

**Drill 추가 8건**:
1. `L1Signature.VI_INITIAL_PLAIN_VOICED` — ex) "가다", "다리", "바다", "지구"
2. `L1Signature.VI_NORTHERN_R_FRICATIVE` — ex) "라디오", "리본", "로마", "노래"
3. `PhonologicalProcess.CODA_NEUTRALIZATION` — ex) "옷", "잎", "꽃", "밭"
4. `PhonologicalProcess.TENSIFICATION_NASAL_STEM` — ex) "신다·신따", "안고·안꼬", "감다·감따"
5. `PhonologicalProcess.TENSIFICATION_SINOKOREAN_L` — ex) "갈등", "발달", "일자리"
6. `PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L` — ex) "할 것", "갈 곳", "올 사람"
7. `PhonologicalProcess.TENSIFICATION_COMPOUND` — ex) "콧등", "촛불", "햇살"
8. `PhonologicalProcess.N_INSERTION` — ex) "솜이불", "한여름", "꽃잎"

**Generic 메시지 추가 2건** (DISTORTION 폴백):
- `(SEGMENTAL_CONSONANT, DISTORTION)` — "{syllable}의 [{canonical}] 소리가 흐릿하거나 다르게 들렸어요. 입 모양과 혀 위치를 다시 확인해 보세요."
- `(SEGMENTAL_VOWEL, DISTORTION)` — "{syllable}의 [{canonical}] 모음이 흐릿하거나 다르게 들렸어요. 입 모양을 또렷이 잡아 보세요."

### l1_signatures.py 보강

**Matcher 추가 1건**:
- `VI_NORTHERN_R_FRICATIVE` 패턴: `form=SUBSTITUTION, canon_in={"ll"}, realized_in=SIBILANTS, position_in={"onset"}` (specificity=5, `VI_CODA_LIQUID_LOSS`보다 더 구체적이지만 onset 한정이라 충돌 없음).

---

## 7. <a id="deferred"></a>이 브랜치 밖으로 deferred한 항목

| 항목 | 후속 브랜치 |
|---|---|
| Prosody 3종 (`*_TONAL_INTERFERENCE`, `JA_MORA_TIMING`) 매처/메시지/드릴 활성화 | `AI/Feat/prosody` (P2) — F0/duration feature 모듈 필요 |
| `VI_INITIAL_PLAIN_VOICED` GOP 기반 매처 강화 | P1 / P2 — GOP voiced-detection 도입 시 |
| Subdomain 태그(LARYNGEAL_3WAY / VOWEL_QUALITY 등) 채우기 | P3 (`AI/Feat/distortion-subdomain`) — formant 추출 + 자음 3원 구분 |
| VI/ZH/JA 학습자 데이터로 임계값 재튜닝 | P1 (`AI/Feat/learner-audit`) — 라벨링 후 grid search |

---

## 8. <a id="audit-appendix"></a>Audit 부록 (Step 4 결과 — 데이터 도착 후 갱신)

### 8.1 Zeroth 영어권 화자 3명 baseline (실행 완료, 2026-05-12)

- 대상: LucasJo / MichaelChoi / SonSamuel (Zeroth Korean train_data_01, 총 1,097 utts)
- 샘플: 200 utts, `--seed 42`
- 체크포인트: `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` (Stage 3 balanced, test PER 7.07% w/ Stage 7 LM)
- 산출물: [outputs/audit/foreign_english_baseline_summary.txt](../outputs/audit/foreign_english_baseline_summary.txt) · subset manifest: [outputs/audit/foreign_subset.jsonl](../outputs/audit/foreign_subset.jsonl)

**Surface policy별 user-facing 메시지 비율 (200 샘플 기준)**:

| surface_policy | utts with ≥1 surfaced message | 총 메시지 |
|---|---|---|
| `all` | 24/200 (12.0%) | 36 |
| `l1_plus_process` | 21/200 (10.5%) | 29 |
| `l1_only` (production default) | **0/200 (0.0%)** | 0 |

**Gate 거동**:
- alignment-guard skipped: 0/200
- reading-perf gated: 0/200 (gate 미로딩, `--reading-gate` 생략)
- raw 음소 오류 발화: 24/200 (12.0%) — ASR-vs-G2P noise floor (Stage 3 test PER 7.07%와 일관)
- raw 오류/utt 평균: 0.21
- L1 시그니처 매칭: 0/200 — **기대된 결과** (영어 L1은 VI/ZH/JA 매처 외부)

**해석**:
1. **`l1_only` 기본 정책이 영어권 화자에게도 0% FP** — 보수적 정책이 의도대로 동작. 비활성 L1 화자에게 불필요한 피드백이 노출되지 않음을 확인.
2. 12% raw 오류율은 학습된 모델 기반 ASR + 자동 G2P 사이의 잡음 바닥선. PER 7% 모델이 utterance-level로는 12% 정도 이상 발화에 ≥1 오류를 남긴다는 점이 학습자 audit 임계값 설정에 baseline으로 사용 가능.
3. `l1_plus_process` 모드의 10.5%는 raw 오류율(12%)과 거의 동일 — process-only 시그널이 ASR 잡음을 그대로 surface한다는 뜻. 이게 production default가 `l1_only`인 이유의 정량적 근거.
4. **VI/ZH/JA 매처 recall 검증은 불가** — 영어 L1이라 매처가 점화될 일이 없음. 진짜 학습자-cohort audit은 AIHub 505 도착 후 §8.2에서 진행.

**재현 명령**: [foreign_english_baseline_summary.txt](../outputs/audit/foreign_english_baseline_summary.txt) 하단 reproduce 블록 참조.

### 8.2 AIHub 505 학습자 audit (데이터 도착 후)

- 대상: VI/ZH/JA L1별 subset (각 100~200 utt 선별)
- 가설 검증:
  - VI 화자 → `VI_CODA_LIQUID_LOSS` 매칭 빈도 ≫ ZH/JA baseline
  - ZH 화자 → `ZH_LARYNGEAL_3WAY_CONFUSION` 빈도 ≫
  - JA 화자 → `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` 빈도 ≫
- 산출물: `AI/outputs/audit/aihub505_{vi,zh,ja}.jsonl` + 분포 요약 표
- **현재 상태**: 데이터 다운로드 진행 중. 도착 시 본 절 채움 또는 별도 후속 브랜치로 분리.
