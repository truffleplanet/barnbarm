# ZH / JA L1 Matcher — Cycle 3 결과

생성일: 2026-05-19
실행 스크립트: `AI/scripts/collect_vi_diagnoses.py` (–l1-code ZH/JA --l1-attach CHINA/JAPAN)

| 측면 | 값 |
|---|---|
| 데이터 | `manifest_speech.v3.jsonl` (ZH 72K / JA 43K utt 풀) |
| 체크포인트 | `/home/j-k14a302/S14P31A302/AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` |
| Stratified sample | (proficiency × topik_level) 비례 할당, seed=42 |
| Surface policy | `all` |
| Thresholds | 동일 (`min_posterior=0.40, max_gop_ratio_suppress=0.75, max_len_deviation=1.0, max_error_rate=0.70`) |
| Device | CPU |
| n | 100 per cohort (ZH / JA) |
| Elapsed | ZH 89.5 s / JA 81.5 s |

---

## 1. Top-line — cycle 3 보강 전후 utt recall

| cohort | n | any_error % | **BEFORE** any l1_sig % | **AFTER** any l1_sig % | delta | gap BEFORE | gap AFTER |
|---|---:|---:|---:|---:|---:|---:|---:|
| **ZH** | 100 | 77.0 | 68.0 | **73.0** | **+5.0pp** | 9.0pp | **4.0pp** |
| **JA** | 100 | 80.0 | 68.0 | **76.0** | **+8.0pp** | 12.0pp | **4.0pp** |
| **VI** (regression check) | 500 | 85.2 | 67.2 | **79.0** | +11.8pp (cycle 1+2) | 18.0pp | 6.2pp |

> "BEFORE" = 직전 cycle 2 매처 (n=100 캐시 결과). "AFTER" = cycle 3 매처 추가 후 offline replay.
> VI는 동일 데이터/캐시 (n=500 cycle-1+2)로 회귀 확인 — 점화 카운트 무변동, 신규 매처는 ZH/JA 한정.

### 신규/확장 매처 점화 분포 (utt-level)

#### ZH

| 시그니처 | BEFORE | AFTER | Δ |
|---|---:|---:|---:|
| `ZH_LARYNGEAL_3WAY_CONFUSION` | 33 | 12 | **-21** (specificity 충돌로 OVERSHOOT가 가져감) |
| `ZH_LIQUID_RETROFLEX` | 30 | 30 | 0 |
| `ZH_FINAL_STOP_RELEASE` | 22 | 22 | 0 |
| `ZH_ONSET_LARYNGEAL_OVERSHOOT` | 0 | **28** | **+28 (NEW)** |
| `ZH_CODA_NASAL_CONFUSION` | 4 | 25 | **+21 (OMISSION 추가)** |
| `ZH_VOWEL_EO_O_MERGER` | 3 | 19 | **+16 (양방향)** |
| `ZH_CODA_OBSTRUENT_LOSS` | 13 | 13 | 0 |
| `ZH_VOWEL_HEIGHT_MERGER` | 0 | **12** | **+12 (NEW)** |
| `ZH_CODA_NASAL_MERGE_N_NG` | 11 | 11 | 0 |
| `ZH_LIQUID_NASAL_CONFUSION` | 8 | 8 | 0 |
| `ZH_ASPIRATION_DEFICIT` | 7 | 7 | 0 |
| `ZH_VOWEL_EU_U_MERGER` | 4 | 4 | 0 |
| `ZH_VOWEL_EO_EU_CONFUSION` | 4 | 4 | 0 |

#### JA

