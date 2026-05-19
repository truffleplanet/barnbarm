# AIHub-Asia Pronunciation Track — Manifest 통계 (v1 + v2)

* v1 생성일: 2026-05-18 — VI cohort 단독, 190,032 utt.
* v2 생성일: 2026-05-19 — ZH/JA cohort 통합 후 511,704 utt (§ 9–14 참고).

빌더: `AI/scripts/build_pronunciation_manifest.py`  
출력 (v1, VI only): `AI/datasets/aihub_l2_korean/manifest_pronunciation.v1.jsonl`  
출력 (cn_jp, ZH/JA only): `AI/datasets/aihub_l2_korean/manifest_pronunciation.cnjp.jsonl`  
출력 (v2, VI+ZH+JA 통합): `AI/datasets/aihub_l2_korean/manifest_pronunciation.v2.jsonl`

---

## 1. 데이터 소스

- **원본 zip**: `AI/datasets/aihub-asia(without_chian_japan)/01-1.정식개방데이터/`
  - `Training/02.라벨링데이터/TL_pronunciation_lab.zip` — 508,469 label JSON
  - `Validation/02.라벨링데이터/VL_pronunciation_lab.zip` — 63,558 label JSON
  - `Training/01.원천데이터/TS_pronunciation_sound_{1,2}.zip` — 508,469 wav
  - `Validation/01.원천데이터/VS_pronunciation_sound.zip` — 63,558 wav
- 오디오는 추출하지 않음. `wav` 필드는 `zip://<abs_path>!/<inner>.wav` URI로 기록.

---

## 2. L1 분포 (전체 zip 포함)

`TL_pronunciation_lab.zip` 기준 파일명 L1 코드 분포 (top 10):

| L1 코드 | 언어 | 발화 수 |
|---------|------|---------|
| ID | Indonesian | 235,060 |
| VI | Vietnamese | 168,816 |
| MN | Mongolian | 28,715 |
| AZ | Azerbaijani | 15,793 |
| UZ | Uzbek | 14,055 |
| HY | Armenian | 11,530 |
| KK | Kazakh | 6,445 |
| TH | Thai | 5,893 |
| MY | Burmese | 4,049 |
| HI | Hindi | 4,026 |
| 기타 | — | 24,103 |
| **합계** | | **508,469** |

> **ZH/JA 없음**: 폴더명 `without_chian_japan`대로 중국어·일본어 화자 데이터가 포함되지 않음.  
> 요청 기준(VI/ZH/JA 중) **VI만 포함 가능**. 향후 ID(인도네시아어)나 MN(몽골어) 확장은 `--l1 VI ID MN` 플래그로 즉시 가능.

---

## 3. Manifest v1 통계 (VI only)

현재 `manifest_pronunciation.v1.jsonl`은 VI(Vietnamese) 단일 L1만 포함.

| 항목 | 값 |
|------|---|
| **총 발화 수** | **190,032** |
| train split | 168,816 |
| val split | 21,216 |
| 총 오디오 시간 | 197.4 시간 |
| 발화 평균 길이 | 3.74 초 |
| 총 phoneme 개수 | 2,419,112 |
| 발화당 평균 phoneme 수 | 12.7 |
| **alignment 무결성 위반** (start_ms ≥ end_ms) | **0** |

### 숙련도 분포

| 프로피션시 | 발화 수 |
|-----------|---------|
| Intermediate (B) | 132,222 (69.6%) |
| Advanced (A) | 57,810 (30.4%) |

### TOPIK 레벨 분포

| TOPIK 레벨 | 발화 수 | 비고 |
|-----------|---------|------|
| 0 | 104,199 | 미응시 또는 미기재 |
| 1 | 9,634 |
| 2 | 26,317 |
| 3 | 7,764 |
| 4 | 12,970 |
| 5 | 15,336 |
| 6 | 13,812 |

---

## 4. Speech-Track v2와의 발화 ID 중복

| 항목 | 값 |
|------|---|
| Speech v2 발화 수 | 67,340 |
| Pronunciation v1 발화 수 | 190,032 |
| **ID 중복** | **0 (0.00%)** |

두 트랙은 완전히 별개의 task 코드 체계를 사용함:
- Speech-track: `ATQ`, `LAR`, `SPT`, `EIG`, `PDT` … (자유 발화/읽기/과제)
- Pronunciation-track: `RS`, `RW`, `RP` (문장 읽기/단어 읽기/단어+문장 혼합)

동일 화자(UserID)가 두 트랙에 모두 등장할 수 있지만, 발화 ID는 중복되지 않아 학습 세트 오염 없음.

---

## 5. Phoneme 인벤토리

