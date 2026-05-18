# ZH / JA L1 Matcher — Cycle 4 결과

생성일: 2026-05-19
전작:
- 패턴 분석: [zh-ja-matcher-recall-full.md](zh-ja-matcher-recall-full.md) (n=500 full sweep)
- cycle 3 보강: [zh-ja-matcher-cycle3-result.md](zh-ja-matcher-cycle3-result.md)
오프라인 replay 입력: `outputs/{zh,ja}-matcher-recall-full/results_seed42_n500.jsonl` (cycle-3 매처 결과)

| 측면 | 값 |
|---|---|
| 데이터 | `manifest_speech.v3.jsonl` (ZH 47,288 / JA 28,156 utt 풀, dur 3–10s 필터 후) |
| 매처 변경 | cycle 3 → cycle 4 (ZH +1 / JA +2 시그니처) |
| 회귀 입력 | n=500 캐시된 raw_errors (재-`attach_l1_signatures` 호출, offline replay) |
| Device | CPU (replay only, GPU 없음) |
| Cache reuse | 100% (n=500 캐시 그대로) |
| 매처 추가 비용 | 0 ASR call |

---

## 1. Top-line — cycle 3 → cycle 4 utt recall

n=500 stratified sample (proficiency × topik_level), seed=42.

| cohort | n | any_error % | **BEFORE (cycle 3)** any_l1_sig % | **AFTER (cycle 4)** any_l1_sig % | delta | gap BEFORE | gap AFTER |
|---|---:|---:|---:|---:|---:|---:|---:|
| **ZH** | 500 | 78.4 | 71.2 | **72.4** | **+1.2 pp** | 7.2 pp | **6.0 pp** |
| **JA** | 500 | 84.6 | 78.0 | **79.0** | **+1.0 pp** | 6.6 pp | **5.6 pp** |
| **VI** (regression check) | 500 | 85.2 | 79.0 | **79.0** | 0.0 pp | 6.2 pp | 6.2 pp |

> "BEFORE" = cycle 3 매처(캐시된 `enriched_errors`의 `l1_sig`). "AFTER" = cycle 4 매처로 raw_errors에서 재-attach 한 결과.
> VI는 cycle 4 매처가 모두 L1∈{ZH,JA} 필터링이라 무변동 — 회귀 영향 0.

신규 매처 error-level 추가 점화:
- ZH: +78 error tags (raw_errors의 `l1_sig=None` → cycle-4 시그니처 attach)
- JA: +83 error tags

utt-level recall 증가가 error-level보다 작은 이유: 신규 매처가 점화한 utt 중 다수가 **이미 cycle-3 시그니처로 잡힌 utt**이기 때문 (한 utt 안에 여러 다른 오류). cycle 4의 효과는 utt를 "신규로 잡기" 보다 "기존 utt의 오류 라벨링 정확도 향상".

---

## 2. 신규/확장 매처 명세

### A. `ZH_GLIDE_DROP` (신설)

```
canon_in     = DIPHTHONGS    # ya/yv/yo/yu/wa/we/wi/wv/xi/ye
realized_in  = MONOPHTHONGS  # aa/ee/ii/oo/uu/vv/xx
form         = SUBSTITUTION
specificity  = 4
```

- **빈도**: n=500 ZH cohort 미커버 78건 / 71 utt.
- **Top pairs** (전체 78건 분포):
  - `wv → vv`: 10
  - `yv → vv`: 8
  - `wa → aa`: 7
  - `ya → aa`, `yv → ee`, `yv → aa`: 각 6
  - `yo → aa`: 5
- **JA_GLIDE_DROP** (specificity=4)과 패턴 동형이지만 L1 필터링이 `match_l1_signature` 진입점에서 처리되므로 충돌 없음.
- **충돌 검증**: `test_zh_glide_drop_does_not_fire_for_ja` (L1=JA로 호출 시 JA_GLIDE_DROP 우선).

### B. `JA_CODA_NASAL_FRONTING` (신설)

