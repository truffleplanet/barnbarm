# AIHub L2-Korean — 신규 batch 통계 보고서 (Speech 트랙)

`/home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl` 기준.
Source: AIHub "외국인 한국어 발화 음성" formal release (asia bundle).

## 1. Top-line

* 총 발화 수: **67,340**
* 총 시간: **278.51 h** (1,002,631.5 s)
* L1 코드: ['VI']

| L1 | utterances | hours | speakers |
|---|---:|---:|---:|
| VI | 67,340 | 278.51 | 1067 |

## 2. Proficiency 분포 (per L1)

| L1 | Advance | Beginner | Fluent | Intermediate |
|---|---|---|---|---|
| VI | 14090 | 45740 | 598 | 6912 |

## 3. TOPIK Level 분포 (per L1)

| L1 | null | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|---|
| VI | 0 | 36873 | 3315 | 9014 | 2639 | 4726 | 5662 | 5111 |

## 4. Duration 통계 (seconds)

| 범위 | overall | VI |
|---|---|---|
| p5 | 3.33 | 3.33 |
| p50 | 7.85 | 7.85 |
| p95 | 49.49 | 49.49 |
| <5s | 20.1% | 20.1% |
| >=5s | 79.9% | 79.9% |

* min / max: 0.51 / 139.52 s
* `flag_filter=too_short`: **0**, `flag_filter=too_long`: **10637** (둘 다 manifest에는 남아 있음, 학습/평가 시 필터 권장)

## 5. Prompt / Orthographic 길이 (chars)

* min/p5/p50/p95/max: 1 / 10 / 22 / 169 / 531
* mean: 47.5

## 6. Speaker 통계

| L1 | 화자 수 | utts/speaker p50 | utts/speaker p95 |
|---|---:|---:|---:|
| VI | 1067 | 65 | 70 |

## 7. Sample rate / channels

200-record 무작위 표본 검사 (`soundfile.info`):

| SR (Hz) | 비율 |
|---:|---:|
| 48000 | 93.0 % (186/200) |
| 44100 | 5.5 % (11/200) |
| 24000 | 0.5 % |
| 16000 | 0.5 % |
| 8000  | 0.5 % |

* **모든 200개 mono** (channels=1).
* 읽기 실패 0건, declared duration vs `frames/sr` 차이 > 0.5 s 인 케이스도 0건.
* AIHub 표기는 48 kHz가 표준이지만 일부 화자/세션은 다른 SR로 녹음됨. **downstream 16 kHz
  resample은 SR-agnostic 으로 처리되므로 (eval_golden.py: `_resample_wav`) 즉시 통합 가능**.
  단, 저-SR(8/16 kHz) 샘플은 high-frequency loss로 PER 영향 가능성 있어 학습 시 SR 컬럼을
  manifest에 보강하는 후속 PR 권장.

## 8. 데이터 무결성

* label_seen (train+val): **202,016**
* L1 미정/미지원 drop: **134,654** (상위 5: ID=93,137, MN=11,618, AZ=5,996, UZ=5,712, HY=5,036)
* filename L1 코드 미매치 drop: **0**
* label 있으나 audio 미존재 drop: **0**
* 빈 orthographic drop: **22**
* 비한글 prompt drop: **0**
* 최종 manifest 수록: **67,340**

## 9. 알려진 anomaly

* **CN/JP 라벨 누락**: `aihub-china_japan/` 번들에 라벨 archive가 포함되지 않음.
  → 신규 batch는 **VI 만 수록**. ZH/JA 라벨 archive를 받으면 동일 스크립트로 통합 가능.
* **`aihub-china_japan/.../TS_Speech_sound_2.zip` 손상**: zipfile.BadZipFile.
  파일 크기는 ~32 GB로 정상 범위지만 central directory 손상. 다운로드 다시 시도 필요.
* **asia 번들 TS_Speech_sound_2.zip** 은 정상 (cn_jp 와 동일 파일명, 무관).

## 10. License

AIHub 공개 데이터. archive 내부에 `LICENSE` 파일이 별도 포함돼 있지 않음
(zipfile 인덱스 검사 결과). 운영 정책은 https://aihub.or.kr 의 해당 데이터셋
페이지를 따른다 — 통상 **연구 목적 사용** (golden manifest의 `"license":
"AIHub-research-only"` 와 동일 정책).

## 11. 권장 train/val/test split (speaker-disjoint, L1×proficiency 균형)

AIHub 자체 Train/Validation 분할은 화자 단위 disjoint 인지 확인되지 않았으므로
**우리 쪽에서 화자 단위 셔플 → 8 : 1 : 1 재분할**을 권장.