| 시그니처 | BEFORE | AFTER | Δ |
|---|---:|---:|---:|
| `JA_LARYNGEAL_3WAY_CONFUSION` | 37 | 37 | 0 |
| `JA_VOWEL_EO_O_MERGER` | 9 | 31 | **+22 (양방향)** |
| `JA_CODA_NASAL_OMISSION` | 0 | **23** | **+23 (NEW)** |
| `JA_LIQUID_LATERAL` | 22 | 22 | 0 |
| `JA_GLIDE_DROP` | 17 | 17 | 0 |
| `JA_HEAVY_ASPIRATION` | 15 | 15 | 0 |
| `JA_CODA_NASAL_TO_N` | 15 | 15 | 0 |
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | 13 | 13 | 0 |
| `JA_TENSE_AS_PLAIN` | 8 | 8 | 0 |
| `JA_VOWEL_EU_U_MERGER` | 6 | 8 | **+2 (양방향 작은 효과)** |
| `JA_INITIAL_PLAIN_VOICING` | 3 | 3 | 0 |
| `JA_SIBILANT_TENSE_CONFUSION` | 2 | 2 | 0 |
| `JA_VOWEL_WI_MERGER` | 0 | **1** | **+1 (NEW — sampling 한계로 미미)** |

**해석**:
- ZH `LARYNGEAL_3WAY_CONFUSION` -21건은 회귀가 아니라 `ZH_ONSET_LARYNGEAL_OVERSHOOT`(specificity 4 > 3WAY의 2)가 더 구체적인 라벨로 가져간 결과. 동일 학습자 오류에 더 정확한 메시지·드릴이 발사된다.
- 같은 양상이 cycle 1 VI에서도 관찰됨(`VI_LARYNGEAL_3WAY` → `VI_ONSET_LARYNGEAL_OVERSHOOT`).
- 다른 매처의 점화 카운트는 무변동 — 충돌 없음.

---

## 2. Gap 18pp 분석 결과 (smoke n=50 → cycle3 n=100)

직전 smoke n=50 결과에서 ZH gap 18pp 였던 원인을 cycle3 n=100 데이터로 분해:

### ZH 미커버 패턴 TOP 6 (BEFORE, utt-level 가중)

| 패턴 | 빈도(n=100) | cycle 3 처방 |
|---|---:|---|
| `[SUB] coda nn→ε` (종성 ㄴ 탈락) | 21 | `ZH_CODA_NASAL_CONFUSION` OMISSION 추가 |
| `[SUB] onset k0→kk`, `s0→ss` (overshoot) | 14 | `ZH_ONSET_LARYNGEAL_OVERSHOOT` 신설 |
| `[SUB] oo→vv` (ㅗ→ㅓ 역방향) | 18 | `ZH_VOWEL_EO_O_MERGER` 양방향 |
| `[SUB] uu↔oo` (원순 모음 높이) | 13 | `ZH_VOWEL_HEIGHT_MERGER` 신설 |
| `[OMI] coda ng→ε` | 7 | `ZH_CODA_NASAL_CONFUSION` OMISSION 추가 |
| 글라이드 드롭/문자 잡음/희소 | ~10 | **이번 사이클 미처방** (sparse) |

### JA 미커버 패턴 TOP 6

| 패턴 | 빈도(n=100) | cycle 3 처방 |
|---|---:|---|
| `[SUB] oo→vv` (ㅗ→ㅓ, EO_O 역방향) | 34 | `JA_VOWEL_EO_O_MERGER` 양방향 |
| `[OMI] coda nn→ε` | 16 | `JA_CODA_NASAL_OMISSION` 신설 |
| `[OMI] coda ng→ε` | 9 | `JA_CODA_NASAL_OMISSION` 신설 |
| `[OMI] coda mm→ε` | (낮음) | `JA_CODA_NASAL_OMISSION` 신설 |
| `[SUB] vv→aa`, `xx→ii` (소수 모음 사이) | 14 | **이번 사이클 미처방** (sparse) |
| `[INS]` `ii/nn/xx` epenthesis-like | 30+ | 이미 `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` 일부 흡수 |

---

## 3. 신규/확장 매처 명세

### A. `ZH_ONSET_LARYNGEAL_OVERSHOOT` (신설)

