# AI 데이터 자산 인벤토리 (2026-05-18)

바른발음 프로젝트 전체 데이터 카탈로그.  
탐색 기준일: 2026-05-18 / 실측 총 크기: **~836 GB** (`AI/data` 5.5 GB + `AI/datasets` 831 GB).

---

## 1. 전체 인벤토리 표

### 1-A. `AI/data/` (5.5 GB)

| 경로 | 크기 | 내용 | 상태 | KO 학습 유의성 |
|---|---|---|---|---|
| `data/dataset_build/artifacts/combined/` | 40 MB | 학습용 통합 manifest (train 58,235 / val 6,144 / test 4,353), vocab.json (39-entry K-SAMPA), split_summary.json | **사용 중** (Stage 3 학습) | native KO backbone |
| `data/dataset_build/artifacts/seoul_processed/` | 2.7 GB | Seoul Corpus 16 kHz mono WAV (46,012개). `manifest.jsonl` + TextGrid-기반 K-SAMPA 라벨 포함 | **사용 중** (combined에 포함) | native KO 핵심 |
| `data/zeroth_korean/train_data_01/` | 2.7 GB | Zeroth Korean 학습용 FLAC 22,263개 (105 화자) | **사용 중** (combined에 포함) | native KO 핵심 |
| `data/zeroth_korean/test_data_01/` | 59 MB | Zeroth Korean 평가용 FLAC 457개 (10 화자) | **사용 중** (test split) | native KO 평가 |
| `data/golden/` | 4.4 MB | 50-발화 golden 평가셋 (native 30 + L2:VI 20). `.npz` feature cache + `manifest.jsonl` | **사용 중** (regression eval) | 평가 고정 세트 |

> **Zeroth 총량**: train 22,263 + test 457 = 22,720 FLAC. 라이선스 CC-BY-4.0.  
> **Seoul 총량**: 46,012 WAV. 학술 연구 전용.

---

### 1-B. `AI/datasets/` (831 GB)

| 디렉토리 | 크기 | 내용 요약 | 오디오 | 라벨 | 상태 | KO 학습 유의성 |
|---|---|---|---|---|---|---|
| `aihub_l2_korean/` | 90 GB | AIHub "외국인 한국어 발화" 신규 배치. VI 67,340 발화 추출 완료. manifest_speech.v2.jsonl + audio/train,val/ WAV | 추출됨 (VI만) | 원본 label zip에 있음 | **VI 평가에 사용 중** | L2 평가 / VI matcher 검증 |
| `aihub-asia(without_chian_japan)/` | 300 GB | AIHub L2 아시아 비-중일 묶음. TL_pronunciation_lab(508K labels) + TL_Speech_lab(179K labels) + 대용량 오디오 (Training 266 GB + Val 34 GB) | zip 압축 (Training 266 GB, Val 34 GB) | zip 압축 (Training 836 MB, Val 105 MB) | **미추출** | L2 다국어 평가 / VI+ID 추가 cohort 확장 가능 |
| `aihub-china_japan/` | 101 GB | AIHub ZH/JA L2 오디오. ZH 50,383개 + JA 8,352개 (TS_Speech_sound_1.zip 70 GB 확인). TS_Speech_sound_2.zip 31 GB — 헤더 손상 미추출 불가 | zip 압축 (Training 101 GB) | **없음** (라벨 archive 미수신) | **오디오만**, 라벨 대기 중 | ZH/JA cohort 핵심 — 라벨 확보 즉시 활용 |
| `aihub505/` | 342 GB | AIHub L2 구형 배치 (2022-07-19). Training: VI 55 GB + EN 8.8 GB + JA 53 GB + ZH 75 GB + TH 39 GB + 기타 74 GB. Labels: 각 L1별 zip (합 1.7 GB). 스키마 `JP10QC226_JP0003_*` (CSV+JSON, 신규 포맷과 불호환) | zip 압축 | zip 압축 (있음, 구형 스키마) | **미통합** (별도 스키마 정규화 필요) | ZH/JA 대체 후보 — 스키마 변환 필요 |
| `tts_eval/` | 104 KB | TTS 평가 테스트 스위트. standard_rules (13개 음운규칙 YAML), oov (7개 카테고리), sentence_level (2개). 158 케이스 총 | — | — | **사용 중** (TTS 평가) | G2P/TTS 검증 |

---

## 2. 카테고리별 분류