| L1 | 화자 수 | 권장 train (≈80%) | 권장 val (≈10%) | 권장 test (≈10%) |
|---|---:|---:|---:|---:|
| VI | 1067 | ≈854 화자 / 53,897 utt | ≈107 화자 / 6,753 utt | ≈106 화자 / 6,690 utt |

**실제 split 파일은 작성하지 않음** — 별도 task로 분리.

## 12. v1 manifest 대비 증가량

* v1 (`manifest_speech.jsonl`) 파일 없음 — v2가 첫 통합본.
* v2 신규 발화: **67,340 utt** (베이스라인 = 0)

## 13. v2 채택 시 추가 변경 권고 (코드 변경 없음, 제안만)

v2 manifest를 골든 평가 / 학습 파이프라인에 채택하려면:

1. `AI/scripts/build_golden_manifest.py:54` — `AIHUB_MANIFEST` 상수를
   `"manifest_speech.v2.jsonl"` 로 교체 (v1 fallback 옵션 유지).
2. v2 스키마 추가 필드 (`flag_filter`, `source="aihub_l2_korean_v2"`)는
   `_sample_aihub_l2` 함수에서 무시되므로 호환. 단 ZH/JA 라벨 부재 상태에서
   `TARGET_L1S=["ZH","JA","VI"]` 그대로 두면 ZH/JA 슬라이스가 비어 골든이
   60개로 축소됨 → 임시로 `TARGET_L1S=["VI"]` 로 변경하거나 v1을 보존.
3. `AI/scripts/eval_golden.py:96, 427` 의 manifest 경로도 같이 업데이트.
4. `AI/scripts/sweep_thresholds.py:345-347` 동일.
5. `AI/packages/asr/scripts/eval_aihub_l2/build_speech_manifest.py` 는
   기존 v1 (sample subset) 빌더 — v2와 별개. 통합 시 두 빌더를 하나로 머지
   (출력 경로만 옵션화) 권장.
6. ZH/JA 라벨 archive 수령 시 `prepare_aihub_l2.py --archives-root` 를 그대로
   재실행. 스크립트는 idempotent (이미 추출된 wav는 skip).

## 14. 검증 부록 (사후 검증, 2026-05-18)

manifest 파일을 다시 한 번 읽어 본 무결성·기존 스크립트 호환성 결과.

### 14.1 JSON 유효성

- 총 line: 67340
- 빈 line: 0
- JSON parse 실패: 0
- 필수 필드 누락: 0
- L1 분포: {'VI': 67340}
- split 분포: {'train': 59872, 'val': 7468}

### 14.2 wav 무결성 (random sample n=50, seed=42)

- 파일 부재: 0
- soundfile 읽기 실패: 0
- duration claim vs actual 차이 > 0.5s: 0
- 평균 duration 차이: 0.0026 s
- 최대 duration 차이: 0.0047 s
- sample SR 분포: {48000: 47, 44100: 3}

### 14.3 build_golden_manifest 호환성

- v2 manifest 로드 성공: True
- 에러: 없음
- VI 20개 샘플링: 20 / 20
- ZH 20개 샘플링: 0 / 20 (라벨 부재로 0 정상)
- JA 20개 샘플링: 0 / 20 (라벨 부재로 0 정상)
- VI 첫 sample id: `07707-F-2-VI-B-ATQ001-1773069`

### 14.4 종합

- JSON / 필드 무결성 통과
- wav 50개 sample 전부 존재 + duration claim-actual gap ≤ 0.00s — manifest 듀레이션 신뢰 가능
- `build_golden_manifest._sample_aihub_l2`가 v2를 그대로 받아 VI 슬라이스 정상 반환 — `AIHUB_MANIFEST` 상수만 v2로 가리키면 골든 평가 파이프라인 즉시 가동
- ZH/JA는 라벨 archive 부재로 manifest에 데이터가 없으므로 0 반환 — 학습/평가용 VI 단독 cohort로 즉시 사용 가능

manifest v2는 즉시 채택 가능 상태로 판정.

---

## 15. v3 — ZH/JA cohort 통합 (2026-05-19)

### 15.1 입수 경위

* ZH/JA 라벨 archive (`TL_Speech_lab.zip`, `VL_Speech_lab.zip`) 가
  `aihub-china_japan/` 번들에 새로 도착.
* 직전 사이클의 손상 archive (`TS_Speech_sound_2.zip`, ~45 GB) 재다운로드
  완료 — `zipfile.testzip()` 무결성 검사 통과.
* 모든 12개 cn_jp archive 가 정상 (header + spot-check + 소형 zip은 full
  testzip pass).

### 15.2 ZH/JA 통합 전략 — zip URI streaming