```
canon_in     = {nn}
realized_in  = {ng}
position_in  = {coda}
form         = SUBSTITUTION
specificity  = 6     # JA_CODA_NASAL_TO_N(5) 보다 높여 우선
```

- **빈도**: n=500 JA cohort 미커버 49건 / 47 utt (모두 `nn→ng` coda).
- 일본어 ん의 자유로운 동화(/p,b/ 앞에서 [m], /k,g/ 앞에서 [ŋ] 등)가 한국어 받침 ㄴ에서도 발생해, 청자에게는 받침 ㄴ이 ㅇ으로 들리는 양상.
- **JA_CODA_NASAL_TO_N** (canon∈{mm, ng}, realized=nn, specificity=5)와는 canon 집합이 분리(nn vs mm/ng)되어 실제 충돌 없음. specificity=6은 의도된 우선순위 명시.
- **충돌 검증**: `test_ja_coda_nasal_fronting_does_not_collide_with_to_n` (ng→nn 케이스는 여전히 TO_N으로).

### C. `JA_VOWEL_FRONT_MERGER` (신설)

```
canon_in     = {xx, uu}
realized_in  = {ii}
form         = SUBSTITUTION
specificity  = 4
```

- **빈도**: n=500 JA cohort 미커버 34건 / 33 utt (xx→ii 14건 + uu→ii 20건).
- 일본어에 한국어 ㅡ에 1:1 대응 결핍 + 일본어 ㅜ가 한국어 ㅜ와 미세히 다른 中設 [ɯ]이므로 학습자가 모호한 모음을 한국어의 전설 고모음 ㅣ로 평탄화.
- **JA_VOWEL_EU_U_MERGER** (canon∈{xx,uu}, realized∈{xx,uu}, specificity=4)와 canon 집합이 겹치지만 realized 집합이 분리({ii} ∩ {xx,uu} = ∅) — 충돌 없음.
- **JA_GLIDE_DROP** (canon∈DIPHTHONGS)과는 canon 분리.
- **충돌 검증**: `test_ja_vowel_front_merger_no_overlap_with_eu_u` (uu→xx 케이스는 여전히 EU_U_MERGER로).

### D. JA_UU_II 결정 — `JA_VOWEL_FRONT_MERGER` 신설로 흡수

cycle 직전 보고서 §8의 후보:
- **JA_VOWEL_EU_I_MERGER** (xx→ii): n=500에서 14건
- **JA_UU_II** (uu→ii): n=500에서 20건

두 패턴은 모두 "일본어 모호 모음의 한국어 전설 고모음 ㅣ로 평탄화"라는 동일 음운 현상의 표면 변이체. **별도 시그니처 2개로 분리하면 학습자 입장에서 동일한 메시지가 두 라벨로 노출**되어 혼란을 유발.

대신 **`JA_VOWEL_FRONT_MERGER` 단일 시그니처에 canon={xx, uu}, realized={ii}로 통합**. 메시지/드릴도 "ㅡ·ㅜ vs ㅣ — 입 좌우로 펴지 마세요"로 둘 다 커버.

대안으로 검토한 "JA_VOWEL_EU_U_MERGER 확장에 realized={ii} 추가"는 기각 — EU_U_MERGER는 이미 ㅡ↔ㅜ 양방향이라 의미적으로 "후/중설 모음 사이의 상호 혼동"인데, ii는 전설 모음이라 별 음운 현상이라 분리하는 것이 라벨 명확성에 유리.

---

## 3. Specificity 충돌 분석 표