AIHub 라벨은 **Hangul Compatibility Jamo** (U+3130 블록, flat)로 기록됨.  
`compat_jamo.COMPAT_JAMO_TO_KSAMPA` 테이블로 K-SAMPA 변환:

- 자음 16종 → K-SAMPA onset 기본형 (ㅎ→hh, ㅅ→s0, ㅈ→c0, ㅊ→ch …)
- 모음 21종 → K-SAMPA nucleus (ㅏ→aa, ㅓ→vv, ㅡ→xx …)
- `spn` (spurious noise) → 드롭

매핑 한계: ㅅ/ㅈ/ㅊ/ㅎ의 onset↔coda 구분 정보 소실 (음절 구조 없음). PER 절대치가 약간 부풀려지나 L2 평가 목적에는 충분.

---

## 6. 파일명 및 레코드 스키마

**파일명 패턴**: `NNNNN-G-YY-L1-A-taskID-soundID.json`
- NNNNN: 화자 UserID
- G: 성별 (F/M/O)
- YY: 출생연도 (2자리, 이상치 포함)
- L1: 언어 코드 (2–4자 대문자)
- A: 숙련도 등급 (A=Advanced, B=Intermediate)
- taskID: RS=Sentence read-aloud, RW=Word read-aloud, RP=Word+Sentence
- soundID: 7자리 숫자

**manifest 레코드 예시**:
```json
{
  "id": "00067-F-91-VI-A-RS074-0004334",
  "wav": "zip:///home/.../TS_pronunciation_sound_1.zip!/00067-F-91-VI-A-RS074-0004334.wav",
  "prompt": "오늘 다섯 시에 퇴근하지?",
  "orthographic": "",
  "speaker": "00067",
  "l1": "Vietnamese",
  "l1_code": "VI",
  "proficiency": "Advanced",
  "topik_level": 5,
  "topik_score": 208,
  "duration": 2.73,
  "phoneme_alignment": [
    {"phoneme": "oo", "start_ms": 400, "end_ms": 540},
    {"phoneme": "nn", "start_ms": 540, "end_ms": 630},
    "..."
  ],
  "error_tags": [],
  "eval_scores": {"pronun": 3, "fluency": 4, "comprehend": 4},
  "source": "aihub_pronunciation_v1",
  "split": "train"
}
```

---

## 7. wav 위치 결정 — Streaming 채택 이유

- 오디오 zip 전체 압축 해제 시 디스크 사용량 수백 GB 증가
- `zipfile.ZipFile.read(inner_name)` streaming으로 BytesIO → torchaudio/librosa 직접 로드 가능
- manifest `wav` 필드 = `zip://<abs_path>!/<inner>.wav` URI
- 데이터로더는 URI 파싱 후 `with zipfile.ZipFile(zip_path) as z: data = z.read(inner)` 패턴으로 처리

**streaming 로더 예시**:
```python
import io, zipfile
import torchaudio

def load_wav_from_manifest(wav_uri: str) -> tuple:
    """zip://...!/path.wav URI → (waveform, sample_rate)"""
    assert wav_uri.startswith("zip://"), f"Unknown URI: {wav_uri}"
    zip_path, inner = wav_uri[6:].split("!/", 1)
    with zipfile.ZipFile(zip_path) as z:
        wav_bytes = z.read(inner)
    return torchaudio.load(io.BytesIO(wav_bytes))
```

---

## 8. 다음 단계 권고

### 8.1 GOP Calibration에 phoneme_alignment 활용

현재 `bareun_scoring.confidence.compute_substitution_gop`은 wav2vec2 CTC emission frame
기반 추정으로, frame 경계가 force-align 없이 argmax viterbi로만 결정됨.
`manifest_pronunciation.v1.jsonl`의 `phoneme_alignment`는 AIHub TextGrid 기반
실제 phone timing을 제공하므로:

- **활용 방안**: pronunciation-track의 발화를 모델에 통과시켜 emission logits를 얻고,
  golden timing으로 각 phone frame을 hard-segment 해 GOP를 계산 → 현재 soft-boundary
  추정치와 비교 calibration 가능.
- **작업 범위**: `bareun_scoring`의 `gop.py`에 `forced_boundary_gop()` 함수 추가
  (약 50 LOC), manifest loader 1개 작성. 예상 공수 1–2일.
- **기대 효과**: 특히 짧은 음절(40ms 미만)에서 현재 GOP가 boundary 오염으로 부풀려지는
  문제를 줄일 수 있음.

### 8.2 B-1 Fine-tune 재고

pronunciation-track 190K 발화를 phoneme-level 학습 데이터로 추가하면 wav2vec2 ASR
모델 단계에서 개선 가능. 단, **AIHub 라이선스(연구 목적만 허용)** 확인 필요:
- 기존 실험 계획(c→b→a 순서)의 Stage B-2 이후로 postpone 권장
- 라이선스 검토 후 허용된다면 `--l1 VI ID MN`으로 cohort 즉시 확장 가능 (VI+ID+MN = 432K 발화)