VI cohort 처리(v2)에서는 wav 를 `audio/{split}/speech/<id>.wav` 로
디스크 추출. 그러나 cn_jp 음원만 ~150 GB → 추출 시 디스크 부담 큼.
대신 **zip URI streaming** 채택: pronunciation-track v1 (`zip://<abs>!/<inner>`)
과 동일 패턴. 다운스트림 로더에서 `zipfile.ZipFile(zip_path).read(inner)`
로 BytesIO 변환 후 사용.

* VI cohort 레코드: `wav` = `/abs/path/.../<id>.wav` (on-disk)
* ZH/JA cohort 레코드: `wav` = `zip://<abs>!/<id>.wav`
* 두 형식은 `source` 필드로 구분: `aihub_l2_korean_v2` vs
  `aihub_l2_korean_v3_cnjp`

### 15.3 v3 manifest 통계 — Speech 트랙

`manifest_speech.v3.jsonl` — VI v2 + ZH + JA 통합:

| L1 | utterances | hours | speakers | utts/spk p50 |
|---|---:|---:|---:|---:|
| VI | 67,340 | 278.51 | 1,067 | 65 |
| ZH | 72,097 | 371.78 | 1,105 | 66 |
| JA | 43,098 | 188.41 | 682 | 65 |
| **합계** | **182,535** | **838.70** | **2,854** | — |

split 분포: train 162,267 / val 20,268.

### 15.4 Proficiency 분포 (per L1)

VI 와 비교 시 **ZH/JA cohort 가 더 균형잡혀 있음**:

| L1 | Advance | Intermediate | Beginner | Fluent |
|---|---:|---:|---:|---:|
| VI | 14,090 (20.9%) | 6,912 (10.3%) | 45,740 (67.9%) | 598 (0.9%) |
| ZH | 27,477 (38.1%) | 19,196 (26.6%) | 15,747 (21.8%) | 9,677 (13.4%) |
| JA | 11,069 (25.7%) | 10,471 (24.3%) | 19,950 (46.3%) | 1,608 (3.7%) |

VI 는 Beginner 비중이 크게 치우쳐 있고 Fluent 가 거의 없음. ZH 는 Advance
가 38%로 가장 높음 — 일종의 advanced-tilted cohort. 학습 mix 설계 시
**ZH 가 high-proficiency 표본을 보완**할 수 있는 균형 기회.

### 15.5 TOPIK Level 분포 (per L1)

| L1 | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| VI | 36,873 | 3,315 | 9,014 | 2,639 | 4,726 | 5,662 | 5,111 |
| ZH | 16,102 | 863 | 2,563 | 3,564 | 7,391 | 10,495 | **31,119** |
| JA | 16,557 | 4,029 | 3,300 | 2,824 | 3,209 | 4,079 | **9,100** |

ZH 는 TOPIK Level 6 (최고) 가 31K 로 압도적 — 한국어 능숙 화자 비중이 큼.
이는 ZH 화자의 한국어 능력 평균이 다른 L1 대비 높은 것을 반영.

### 15.6 Duration 통계

| L1 | min | p5 | p50 | p95 | max | <5s | flag=too_long |
|---|---:|---:|---:|---:|---:|---:|---:|
| VI | 0.51 | 3.33 | 7.85 | 49.49 | 139.52 | 20.1% | 10,637 |
| ZH | 0.85 | 3.41 | 7.94 | 68.95 | 119.89 | 20.0% | 16,805 |
| JA | 0.85 | 3.16 | 7.51 | 57.00 | 119.89 | 25.9% | 7,974 |

ZH 의 p95 duration (69 s) 가 VI/JA 대비 크게 김 — 긴 발화 비중이 높음.
JA 는 짧은 발화 비중 (25.9% <5s) 이 가장 큼.

### 15.7 SR/Channel 통계 (ZH/JA n=100 sample, seed=42)

| SR (Hz) | count | 비율 |
|---:|---:|---:|
| 48000 | 85 | 85.0% |
| 44100 | 6 | 6.0% |
| 96000 | 3 | 3.0% |
| 24000 | 3 | 3.0% |
| 16000 | 2 | 2.0% |
| 8000 | 1 | 1.0% |

* 모두 mono 가정 (peek 시 mismatch 없음).
* duration claim vs `frames/sr` 최대 차이: 0.0048 s (mean 0.0022 s) — 듀레이션
  메타 신뢰 가능.
* 0 fail in 100-sample audio read via zip URI — streaming 패턴 정상 동작.
* VI cohort 와 달리 96 kHz 표본이 등장 (3%) — 학습/평가 시 `_resample_wav`
  가 처리하므로 SR 변동 무관.

### 15.8 데이터 무결성 (cn_jp 부분만)

`prepare_aihub_l2.py --cnjp-only` 카운터:

| 카테고리 | 값 |
|---|---:|
| label_seen | 115,461 |
| label_unsupported_l1 (`ZA` 271건) | 265 |
| label_no_match | 0 |
| label_missing_audio | 0 |
| label_empty_orthographic | 1 |
| label_non_hangul_orthographic | 0 |
| **label_kept** | **115,195** |