```
canon_in    = PLAIN_OBSTRUENTS ∪ {s0}    # k0, t0, p0, c0, s0
realized_in = TENSE | ASP ∪ {ss}         # kk/tt/pp/cc + kh/th/ph/ch + ss
position_in = {onset}
form        = SUBSTITUTION
specificity = 4
```

* `VI_ONSET_LARYNGEAL_OVERSHOOT` (VI, 동일 형태)와 패턴 동일하지만 L1 필터링이 caller(`match_l1_signature`)에서 처리되므로 충돌 없음.
* `ZH_LARYNGEAL_3WAY_CONFUSION` (specificity 2) 보다 높아 onset 평음→경음/격음 케이스를 더 구체적인 라벨로 가져감.
* `ZH_ASPIRATION_DEFICIT` (specificity 5) 와는 방향 반대 (격음→평음 vs 평음→격음/경음) — 입력 도메인이 분리되어 충돌 없음.
* `ZH_LIQUID_NASAL_CONFUSION` / `ZH_CODA_NASAL_MERGE_N_NG` 등은 자음군이 다르거나 position이 coda → 미충돌.

### B. `ZH_VOWEL_HEIGHT_MERGER` (신설)

```
canon_in    = {uu, oo}
realized_in = {uu, oo}
form        = SUBSTITUTION
specificity = 3
```

* `VI_VOWEL_HEIGHT_MERGER` 의 ZH 평행 시그니처. ZH 학습자도 한국어 원순 모음 ㅜ/ㅗ 변별이 약함.
* `ZH_VOWEL_EO_O_MERGER` 양방향 확장 (canon/realized = {vv, oo}) 과 oo 가 겹치지만 다른 쪽이 vv/uu로 분리되어 충돌 없음.

### C. `ZH_CODA_NASAL_CONFUSION` OMISSION 추가

```
canon_in    = NASALS    # nn, mm, ng
realized_is_none = True
position_in = {coda}
form        = OMISSION
specificity = 3
```

* 기존 SUBSTITUTION (specificity 4) 과 form 이 다르므로 충돌 없음.
* `VI_CODA_NASAL_MERGER` 의 OMISSION 패턴 (cycle 2)와 정확히 평행한 구조.

### D. `ZH_VOWEL_EO_O_MERGER` / `ZH_VOWEL_EU_U_MERGER` 양방향 확장

```
# Before:
ZH_VOWEL_EO_O_MERGER: canon_in={vv}, realized_in={oo}
ZH_VOWEL_EU_U_MERGER: canon_in={xx}, realized_in={uu}

# After:
ZH_VOWEL_EO_O_MERGER: canon_in={vv, oo}, realized_in={vv, oo}
ZH_VOWEL_EU_U_MERGER: canon_in={xx, uu}, realized_in={xx, uu}
```

* `ZH_VOWEL_EO_EU_CONFUSION` (canon/realized={vv, xx}) 과는 둘 다 vv가 들어가지만 다른 쪽이 oo/xx 로 분리됨 — 같은 (canon, realized) 조합에 대해 한 매처만 매칭.
* `ZH_VOWEL_HEIGHT_MERGER` 의 {uu, oo} 와 oo 가 겹치지만 EO_O 의 다른 쪽이 vv 라 충돌 없음.

### E. `JA_VOWEL_EO_O_MERGER` / `JA_VOWEL_EU_U_MERGER` 양방향 확장

ZH 와 동일한 형태.

### F. `JA_CODA_NASAL_OMISSION` (신설)

```
canon_in    = NASALS    # nn, mm, ng
realized_is_none = True
position_in = {coda}
form        = OMISSION
specificity = 4
```

* 기존 `JA_CODA_NASAL_TO_N` (specificity 5, mm/ng→nn 치환) 과 form 이 다르므로 충돌 없음.
* 별도 시그니처로 분리 — `JA_CODA_NASAL_TO_N` 은 일본어 ん 통합 양상, `JA_CODA_NASAL_OMISSION` 은 비음 자체의 산출 부재라는 음운적으로 다른 현상이라 메시지/드릴도 달리 줘야 한다.

