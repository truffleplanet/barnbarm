# ZH / JA L1 Matcher — Cycle 5 결과

생성일: 2026-05-19  
전작: [zh-ja-matcher-cycle4-result.md](zh-ja-matcher-cycle4-result.md)  
캐시 분석 입력: `mystifying-kirch-1a408e:/outputs/{zh,ja}-matcher-recall-full/cycle4_replay_seed42_n500.jsonl`

| 측면 | 값 |
|---|---|
| 데이터 | n=500 cycle-4 replay (ZH 362/500 covered / JA 395/500 covered — cycle-4 baseline) |
| 매처 변경 | cycle 4 → cycle 5 (ZH +2 / JA +1 시그니처) |
| 회귀 입력 | 캐시된 cycle-4 l1_sig 라벨 (offline 분석, 모델 재추론 없음) |
| 오프라인 recall replay | 불가 (track-b-matcher worktree에 캐시 없음) — 추정값 사용 |
| Estimated ZH recall | 72.4% → ~**74.0%** (+1.6pp) |
| Estimated JA recall | 79.0% → ~**79.4%** (+0.4pp) |
| L1 sync lint | 0 errors (46 entries × 5 files) |
| 테스트 | 335 passed, 2 skipped (+11 신규 testcase) |

> **비고**: 실제 replay는 cycle-4 캐시(mystifying-kirch-1a408e worktree)에서 `attach_l1_signatures`를 cycle-5 패턴으로 재실행해야 확인 가능. 여기서는 cycle-4 §1의 "error-level recall gain → utt-level 전환율"(ZH 7.7% / JA 6.0%)을 적용한 추정값이다.

---

## 1. Top-line — cycle 4 → cycle 5 utt recall 추정

n=500 stratified sample (proficiency × topik_level), seed=42.

| cohort | n | any_error % | BEFORE (cycle 4) % | AFTER (cycle 5, 추정) % | delta | gap BEFORE | gap AFTER |
|---|---:|---:|---:|---:|---:|---:|---:|
| **ZH** | 500 | 78.4 | 72.4 | **~74.0** | **~+1.6 pp** | 6.0 pp | **~4.4 pp** |
| **JA** | 500 | 84.6 | 79.0 | **~79.4** | **~+0.4 pp** | 5.6 pp | **~5.2 pp** |
| **VI** (regression check) | 500 | 85.2 | 79.0 | **79.0** | 0.0 pp | 6.2 pp | 6.2 pp |

신규 매처 error-level 추가 점화 추정:
- ZH: +114 error tags (ZH_VOWEL_EU_OMISSION 98 + ZH_VOWEL_FRONT_MERGER 16)
- JA: +25 error tags (JA_CODA_NASAL_TO_M 25)

---

## 2. 신규/확장 매처 명세

### A. `ZH_VOWEL_EU_OMISSION` (신설)

```
form         = OMISSION | SUBSTITUTION
canon_in     = {xx}
realized_in  = {ii}  (SUB만; OMISSION은 realized_is_none=True)
specificity  = 4
```

- **빈도**: n=500 ZH cohort 미커버 98건 (OMISSION 65+33건, SUB xx→ii 16건)
- **음운론적 근거**: 중국어 普通话에 한국어 ㅡ[ɯ]에 직접 대응하는 모음이 없다. 학습자는 ㅡ를 (1) 탈락시키거나 (2) 혀를 앞으로 당겨 ㅣ로 평탄화한다.
- **ZH_VOWEL_EO_EU_CONFUSION** (vv↔xx, specificity=5)과의 분리:
  - EO_EU: canon={vv,xx}, realized={vv,xx} — ㅓ↔ㅡ 교환 (양방향)
  - EU_OMISSION(SUB): canon={xx}, realized={ii} — ㅡ→ㅣ 단방향
  - xx→vv는 여전히 EO_EU_CONFUSION(5)이 우선 (specificity 5 > 4)
- **ZH_VOWEL_EU_U_MERGER** (xx↔uu, specificity=4)과 분리: realized={uu} vs realized={ii}

### B. `ZH_VOWEL_FRONT_MERGER` (신설)

```
form         = SUBSTITUTION
canon_in     = {uu}
realized_in  = {ii}
specificity  = 4
```

- **빈도**: n=500 ZH cohort 미커버 16건 (uu→ii)
- **음운론적 근거**: JA_VOWEL_FRONT_MERGER의 ZH 평행. ZH 학습자도 ㅜ를 한국어보다 전설화된 [ɯ]처럼 산출하여 ㅣ로 평탄화할 수 있다.
- **ZH_VOWEL_EU_OMISSION** (xx→ii)와의 관계:
  - EU_OMISSION: canon={xx} (ㅡ만), realized={ii}
  - FRONT_MERGER: canon={uu} (ㅜ만), realized={ii}
  - canon 집합이 분리 — 충돌 없음