### 8.3 Eval 확장 — phoneme timing 정확도 평가

현재 golden manifest는 word-level 참조만 포함. pronunciation-track val split(21,216 utt)을
golden reference로 추가하면:

- **phoneme boundary 정확도** (ms 단위 frame error) 측정 가능
- **phone error rate (PER)** 를 reference timing에 정렬해 계산 → 기존 CTC argmax PER보다 신뢰도 높음
- `build_golden_manifest.py`에 `--include-pronunciation-track` 플래그 추가로 통합 가능 (예상 0.5일)

---

## 9. v2 (ZH/JA 통합) — 2026-05-19

### 9.1 데이터 소스 추가

* **새 archive 위치**: `AI/datasets/aihub-china_japan/01-1.정식개방데이터/`
  - `Training/02.라벨링데이터/TL_pronunciation_lab.zip` — 286,560 label JSON
  - `Validation/02.라벨링데이터/VL_pronunciation_lab.zip` — 35,820 label JSON
  - `Training/01.원천데이터/TS_pronunciation_sound_{1,2}.zip` — 286,560 wav (60.7 GB)
  - `Validation/01.원천데이터/VS_pronunciation_sound.zip` — 35,820 wav (7.6 GB)
* `zipfile.testzip()` 무결성 검사 통과 (label/소형 audio zip은 full CRC,
  60+ GB audio zip은 header + spot-check 5종).

### 9.2 v2 통계 (VI + ZH + JA)

`manifest_pronunciation.v2.jsonl` = v1 + cnjp 단순 concat.

| L1 | utterances | hours | speakers | avg phonemes/utt |
|---|---:|---:|---:|---:|
| VI | 190,032 | 197.38 | 1,068 | 12.73 |
| ZH | 198,500 | 213.32 | 1,117 | 13.55 |
| JA | 123,172 | 130.08 | 709 | 12.92 |
| **합계** | **511,704** | **540.78** | **2,894** | — |

split 분포: train 454,738 / val 56,966.

**Alignment 무결성 위반 (start_ms ≥ end_ms)**: 모든 L1 0건 — phonemic timing 신뢰 가능.

### 9.3 Proficiency 분포 (per L1)

pronunciation-track 의 proficiency 는 filename `A`/`B` 코드에서 파생 (Advanced/Intermediate).
speech-track 처럼 Beginner/Fluent 가 존재하지 않음.

| L1 | Intermediate (B) | Advanced (A) |
|---|---:|---:|
| VI | 132,222 (69.6%) | 57,810 (30.4%) |
| ZH | 58,935 (29.7%) | **139,565 (70.3%)** |
| JA | 68,710 (55.8%) | 54,462 (44.2%) |

ZH 는 Advanced 비중이 70% — VI 와 반대 분포. 학습 mix 설계에서 advanced
화자의 phoneme alignment 다양성을 보강.

### 9.4 TOPIK Level 분포 (per L1)

| L1 | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| VI | 104,199 | 9,634 | 26,317 | 7,764 | 12,970 | 15,336 | 13,812 |
| ZH | 45,646 | 2,346 | 7,281 | 9,906 | 20,274 | 28,721 | **84,326** |
| JA | 48,721 | 11,990 | 9,550 | 7,825 | 9,007 | 11,402 | 24,677 |

ZH 의 TOPIK 6 (84K) 가 압도적 — speech-track 과 일치하는 패턴.

### 9.5 ZH/JA Phoneme 분포 (top-10)

`compat_jamo` → K-SAMPA 변환 결과:

| K-SAMPA | VI | ZH | JA |
|---|---:|---:|---:|
| aa | 267,197 | 306,695 | 177,503 |
| nn | 200,469 | 235,989 | 134,966 |
| ii | 205,440 | 225,291 | 134,371 |
| ll | 163,173 | 190,578 | 109,223 |
| k0 | 161,535 | 174,286 | 105,327 |
| vv | 124,809 | 127,177 | 79,866 |
| xx | 114,612 | 136,337 | 77,116 |
| mm | 109,963 | 116,374 | 70,900 |
| c0 | 100,835 | 108,597 | 65,374 |
| ee | 94,265 | 105,756 | 62,231 |

* L1 간 phoneme rank 동일 (aa > nn > ii > ll > k0 > vv > xx > mm > c0 > ee).
* 한국어 ground truth 가 동일하므로 phoneme 분포는 cohort 크기에 비례 — VI/ZH/JA inventory mismatch 없음.