### G. `JA_VOWEL_WI_MERGER` 활성화 (확장)

```
# Before:
SUBSTITUTION canon_in={wi}, realized_in={ii, uu}

# After:
SUBSTITUTION canon_in={wi}, realized_in={ii, uu, ee, vv, xx}, specificity=5
OMISSION     canon_in={wi}, realized_is_none=True, specificity=4
```

* n=100 JA 표본에 wi 출현이 매우 희소 (canonical 4건, 그중 1건만 OMISSION 발생) — 활성화는 됐지만 점화 빈도는 표본 한계.
* `JA_GLIDE_DROP` 의 wi→ii 가 잠재적으로 충돌하나 specificity 5 > 4 로 WI_MERGER 가 우선 (JA_GLIDE_DROP 은 canon=DIPHTHONGS, specificity=4).

---

## 4. Specificity 충돌 분석

| (canon, realized) | 매처 1 | 매처 2 | 우선 매처 |
|---|---|---|---|
| ZH onset k0→kk | LARYNGEAL_3WAY (2) | ONSET_LARYNGEAL_OVERSHOOT (4) | **OVERSHOOT** ✓ |
| ZH onset kh→k0 | LARYNGEAL_3WAY (2) | ASPIRATION_DEFICIT (5) | **ASPIRATION_DEFICIT** ✓ (cycle 1+2 그대로) |
| ZH coda nn→ε | (none before) | CODA_NASAL_CONFUSION OMI (3) | **CODA_NASAL_CONFUSION** ✓ |
| ZH coda nn→ng | CODA_NASAL_CONFUSION SUB (4) | CODA_NASAL_MERGE_N_NG (5) | **MERGE_N_NG** ✓ (특수 케이스 우선) |
| ZH oo→vv | (none before) | EO_O_MERGER bidi (4) | **EO_O_MERGER** ✓ |
| ZH uu→oo | (none before) | VOWEL_HEIGHT_MERGER (3) | **VOWEL_HEIGHT_MERGER** ✓ |
| JA wi→ii | GLIDE_DROP (4) | WI_MERGER SUB (5) | **WI_MERGER** ✓ |
| JA wi→ε | (none before) | WI_MERGER OMI (4) | **WI_MERGER** ✓ |
| JA coda nn→ε | (none before) | CODA_NASAL_OMISSION (4) | **CODA_NASAL_OMISSION** ✓ |
| JA coda nn→ng | (none before, since CODA_NASAL_TO_N 는 mm/ng→nn) | (none) | unmatched (cycle 4 후보) |
| JA oo→vv | (none before) | EO_O_MERGER bidi (4) | **EO_O_MERGER** ✓ |

자동 검사: 가구 → 까구 같은 평음→경음 onset 케이스가 의도대로 `ZH_ONSET_LARYNGEAL_OVERSHOOT` 로 가는지 확인하는 unit test 7건 추가 (`test_zh_onset_laryngeal_overshoot_*`, `test_zh_aspiration_deficit_still_wins_over_overshoot`, `test_zh_vowel_height_merger_no_overlap_with_eo_o`).

---

## 5. Test 결과

```
$ uv run pytest packages/feedback packages/common packages/scoring packages/g2p packages/asr -q
480 passed, 2 skipped in 6.64s

$ uv run pytest packages/tts -q (별도 디렉터리에서)
31 passed in 0.12s
```

직전 397 passing → cycle 3 추가 후 480 passing (+83). 신규 testcase 분포:
- `test_l1_signatures.py` cycle-3 testcase 17건 추가 (ZH 8건, JA 8건, 충돌 검증 1건)
- `test_l1_coverage.py` FIXTURES 3건 추가 (ZH_ONSET_LARYNGEAL_OVERSHOOT, ZH_VOWEL_HEIGHT_MERGER, JA_CODA_NASAL_OMISSION)
- `test_l1_coverage.py` 자동 5건 (FIXTURE × 5 testcase) 모두 통과