| (canon, realized) | 매처 1 | 매처 2 | 우선 매처 |
|---|---|---|---|
| ZH ya→aa | (none before cycle 4) | ZH_GLIDE_DROP (4) | **ZH_GLIDE_DROP** ✓ |
| ZH wv→vv | (none before) | ZH_GLIDE_DROP (4) | **ZH_GLIDE_DROP** ✓ |
| ZH wi→ii (만일 ZH 학습자로 발화하면) | (none) | ZH_GLIDE_DROP (4) | **ZH_GLIDE_DROP** ✓ |
| JA ya→aa | JA_GLIDE_DROP (4) | (ZH_GLIDE_DROP은 L1 필터링 차단) | **JA_GLIDE_DROP** ✓ |
| JA coda nn→ng | (none before cycle 4) | JA_CODA_NASAL_FRONTING (6) | **JA_CODA_NASAL_FRONTING** ✓ |
| JA coda ng→nn | JA_CODA_NASAL_TO_N (5) | (FRONTING canon=nn이라 매칭 X) | **JA_CODA_NASAL_TO_N** ✓ |
| JA coda mm→nn | JA_CODA_NASAL_TO_N (5) | (FRONTING canon=nn이라 매칭 X) | **JA_CODA_NASAL_TO_N** ✓ |
| JA xx→ii | (none before) | JA_VOWEL_FRONT_MERGER (4) | **JA_VOWEL_FRONT_MERGER** ✓ |
| JA uu→ii | (none before) | JA_VOWEL_FRONT_MERGER (4) | **JA_VOWEL_FRONT_MERGER** ✓ |
| JA uu→xx | JA_VOWEL_EU_U_MERGER (4) | (FRONT_MERGER realized=ii만) | **JA_VOWEL_EU_U_MERGER** ✓ |
| JA xx→uu | JA_VOWEL_EU_U_MERGER (4) | (FRONT_MERGER realized=ii만) | **JA_VOWEL_EU_U_MERGER** ✓ |

자동 검사: 신규 매처 단독 점화 + 기존 매처와의 분리 확인하는 unit test 9건 추가 (`test_zh_glide_drop_*`, `test_ja_coda_nasal_fronting_*`, `test_ja_vowel_front_merger_*`).

---

## 4. 신규 매처 점화 분포 (n=500 offline replay)

### 4.1 ZH

| 시그니처 | BEFORE | AFTER | Δ |
|---|---:|---:|---:|
| `ZH_LIQUID_RETROFLEX` | 123 | 123 | 0 |
| `ZH_ONSET_LARYNGEAL_OVERSHOOT` | 112 | 112 | 0 |
| `ZH_CODA_NASAL_CONFUSION` | 104 | 104 | 0 |
| `ZH_VOWEL_EO_O_MERGER` | 102 | 102 | 0 |
| `ZH_FINAL_STOP_RELEASE` | 95 | 95 | 0 |
| `ZH_GLIDE_DROP` | 0 | **71** | **+71 (NEW)** |
| `ZH_LARYNGEAL_3WAY_CONFUSION` | 66 | 66 | 0 |
| `ZH_LIQUID_NASAL_CONFUSION` | 49 | 49 | 0 |
| `ZH_CODA_OBSTRUENT_LOSS` | 48 | 48 | 0 |
| `ZH_VOWEL_HEIGHT_MERGER` | 43 | 43 | 0 |
| `ZH_CODA_NASAL_MERGE_N_NG` | 35 | 35 | 0 |
| `ZH_ASPIRATION_DEFICIT` | 28 | 28 | 0 |
| `ZH_VOWEL_EO_EU_CONFUSION` | 21 | 21 | 0 |
| `ZH_VOWEL_EU_U_MERGER` | 12 | 12 | 0 |

### 4.2 JA