### 9.6 ZH/JA Error tags (top-10, AIHub 라벨 기준)

ZH cohort:

| 태그 | 빈도 |
|---|---:|
| 종성 | 29,844 |
| 초성 | 22,815 |
| 모음오류 | 12,422 |
| 기타 | 9,131 |
| 경음화 | 8,850 |
| 반복 | 7,197 |
| 비음화 | 6,770 |
| 격음화 | 3,277 |
| 연음규칙 | 3,016 |
| 유음화 | 2,872 |

JA cohort:

| 태그 | 빈도 |
|---|---:|
| 종성 | 14,504 |
| 초성 | 12,361 |
| 모음오류 | 9,589 |
| 기타 | 5,304 |
| 반복 | 4,961 |
| 경음화 | 4,555 |
| 비음화 | 3,224 |
| 격음화 | 3,155 |
| 유음화 | 1,281 |
| ㄴ-첨가 | 843 |

VI cohort 비교 (참고):

| 태그 | VI |
|---|---:|
| 초성 | 29,954 |
| 종성 | 21,420 |
| 모음오류 | 11,971 |
| 경음화 | 8,069 |
| 비음화 | 7,523 |

**L1 간 차이**: VI 는 초성 > 종성, ZH/JA 는 종성 > 초성. 일치하는 직관 —
중국어/일본어 모어 화자에게 한국어 받침이 더 어려운 영역. 매처 시그니처
설계 시 cohort-prior 로 활용 가능 (`ZH_CODA_*` 시그니처에 가중치 ↑).

### 9.7 PronunProfEval 분포 (per L1, AIHub 라벨러 평가 0–5)

| 점수 | VI | ZH | JA |
|---:|---:|---:|---:|
| 0 | 55 | 39 | 4 |
| 1 | 9,595 | 8,292 | 3,335 |
| 2 | 35,534 | 26,961 | 16,783 |
| 3 | 68,217 | 55,717 | 42,541 |
| 4 | 63,780 | 76,989 | 50,645 |
| 5 | 12,851 | 30,502 | 9,864 |

ZH 는 PronunProfEval 4–5 (총 107K, 54%) 가 다수. JA 는 3–4 가 78%로 집중.
VI 는 3–4 비중이 가장 크고 (132K, 69%), 5점 비중은 가장 작음 (6.7%).

### 9.8 Speech v3 와의 발화 ID 중복

| 항목 | VI | ZH | JA |
|---|---:|---:|---:|
| Speech v3 utt | 67,340 | 72,097 | 43,098 |
| Pronunciation v2 utt | 190,032 | 198,500 | 123,172 |
| **ID 중복** | **0** | **0** | **0** |

speech vs pronunciation 의 task 코드 (`ATQ/LAR/SPT/...` vs `RS/RW/RP`)
구분 덕에 ID 공간 disjoint. 모든 L1 cohort 에 대해 동일.

### 9.9 inner-name 슬래시 convention

AIHub zip 의 namelist 가 `/<id>.wav` 형식. URI 는 `zip://<abs>!/<inner>`
로 inner 가 leading slash 없음. 로더 권장 패턴:

```python
try:
    raw = z.read("/" + inner)
except KeyError:
    raw = z.read(inner)
```

VI v1 manifest 도 동일 convention — pronunciation v1 의 URI 가
`z.read(inner)` 단독으론 동작 안 함이지만 try-both 패턴이면 호환.

### 9.10 v2 파일 위치 요약

| 파일 | 크기 | 비고 |
|---|---:|---|
| `manifest_pronunciation.v1.jsonl` | ~230 MB | VI only, 유지 |
| `manifest_pronunciation.cnjp.jsonl` | ~390 MB | ZH/JA only |
| `manifest_pronunciation.v2.jsonl` | ~620 MB | v1 + cnjp 단순 concat |

### 9.11 다음 단계 제안

1. **B-3 forced-boundary GOP sweep** 을 ZH/JA 로 확장.
   - 현재 sweep 은 VI val (21,216 utt) 만 — `manifest_pronunciation.v2.jsonl`
     의 cn_jp val 슬라이스 (35,750 utt) 를 함께 평가하면 L1-stratified
     GOP calibration 가능.
2. **L1 별 phoneme bias 분석**:
   - error_tags 분포가 cohort 마다 다르므로 (§9.6) GOP threshold 를
     L1 별로 분리하는 sweep B-2 변형 후속 검토.
3. **시나리오 큐레이션 V7 SQL 백필**:
   - 직전 V5 SQL 의 `target_l1` 백필이 ZH 5건 / JA 2건으로 빈약.
   - v2 manifest 의 error_tags TOP 10 (§9.6) 을 시드로 scenario 추가
     큐레이션 권고. 코드 변경은 후속 task.