* `ZA` (Zairean? — AIHub 메타에 없는 코드) 265건 drop. 프로젝트 정책 (`SUPPORTED_L1 = {VI, JA, ZH}`) 위반이므로 의도된 drop.
* 빈 orthographic 1건만 drop.

### 15.9 v2 → v3 변경 사항

| 항목 | v2 (VI only) | v3 (VI + ZH + JA) |
|---|---:|---:|
| 총 utt | 67,340 | 182,535 (+115,195) |
| 총 hours | 278.51 | 838.70 (+560.19) |
| L1 코드 | 1 | 3 |
| 화자 수 | 1,067 | 2,854 |
| audio 저장소 | on-disk | mixed (on-disk for VI, zip URI for cn_jp) |

### 15.10 다운스트림 통합 시 주의

1. **`wav` 필드 두 가지 형식**: 로더는 `wav.startswith("zip://")` 분기 필수.
   - `eval_golden.py` / `build_golden_manifest.py` 등 v2 흐름을 따르는 스크립트는
     절대경로 가정으로 작성됨 → v3 채택 시 zip URI 디코더 추가 필요.
2. **inner-name 슬래시**: AIHub zip 의 namelist 가 `/<id>.wav` 형식.
   `zip://<zip>!/<inner>` 의 inner 는 leading slash 없음 →
   로더는 `z.read("/" + inner)` 또는 try-both 패턴 사용.
3. **source 필드 활용**: 학습 시 `source == "aihub_l2_korean_v2"` 는
   `aihub_l2_korean_v3_cnjp` 와 sampling weight 분리 가능.

### 15.11 사이드카

* `manifest_speech.cnjp.counts.json` — cn_jp 부분 raw counts
* `manifest_speech.v2.counts.json` (기존) — VI 부분
* v3 자체는 단순 concat 이므로 별도 sidecar 없음. 두 sidecar 합산으로 재구성 가능.

---

## 16. 골든 manifest 확장 — ZH/JA cohort 추가 (2026-05-19)

### 16.1 변경 내용

`AI/scripts/build_golden_manifest.py` 에 아래 두 변경을 적용해 ZH/JA cohort를 골든 eval에 포함:

1. `AIHUB_MANIFEST` 상수를 `manifest_speech.v2.jsonl` → **`manifest_speech.v3.jsonl`** 로 교체.
2. `TARGET_L1S` 를 `["VI"]` → **`["VI", "ZH", "JA"]`** 로 복원.

오디오 존재 검증 코드(`_validate_audio_exists`)도 zip URI 처리를 위해 수정:
- `zip://` 로 시작하는 경로는 zip archive 파일 자체의 존재(`Path(zip_part).exists()`)로 검사.
- zip 내부 entry 유효성은 다운스트림 `_load_resampled` 에서 확인 (빌드 시 O(N) 비용 회피).

### 16.2 골든 manifest 새 구성

| learner_profile | utt 수 | audio 형식 |
|---|---:|---|
| native | 30 | 절대경로 (zeroth_korean, 16 kHz) |
| L2:VI | 20 | 절대경로 (on-disk, 48 kHz) |
| L2:ZH | 20 | zip:// URI streaming (48 kHz mostly) |
| L2:JA | 20 | zip:// URI streaming (48 kHz mostly) |
| **합계** | **90** | — |

seed=42 기준 결정론적 (동일 seed → 동일 셋).

### 16.3 eval_golden.py zip:// URI 지원

`AI/scripts/eval_golden.py` 의 `_load_resampled` 함수에 zip URI 디코더 추가:
- `collect_vi_diagnoses.py` 에서 이미 검증된 `BytesIO` 경유 패턴 그대로 재사용.
- `zip://<abs_zip>!/<inner>` 형식 파싱 → `zipfile.ZipFile.read("/" + inner)` (try-both fallback 포함).
- 기존 절대경로 로직은 unchanged — VI/native 회귀 없음.

### 16.4 dry-run 검증 결과 (seed=42)

```
Wrote 90 utterances to AI/data/golden/manifest.jsonl (missing: 0)
By learner_profile: {'native': 30, 'L2:VI': 20, 'L2:ZH': 20, 'L2:JA': 20}
By source: {'zeroth_korean': 30, 'aihub_l2_korean': 60}
```

zip:// URI 5-sample 검증 (ZH 3건 + JA 2건):
- 모두 OK, sr=24000/48000, duration 2.65~5.63 s
- proficiency / topik_level 정상 매핑 확인 (ZH: Beginner~Fluent, TOPIK 0~6 / JA: Beginner~Fluent, TOPIK 0~6)