| 시그니처 | BEFORE | AFTER | Δ |
|---|---:|---:|---:|
| `JA_LARYNGEAL_3WAY_CONFUSION` | 157 | 157 | 0 |
| `JA_VOWEL_EO_O_MERGER` | 151 | 151 | 0 |
| `JA_LIQUID_LATERAL` | 113 | 113 | 0 |
| `JA_CODA_NASAL_TO_N` | 105 | 105 | 0 |
| `JA_CODA_NASAL_OMISSION` | 94 | 94 | 0 |
| `JA_GLIDE_DROP` | 82 | 82 | 0 |
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | 56 | 56 | 0 |
| `JA_HEAVY_ASPIRATION` | 56 | 56 | 0 |
| `JA_VOWEL_EU_U_MERGER` | 55 | 55 | 0 |
| `JA_CODA_NASAL_FRONTING` | 0 | **47** | **+47 (NEW)** |
| `JA_TENSE_AS_PLAIN` | 40 | 40 | 0 |
| `JA_VOWEL_FRONT_MERGER` | 0 | **33** | **+33 (NEW)** |
| `JA_INITIAL_PLAIN_VOICING` | 28 | 28 | 0 |
| `JA_SIBILANT_TENSE_CONFUSION` | 19 | 19 | 0 |
| `JA_VOWEL_WI_MERGER` | 2 | 2 | 0 |

**관찰**: 기존 시그니처는 모두 무변동 — cycle 4 신규 매처가 캐치하는 케이스가 cycle-3 매처가 잡지 못한 오류였음을 확인. **충돌 0건**.

---

## 5. Proficiency × TOPIK-level 별 cycle 4 효과

### 5.1 ZH

**Proficiency:**

| Proficiency | n | BEFORE | AFTER | Δpp |
|---|---:|---:|---:|---:|
| Beginner | 112 | 80.4% | 82.1% | +1.8 |
| Intermediate | 133 | 71.4% | 72.9% | +1.5 |
| Advance | 189 | 71.4% | 71.4% | 0.0 |
| **Fluent** | 66 | 54.5% | **57.6%** | **+3.0** |

**TOPIK level:**

| TOPIK | n | BEFORE | AFTER | Δpp |
|---|---:|---:|---:|---:|
| TOPIK3 | 25 | 80.0% | **84.0%** | +4.0 |
| TOPIK5 | 73 | 67.1% | 68.5% | +1.4 |
| TOPIK6 | 214 | 63.1% | 64.5% | +1.4 |
| unscored | 112 | 81.2% | 82.1% | +0.9 |

### 5.2 JA

**Proficiency:**

| Proficiency | n | BEFORE | AFTER | Δpp |
|---|---:|---:|---:|---:|
| Beginner | 236 | 80.9% | 81.4% | +0.4 |
| Intermediate | 121 | 78.5% | 79.3% | +0.8 |
| Advance | 125 | 75.2% | 76.8% | +1.6 |
| **Fluent** | 18 | 55.6% | **61.1%** | **+5.6** |

**TOPIK level:**

| TOPIK | n | BEFORE | AFTER | Δpp |
|---|---:|---:|---:|---:|
| TOPIK3 | 33 | 78.8% | 81.8% | +3.0 |
| TOPIK5 | 46 | 71.7% | 73.9% | +2.2 |
| **TOPIK6** | 103 | 72.8% | **75.7%** | **+2.9** |

**해석**: cycle 3 보고서 §4에서 식별한 "Fluent / TOPIK6 학습자에서 매처 recall 낮은 문제"에 직접 대응 가능. ZH Fluent +3.0pp, JA Fluent +5.6pp, JA TOPIK6 +2.9pp — 고급 학습자의 희소 패턴(글라이드 드롭, 비음 후설화, 모음 전설 평탄화)이 정확히 cycle 4가 잡으려던 영역.

---

## 6. Test 결과

```
$ uv run pytest packages/feedback packages/common packages/scoring packages/g2p packages/asr -q
498 passed, 2 skipped in 6.89s
```

cycle 3 480 passing → cycle 4 추가 후 498 passing (+18). 신규 testcase 분포:
- `test_l1_signatures.py` cycle-4 testcase 9건 추가:
  - ZH_GLIDE_DROP 단독 점화 (ya→aa, wv→vv) 2건
  - L1 필터링 검증 (ZH 패턴이 JA cohort에서 미점화) 1건
  - JA_CODA_NASAL_FRONTING 단독 점화 + onset 미점화 + TO_N 충돌 분리 3건
  - JA_VOWEL_FRONT_MERGER 단독 점화 (xx→ii, uu→ii) + EU_U_MERGER 분리 3건