| 카테고리 | 데이터셋 | 발화 수 (추정) | 총 크기 |
|---|---|---|---|
| **Native KO** | Seoul Corpus + Zeroth Korean | ~68,000 (combined) | 5.5 GB |
| **L2 KO — VI (추출 완료)** | aihub_l2_korean (VI) | 67,340 | 90 GB |
| **L2 KO — 비-중일 다국어 (미추출)** | aihub-asia(without_chian_japan) | ~700K (pronunciation 508K + speech 179K) | 300 GB |
| **L2 KO — ZH/JA (오디오만)** | aihub-china_japan | 58,735 (ZH 50K + JA 8K) | 101 GB |
| **L2 KO — ZH/JA/VI/TH/EN (구형, 미통합)** | aihub505 | 미상 (대용량) | 342 GB |
| **TTS 평가** | tts_eval | 158 케이스 | 104 KB |
| **Golden 평가** | data/golden | 50 발화 | 4.4 MB |
| **총합** | | | **~836 GB** |

---

## 3. 라이선스 / 사용 가능 범위

| 데이터 | 라이선스 | 사용 범위 |
|---|---|---|
| Seoul Corpus | 학술 연구 전용 | 연구/비상업 |
| Zeroth Korean | CC-BY-4.0 | 연구 및 상업 가능 |
| AIHub "외국인 한국어 발화" (전 버전) | AIHub 공개 데이터 — 연구 목적 | 연구 전용. https://aihub.or.kr 약관 준수 |
| tts_eval | 자체 제작 | 제한 없음 |

---

## 4. 활용 우선순위

### 즉시 (Sprint 내)

| 데이터 | 활용 방향 |
|---|---|
| `aihub-china_japan/` (오디오) | ZH/JA 라벨 archive 수신 즉시 → `prepare_aihub_l2.py` 패턴으로 ZH+JA manifest 추출 → golden에 ZH/JA L2 utterance 추가, matcher 23종 중 15개 (ZH 7 + JA 8) 검증 가능 |
| `aihub-asia(without_chian_japan)/` label zip | VI+ID pronunciation label → pronunciation 트랙 manifest 추출. 기존 speech 트랙 67K에 더해 phoneme-aligned 508K label로 phoneme-level 평가 커버리지 대폭 확장 |

### 중기 (2~4주)

| 데이터 | 활용 방향 |
|---|---|
| `aihub-asia(without_chian_japan)/` 오디오 | 위 pronunciation label과 쌍 — 발화 추출 후 L2 ASR fine-tune 데이터 또는 추가 평가셋으로 활용 |
| `aihub505/` ZH/JA label | aihub-china_japan 라벨이 계속 미수신이면 aihub505 구형 스키마로 ZH/JA 데이터 확보. `JP10QC226_JP0003_*.json` 스키마 역공학 후 K-SAMPA 매핑 필요 |

### 장기 (P2+)

| 데이터 | 활용 방향 |
|---|---|
| `aihub-asia(without_chian_japan)/` 전체 오디오+라벨 | ID/MN/TH 등 추가 L1 matcher 개발 시 (현재 VI/ZH/JA 3개 cohort 집중) |
| `aihub505/` 전체 | 구형 스키마 정규화 후 학습 데이터 풀 확장 — 단 신규 포맷과 혼합 금지 |

### 제외 (현재 단계)

- `aihub505/` EN 발화: 영어 발음 평가 범위 밖
- `aihub-asia(without_chian_japan)/` TH/AZ/UZ 발화: L1 matcher 미구현 cohort

---

## 5. 미활용 데이터 ROI TOP 3

### 1위: `aihub-china_japan/` 라벨 archive 확보

**임팩트**: ZH(50K) + JA(8K) 음성은 이미 디스크에 있다. 라벨만 없다. ZH/JA 라벨 수신 즉시:
- matcher 23종 중 현재 VI만 검증 가능 → ZH 7종 + JA 8종 추가 검증 가능 (15/23)
- golden manifest에 ZH/JA utterance 추가 → cohort-stratified 회귀 테스트 완성
- 기존 eval 결과(ZH PER 26.7%, JA PER 30.4% — `full_run_stage3_balanced.json`)는 이미 있으나 golden fixture가 VI-only라 매처 검증 루프가 닫히지 않음