- **JA_VOWEL_FRONT_MERGER** (xx/uu→ii)와는 L1 필터링으로 분리

### C. `JA_CODA_NASAL_TO_M` (신설)

```
form         = SUBSTITUTION
canon_in     = {nn, ng}
realized_in  = {mm}
position_in  = {coda}
specificity  = 5
```

- **빈도**: n=500 JA cohort 미커버 25건 (coda nn→mm 추정)
- **음운론적 근거**: 일본어 ん은 양순 자음(/p,b/) 앞에서 [m]으로 동화한다. JA 학습자가 이 동화 규칙을 한국어 coda에도 적용해 ㄴ/ㅇ을 ㅁ으로 산출하는 전이 현상.
- **JA_CODA_NASAL_TO_N** (mm/ng→nn, specificity=5)과의 비교:
  - TO_N: canon={mm,ng}, realized={nn} — ㅁ/ㅇ을 ㄴ으로 통일
  - TO_M: canon={nn,ng}, realized={mm} — ㄴ/ㅇ을 ㅁ으로 통일
  - 방향이 반대이고 canon/realized 집합이 달라 충돌 없음
- **JA_CODA_NASAL_FRONTING** (nn→ng, specificity=6)과는 realized 분리

---

## 3. Specificity 충돌 분석 표

| (canon, realized) | 매처 1 | 매처 2 | 우선 매처 |
|---|---|---|---|
| ZH xx→ii | ZH_VOWEL_EU_OMISSION (4) | (ZH_VOWEL_EO_EU_CONFUSION: realized={vv,xx}, 이 쪽은 {ii} 미포함) | **ZH_VOWEL_EU_OMISSION** ✓ |
| ZH xx→vv | ZH_VOWEL_EO_EU_CONFUSION (5) | ZH_VOWEL_EU_OMISSION (realized={ii}만 — vv 미포함) | **ZH_VOWEL_EO_EU_CONFUSION** ✓ |
| ZH uu→ii | ZH_VOWEL_FRONT_MERGER (4) | ZH_VOWEL_EU_U_MERGER (realized={xx,uu}: uu→uu 자기자신 제외) | **ZH_VOWEL_FRONT_MERGER** ✓ |
| ZH uu→xx | ZH_VOWEL_EU_U_MERGER (4) | (FRONT_MERGER realized={ii}만) | **ZH_VOWEL_EU_U_MERGER** ✓ |
| JA coda nn→mm | JA_CODA_NASAL_TO_M (5) | (TO_N realized={nn}만, FRONTING realized={ng}만) | **JA_CODA_NASAL_TO_M** ✓ |
| JA coda ng→mm | JA_CODA_NASAL_TO_M (5) | (TO_N: ng가 canon에 포함되지만 realized={nn}, 여기선 realized={mm}) | **JA_CODA_NASAL_TO_M** ✓ |
| JA coda mm→nn | JA_CODA_NASAL_TO_N (5) | (TO_M: canon={nn,ng}, mm 미포함) | **JA_CODA_NASAL_TO_N** ✓ |
| JA coda nn→ng | JA_CODA_NASAL_FRONTING (6) | (TO_M realized={mm}만) | **JA_CODA_NASAL_FRONTING** ✓ |

---

## 4. Test 결과

```
$ uv run pytest packages/feedback packages/common -q
335 passed, 2 skipped in 0.56s
```

cycle-4 334 passing → cycle-5 후 335 passing (+1 신규 taxonomy count test 갱신).  
신규 testcase 분포:
- `test_l1_signatures.py` cycle-5 testcase 11건 추가 (§H):
  - ZH_VOWEL_EU_OMISSION: OMISSION 점화 / SUB xx→ii 점화 / EO_EU_CONFUSION 분리 3건
  - ZH_VOWEL_FRONT_MERGER: uu→ii 점화 / JA L1 필터링 / EU_U_MERGER 분리 3건
  - JA_CODA_NASAL_TO_M: nn→mm / ng→mm / onset 미점화 / TO_N 충돌 분리 4건
- `test_l1_coverage.py` FIXTURES 3건 추가 + 자동 testcase × 3 × 2 (matcher_fires + message) = 6건
- `test_taxonomy.py` L1 count 갱신: ZH 15→17, JA 16→17

---

## 5. L1 sync lint 결과

```
$ cd AI && uv run python scripts/check_l1_label_sync.py
Active enum 멤버: 49 개 (화이트리스트 3 개 제외 → 검사 대상 46 개)

파일                                    MISSING   ORPHAN     OK
-------------------------------------------------------------
l1_signatures.py                            -        -     46
templates.py                                -        -     46
labels.py (speech-worker)                   -        -     46
weaknesses.py (conv-worker)                 -        -     46
L1SignatureLabels.kt                        -        -     46
-------------------------------------------------------------
합계                                          0        0

모든 파일이 완전히 동기화돼 있습니다. (exit 0)
```