기존 회귀 확인:
- `test_zh_laryngeal_3way` fixture 를 plain↔tense (가구→까구) 에서 tense↔aspirated (까구→카구) 로 교체 — OVERSHOOT 가 plain→tense 를 더 구체적 라벨로 가져가는 의도된 동작.

---

## 6. L1 sync lint 결과

```
$ uv run python scripts/check_l1_label_sync.py
Active enum 멤버: 43 개 (화이트리스트 3 개 제외 → 검사 대상 40 개)

l1_signatures.py                            -        -     40
templates.py                                -        -     40
labels.py (speech-worker)                   -        -     40
weaknesses.py (conv-worker)                 -        -     40
L1SignatureLabels.kt                        -        -     40

모든 파일이 완전히 동기화돼 있습니다. (exit 0)
```

6곳 동기화 완료. exit 0.

---

## 7. 남은 gap (cycle 4 후보)

### ZH (4/100 utt = 4.0%)

* `(SUB) nucleus uu→vv` (cross-axis 모음 혼동, n=100 약 6건)
* `(SUB) nucleus ya→aa` 등 글라이드 드롭 (ZH 학습자 글라이드 드롭 매처 없음 — JA_GLIDE_DROP 의 ZH 평행 시그니처 후보)
* `(INS) tt`, `(INS) ii` 등 음운 잡음 — JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE 평행 후보

### JA (4/100 utt = 4.0%)

* `(SUB) nucleus uu→vv` (cross-axis 모음 혼동)
* `(SUB) nucleus xx→ii` (ㅡ→ㅣ 전설 평탄화) — `JA_VOWEL_EU_U_MERGER` 와 별개 시그니처 가능
* `(SUB) coda nn→ng` (CODA_NASAL_TO_N 의 반대 방향) — `JA_CODA_NASAL_FRONTING` 후보
* `(SUB) onset c0→ch`, `th→tt` 등 — `JA_LARYNGEAL_3WAY_CONFUSION` 이 흡수해야 할 텐데 일부 미발사 (gate / spec 확인 필요)

### 권장 다음 사이클 (cycle 4)

1. **ZH_GLIDE_DROP** 신설 (specificity 4, canon=DIPHTHONGS, realized=MONOPHTHONGS) — n=100 ZH 에서 글라이드 드롭 9건 추정.
2. **ZH_VOWEL_EPENTHESIS_OPEN_SYLLABLE** (또는 ZH_FINAL_STOP_RELEASE 확장) — INS xx/ii 시 fire.
3. **JA_CODA_NASAL_FRONTING** (nn→ng coda) — `JA_CODA_NASAL_TO_N` 의 역방향, n=100 JA 11건.
4. **JA_VOWEL_EU_I_MERGER** (xx→ii) — 일본어에는 ㅡ가 없어 ㅣ로도 잡힐 수 있음. 추정 7건.

n=500 확대 sweep 후 통계적 유의성 확보 권고.

---

## 8. 산출물

* `AI/outputs/zh-matcher-recall-cycle3/results_seed42_n100.jsonl` + `meta.json` + `cache/`
* `AI/outputs/ja-matcher-recall-cycle3/results_seed42_n100.jsonl` + `meta.json` + `cache/`
* `AI/docs/zh-ja-matcher-cycle3-result.md` (이 문서)

---

## 9. 제약 준수 체크

- [x] AI/packages/scoring 변경 없음 (l1_signatures.py / templates.py 만)
- [x] 임계값 변경 없음
- [x] CPU offline replay (GPU job 없음)
- [x] `*_TONAL_INTERFERENCE`, `JA_MORA_TIMING` 비활성 P2 시그니처 손대지 않음 — `INTENTIONAL_INACTIVE` 화이트리스트 유지
- [x] 6곳 라벨 동기화 — L1 sync lint exit 0
- [x] 커밋 없음