- `test_l1_coverage.py` FIXTURES 3건 추가 (ZH_GLIDE_DROP, JA_CODA_NASAL_FRONTING, JA_VOWEL_FRONT_MERGER)
- `test_l1_coverage.py` 자동 testcase × 3 fixture × 2 (matcher_fires + reaches_message) = 6 추가 모두 통과
- `test_taxonomy.py::test_l1_signature_counts_per_l1`: ZH 14→15, JA 14→16으로 갱신

---

## 7. L1 sync lint 결과

```
$ uv run python scripts/check_l1_label_sync.py
Active enum 멤버: 46 개 (화이트리스트 3 개 제외 → 검사 대상 43 개)

l1_signatures.py                            -        -     43
templates.py                                -        -     43
labels.py (speech-worker)                   -        -     43
weaknesses.py (conv-worker)                 -        -     43
L1SignatureLabels.kt                        -        -     43

모든 파일이 완전히 동기화돼 있습니다. (exit 0)
```

6곳 모두 동기화. exit 0.

---

## 8. Articulation 가이드 동기화

`FE/bareunbaleum/features/articulation/data/phoneme-guides.ts`에 cycle 4 가이드 3건 추가:

1. **ZH_GLIDE_DROP** (priority="common")
   - title: "ㅑ/ㅛ/ㅠ/ㅘ — 활음 잃지 마세요"
   - 핵심: 활음은 본모음 앞에 짧은 ㅣ/ㅗ/ㅜ가 끼는 음. 빠뜨리면 다른 단어가 됨 (야구 vs 아구).
2. **JA_CODA_NASAL_FRONTING** (priority="common")
   - title: "받침 ㄴ vs ㅇ — 혀끝 vs 혀뿌리"
   - 핵심: ㄴ은 혀끝을 잇몸에 분명히 댐, ㅇ은 혀뿌리만 입천장 뒤쪽에.
3. **JA_VOWEL_FRONT_MERGER** (priority="common")
   - title: "ㅡ·ㅜ vs ㅣ — 입 좌우로 펴지 마세요"
   - 핵심: ㅡ/ㅜ는 입꼬리가 거의 안 펴진다, ㅣ는 활짝 미소 짓는 입.

cycle 3 가이드 작성 패턴 (입 모양 / 혀 위치 / 핵심 팁 / 흔한 실수 / 연습 큐 5필드) 따라 음성학 정확성 유지.

---

## 9. 남은 gap — cycle 5 후보

n=500 미커버 분석 (cycle 4 적용 후 잔여 SUBSTITUTION 패턴):

### ZH (gap 6.0pp)

후보 (utt 빈도 추정):

| 패턴 | 빈도 (n=500 untagged) | 가능 시그니처 |
|---|---:|---|
| `SUB` `oo→vv` nucleus | 88 | 이미 ZH_VOWEL_EO_O_MERGER가 흡수. n=500 utt 22.4% 점화 — 정상 |
| `SUB` `xx→aa` nucleus | 24 | ZH_VOWEL_BACK_MERGER (VI 평행) 후보 |
| `SUB` `xx→ii` nucleus | 16 | ZH_VOWEL_FRONT_MERGER ZH판 후보 — 중국어 普通话에 ㅡ가 없어 ㅣ로 평탄화 가능 |
| `SUB` `ee→vv` nucleus | 16 | 전설 모음 후설화 — 중국어 [ɤ] (ㄜ)와 ㅓ 사이 혼동 |
| `SUB` `ee→aa` | 14 | 모음 질 혼동 — ZH_VOWEL_QUALITY_LAX (VI 평행) 후보 |
| `OMI` `xx`(ㅡ) nucleus | 65+33=98 | ㅡ 탈락 — `ZH_VOWEL_EU_OMISSION` 후보 (cycle 3 §7 미처방 항목) |
| `OMI` `hh` onset | 40 | /h/ 탈락 — 음운 규칙으로도 발생하므로 rule-trace 필터 검토 필요 |
| `OMI` `s0` onset | 45 | /s/ 탈락 — 음절 구조 / RESYLLABIFICATION 연관 가능성 |