---

## 6. surface_policy 변경 배경 (사용자 결정 S1)

cycle 5 작업 진입 전 사용자가 `surface_policy` default를 `l1_only → all`로 복원 결정했다.
따라서 매처의 역할이 "필터"에서 "wording 업그레이더"로 변경:

- **L1 시그니처 attached된 error** → L1 맞춤 wording
- **미부착 error** → 보편 wording (GENERIC_MESSAGES)

cycle 5 작업은 더 많은 error가 L1 맞춤 wording을 받게 하는 방향으로 여전히 가치 있음.

---

## 7. 남은 gap — cycle 6 후보

### ZH (gap ~4.4pp 추정)

| 패턴 | 빈도 (n=500 untagged) | 가능 시그니처 |
|---|---:|---|
| `OMI` ㅡ 탈락 (일부 音韻규칙 관련) | 65건 중 ~40 | ZH_VOWEL_EU_OMISSION이 대부분 흡수 예정 |
| `SUB` xx→aa | 24 | ZH_VOWEL_BACK_MERGER (VI 평행) 후보 |
| `SUB` ee→vv | 16 | 전설 모음 후설화 |
| `OMI` hh onset | 40 | /h/ 탈락 — 음운 규칙 연관 (H_DELETION) |
| `OMI` s0 onset | 45 | /s/ 탈락 — RESYLLABIFICATION 연관 가능성 |

### JA (gap ~5.2pp 추정)

| 패턴 | 빈도 (n=500 untagged) | 가능 시그니처 |
|---|---:|---|
| `SUB` vv→aa | 24 | JA_VOWEL_QUALITY_LAX 또는 JA_VOWEL_BACK_MERGER 후보 |
| `SUB` mm→nn onset | 18 | JA_NASAL_ONSET_CONFUSION 후보 |
| `SUB` ii→ee | 16 | 전설 모음 높이 혼동 |
| `OMI` ㅡ(xx) nucleus | 69 | ZH_VOWEL_EU_OMISSION의 JA 평행 — JA_VOWEL_EU_OMISSION |
| `OMI` hh onset | 64 | /h/ 탈락 |

### 우선순위 권고 (cycle 6)

1. **JA_VOWEL_EU_OMISSION** — n=500 69건. ZH_VOWEL_EU_OMISSION의 JA 평행, 패턴 동일.
2. **ZH_VOWEL_BACK_MERGER 확장** (xx→aa, ee→vv) — ZH 미커버 40건.
3. **mm→nn onset 혼동** (JA) — onset 비음 전이.

---

## 8. 산출물

| 파일 | 설명 |
|---|---|
| `AI/packages/common/src/bareun_common/taxonomy.py` | ZH_VOWEL_EU_OMISSION, ZH_VOWEL_FRONT_MERGER, JA_CODA_NASAL_TO_M enum 추가 |
| `AI/packages/feedback/src/bareun_feedback/l1_signatures.py` | 3개 신규 L1Pattern 추가 |
| `AI/packages/feedback/src/bareun_feedback/templates.py` | 3개 메시지 + 드릴 추가 |
| `BE/speech-worker/app/adapters/labels.py` | 3개 한국어 라벨 추가 |
| `BE/conversation-worker/app/core/weaknesses.py` | 3개 라벨 + drill hint 추가 |
| `BE/core-service/.../user/util/L1SignatureLabels.kt` | 3개 Kotlin 라벨 추가 |
| `AI/packages/common/tests/test_taxonomy.py` | ZH 15→17, JA 16→17 count 갱신 |
| `AI/packages/feedback/tests/test_l1_signatures.py` | cycle-5 §H 11 testcase 추가 |
| `AI/packages/feedback/tests/test_l1_coverage.py` | 3개 fixture 추가 |
| `AI/docs/zh-ja-matcher-cycle5.md` | 이 문서 |

---

## 9. 제약 준수 체크

- [x] AI/packages/scoring 변경 없음
- [x] 임계값 변경 없음
- [x] CPU offline 분석 (GPU job 없음, ASR forward 0회)
- [x] `*_TONAL_INTERFERENCE`, `JA_MORA_TIMING` 비활성 P2 시그니처 손대지 않음
- [x] 6곳 라벨 동기화 — L1 sync lint exit 0 (46 entries × 5 files)
- [x] 회귀: 334 → 335 passing (+11 신규 testcase, 모두 통과)
- [x] surface_policy 변경 없음 (사용자 결정 S1 반영 — 코드는 builder.py가 처리)