**라벨 archive 입수처**: AIHub (https://aihub.or.kr) → 데이터셋 검색 "외국인 한국어 발화 음성" → 해당 데이터셋 상세 → 다운로드 섹션에서 `TL_pronunciation_lab.zip` / `TL_Speech_lab.zip` (중국어/일본어 화자 번들, Training split). 현재 디스크에 있는 `aihub-asia(without_chian_japan)/02.라벨링데이터/` 구조와 동일한 형식이므로 기존 `prepare_aihub_l2.py` 스크립트를 경로 인자만 바꿔 재사용 가능.

> **주의**: `TS_Speech_sound_2.zip` (31 GB) — zipfile 헤더 손상 확인됨. 재다운로드 필요. `TS_Speech_sound_1.zip`은 정상 (58,735 wav 확인).

---

### 2위: `aihub-asia(without_chian_japan)/` Pronunciation 트랙 추출

**임팩트**: Training pronunciation label 508K + val 63K = 571K phoneme-aligned 발화 (VI 168K + ID 235K + MN 28K 등). 이미 디스크에 압축된 상태이며 label zip(836 MB)과 audio zip(266 GB)이 모두 존재.

활용:
- pronunciation 트랙은 phone-level timing 포함 → GOP 기반 scoring calibration 데이터 역할 가능
- 현재 golden에 VI 20발화만 있는 것을 pronunciation-track으로 확장 시 VI matcher 신뢰도 개선
- ID(235K) 발화를 eval 추가 시 ID L1 matcher 설계 단서 확보 (장기 P2)

**필요 스크립트**: 기존 `build_speech_manifest.py` 의 `02.라벨링데이터/Speech/lab/` 경로를 `02.라벨링데이터/pronunciation/lab/` + jamo→K-SAMPA 변환(`compat_jamo.py:aihub_phones_to_ksampa`)으로 변경한 pronunciation-track 전용 builder.

---

### 3위: `aihub505/` ZH/JA label (aihub-china_japan 라벨 입수 불가 시 대체)

**임팩트**: aihub505 label zip에 `3. 일본어.zip`, `4. 중국어.zip` 존재. ZH 75 GB + JA 53 GB 오디오도 보유. 구형 스키마(`JP10QC226_JP0003_*.json`: 세션당 CSV+JSON 파일)지만 `orthographic` 전사가 있으면 Speech WER 계산 가능.

**제약**: 스키마가 신규 배치(아이디 `00067-F-91-VI-A-*` 형식)와 전혀 달라 기존 스크립트 재사용 불가. 별도 파서 작성 필요. 신규 포맷과 데이터 혼합 금지 — 평가 전용으로만 사용.

---

## 6. ZH/JA 라벨 확보 방안

### 현황

| 파일 | 크기 | 상태 |
|---|---|---|
| `aihub-china_japan/Training/01.원천데이터/TS_Speech_sound_1.zip` | 70 GB | 정상. ZH 50,383 + JA 8,352 wav |
| `aihub-china_japan/Training/01.원천데이터/TS_Speech_sound_2.zip` | 31 GB | **헤더 손상** — 재다운로드 필요 |
| `aihub-china_japan/Training/02.라벨링데이터/` | 0 B | **없음** |
| `aihub-china_japan/Validation/` | 0 B | **없음** |

### 입수 방법

AIHub (https://aihub.or.kr) 로그인 후:

1. 검색: **"외국인 한국어 발화 음성"** 또는 데이터셋 번호 확인 (asia 번들 기준 동일 데이터셋의 중국어·일본어 화자 파티션)
2. 다운로드 섹션 → Training split → `02.라벨링데이터` 탭
3. 필요 파일:
   - `TL_pronunciation_lab.zip` — 음소 정렬 라벨 (pronunciation 트랙)
   - `TL_Speech_lab.zip` — 문장 전사 라벨 (speech 트랙)
4. 다운로드 후 `aihub-china_japan/01-1.정식개방데이터/Training/02.라벨링데이터/` 에 위치
5. `TS_Speech_sound_2.zip` 도 재다운로드

라벨 json 포맷이 `aihub-asia(without_chian_japan)` 의 것과 동일 (ID 형식 `NNNNN-G-YY-L1-*`, `RecordingMetadata.phonemic.phones[]` 포함 확인됨). 즉 **기존 `prepare_aihub_l2.py` 를 `--l1 ZH JA --root datasets/aihub-china_japan/` 인자 추가로 바로 재사용** 가능.

---

## 7. 즉시 시작 가능한 활용 작업

### 작업 A — ZH/JA Speech manifest 추출 (라벨 수신 전제)

```
목적: ZH/JA golden utterance 추가 + ZH/JA matcher 검증 루프 닫기
전제: aihub-china_japan TL_Speech_lab.zip + TL_pronunciation_lab.zip 수신 완료
스크립트: packages/asr/scripts/eval_aihub_l2/build_speech_manifest.py 재사용
```

**실행 명세**:
```bash
# 1. 오디오 추출 (read-only 정책으로 현재 금지, 라벨 수신 시 함께 진행)
#    unzip TS_Speech_sound_1.zip -d datasets/aihub-china_japan/extracted/

# 2. Speech manifest 빌드 (ZH+JA)
python packages/asr/scripts/eval_aihub_l2/build_speech_manifest.py \
    --root datasets/aihub_l2_korean \
    --cn_jp_root datasets/aihub-china_japan/extracted \
    --l1_filter ZH JA \
    --out datasets/aihub_l2_korean/manifest_speech_cn_jp.v1.jsonl

# 3. golden manifest 보강
python scripts/build_golden_manifest.py \
    --l2_manifest datasets/aihub_l2_korean/manifest_speech_cn_jp.v1.jsonl \
    --n_l2_per_l1 10 \
    --l1 ZH JA \
    --seed 42 \
    --append data/golden/manifest.jsonl
```

**예상 산출**: ZH 10 + JA 10 = 20 golden utterance 추가 → ZH 7종 + JA 8종 = 15개 L1 matcher 검증 가능.

---

### 작업 B — Pronunciation 트랙 label 탐색 및 VI phoneme-eval 확장

```
목적: aihub-asia pronunciation label(508K)에서 VI phoneme-aligned 레코드 샘플 추출
      → 현재 Speech 트랙(문장 낭독) 외에 단어/어구 단위 발음 평가 데이터 확보
전제: 없음 (aihub-asia label zip은 이미 디스크에 존재)
스크립트: packages/asr/scripts/eval_aihub_l2/build_speech_manifest.py의
          pronunciation 트랙 버전 (현재 없음 — 신규 작성 필요)
```

**신규 스크립트 명세** (`build_pronunciation_manifest.py`):

```python
# 입력: aihub-asia(without_chian_japan)/01-1.정식개방데이터/Training/02.라벨링데이터/TL_pronunciation_lab.zip
# 처리: zip 내 JSON 순회 → RecordingMetadata.phonemic.phones[] → compat_jamo.aihub_phones_to_ksampa()
# 출력: 기존 manifest_speech.v2.jsonl 스키마 + ref_phones 필드 추가
# 필터: l1_code in [VI, ZH, JA] (우선순위 순)
# 주의: wav 경로는 Training/01.원천데이터/pronunciation/sound/<id>.wav (label 기준 상대경로)
#       audio zip(TS_pronunciation_sound_1/2.zip) 미추출 시 wav_exists=False 플래그 단 채 manifest만 생성
```

---

## 8. 평가 활용 매핑 (요청 테이블)

| 데이터 | 학습 활용 (ASR) | 평가 활용 | 컨텐츠 활용 (큐레이션) | 매처 검증 활용 |
|---|---|---|---|---|
| Seoul + Zeroth (combined) | **사용 중** (58K train) | test 4K — 사용 중 | — | native 베이스라인 |
| aihub_l2_korean VI (67K) | 미사용 (평가 전용) | **사용 중** (PER 33.4%) | 회화 컨텐츠 후보 문장 | VI 8종 중 6종 검증 중 |
| aihub-asia pronunciation (508K label) | 미사용 | 즉시 활용 가능 | — | VI matcher 정밀 검증 |
| aihub-china_japan (58K 오디오) | 미사용 | 라벨 수신 후 즉시 | — | ZH 7종 + JA 8종 (라벨 수신 후) |
| aihub505 ZH/JA (스키마 다름) | 미사용 | 스키마 변환 후 | — | ZH/JA 대체 후보 |
| tts_eval (158 케이스) | — | **사용 중** (TTS eval) | G2P 규칙 라이브러리 | — |
| golden (50 발화) | — | **사용 중** (regression) | — | **VI 전용** — ZH/JA 확장 필요 |

---

## 9. 발음 평가 ground truth 현황

현재 **사람이 직접 채점한 MOS/점수 데이터는 없다**. 가장 근접한 것:
- `aihub-asia(without_chian_japan)` pronunciation label의 `recording_level` 필드 (Beginner/Advanced 2단계) — 화자 배경 기반 자기 신고이며 발음 품질 채점이 아님
- `aihub_l2_korean` 의 `proficiency` / `topik_level` — 언어 숙달도 지표이지 발음 점수 아님
- `tts_eval` 케이스들은 정답 발음 규칙(표준 발음법)만 정의, 실제 음성 없음

**결론**: score calibration용 ground truth 수집은 별도 MOS 세션(`generate_mos_session.py` 참조) 필요. 현재 데이터셋에서 직접 추출 불가.

---

*생성: Claude Sonnet 4.6 / 2026-05-18*