### JA (gap 5.6pp)

| 패턴 | 빈도 (n=500 untagged) | 가능 시그니처 |
|---|---:|---|
| `SUB` `oo→vv` nucleus | 150 | 이미 JA_VOWEL_EO_O_MERGER가 흡수. n=500 utt 30.2% 점화 — 정상 |
| `SUB` `nn→mm` coda | 25 | JA_CODA_NASAL_TO_N의 또 다른 반대 방향 (nn→mm). 별도 시그니처 또는 TO_N에 양방향 추가 |
| `SUB` `vv→aa` nucleus | 24 | JA_VOWEL_QUALITY_LAX (모음 질 혼동) 또는 JA_VOWEL_BACK_MERGER 후보 |
| `SUB` `mm→nn` onset | 18 | onset nasal 혼동 — JA_NASAL_ONSET_CONFUSION 후보 |
| `SUB` `ii→ee` nucleus | 16 | 전설 모음 높이 혼동 — JA_VOWEL_FRONT_HEIGHT_MERGER 후보 |
| `SUB` `aa→ii` nucleus | 14 | 모음 음질 다양화 — 학습자 발화 잡음 가능 |
| `OMI` `xx`(ㅡ) nucleus | 69 | ZH와 동일한 ㅡ 탈락 — 별도 시그니처 |
| `OMI` `hh` onset | 64 | /h/ 탈락 |

### 우선순위 권고

1. **ZH_VOWEL_EU_OMISSION** (ㅡ 탈락, n=500 98건) — 가장 큰 단일 미커버. PHONOLOGICAL_RULE_NONAPPLICATION 도메인이 65건이라 음운 규칙 우선 검토 필요.
2. **ZH_VOWEL_FRONT_MERGER** (xx→ii, 16건) — JA_VOWEL_FRONT_MERGER의 ZH 평행. 표본은 작지만 패턴 명확.
3. **JA_NASAL_CONFUSION 확장** — nn↔mm coda (25건) 흡수 위해 JA_CODA_NASAL_TO_N 양방향 또는 별도 시그니처. (가설: 일본어 ん의 자유 동화).

---

## 10. 산출물

| 파일 | 설명 |
|---|---|
| `AI/outputs/zh-matcher-recall-full/cycle4_replay_seed42_n500.jsonl` | ZH 500 utt × cycle-4 매처 replay (id + before/after l1_sig 리스트) |
| `AI/outputs/ja-matcher-recall-full/cycle4_replay_seed42_n500.jsonl` | JA 500 utt × cycle-4 매처 replay |
| `AI/docs/zh-ja-matcher-cycle4-result.md` | 이 문서 |
| `AI/docs/scoring-coverage-matrix.md` | cycle-4 시그니처 3개 표 갱신 |
| `FE/bareunbaleum/features/articulation/data/phoneme-guides.ts` | cycle-4 가이드 3장 추가 |

---

## 11. 제약 준수 체크

- [x] AI/packages/scoring 변경 없음 (taxonomy.py + l1_signatures.py + templates.py + tests만)
- [x] 임계값 변경 없음
- [x] CPU offline replay (GPU job 없음, ASR forward 0회)
- [x] `*_TONAL_INTERFERENCE`, `JA_MORA_TIMING` 비활성 P2 시그니처 손대지 않음 — `INTENTIONAL_INACTIVE` 화이트리스트 유지
- [x] 6곳 라벨 동기화 — L1 sync lint exit 0 (43 entries × 5 files)
- [x] 회귀: 480 → 498 passing (+18 신규 testcase, 모두 통과)
- [x] 커밋 없음
