# TTS 모델 평가 프로토콜 (바른발음)

평가 대상 모델·음성 ID는 실험 단계에서 확정한다. 본 문서는 **어떤 축으로 비교하고 어떤 지표로 판단할지**를 고정한다.

## 1. 평가 축

| 축 | 값 |
|---|---|
| 모델 유형 | API 기반 TTS / 오픈소스 TTS |
| 입력 모드 | (A) 문어 원문, (B) g2p 처리 발음형 한글, (C) 자모열 `phoneme_seq` |
| g2p 프론트엔드 | g2pK를 SUT로 취급해 `phoneme_seq`·`pronunciation` 정확도 측정 |
| 어휘 분포 | In-vocab (`is_oov=false`) vs OOV (`is_oov=true`) |

한 번의 실험은 `(모델, 입력모드)` 쌍 단위로 수행하며, 평가 스위트 전체(또는 `priority` 필터 적용본)를 통과시킨다.

## 2. 지표

### 2.1 객관 지표

| 지표 | 측정 방법 |
|---|---|
| ASR-복원 정확도 | TTS 출력 wav → Whisper ASR → 기대 `expected_pronunciation`(복수 variant 중 **최소 거리**) 대비 CER |
| 음소 정확도 | Whisper 출력 텍스트를 자모 분리 후 기대 `phoneme_seq`와 Levenshtein edit distance |
| 규칙 준수율 | `applied_rule_ids`별 pass/fail 집계 — 어느 규칙에 어느 TTS가 약한지 프로파일 |
| 원칙/허용 매치 분포 | 매치된 variant 중 `is_principal=True` 비율 |
| OOV 합성 성공률 | `oov_categories`별 "청취 가능한 수준" 성공률 (객관 CER < 임계치 기준) |

### 2.2 주관 지표 (1인 내부 리뷰어 가정)

- **MOS-자연성**: 5점 척도 (1=부자연스러움, 5=사람 발화 수준).
- **MOS-정확성**: 5점 척도 (1=의도된 발음과 다름, 5=완전 일치).
- 블라인드: 모델명·입력모드 라벨 제거 후 랜덤 순서로 청취.
- 우선 적용 범위: **P0 케이스 전체**(약 46개) + OOV 우선순위 상위 샘플. 1세션 30분 이내 완료 가능.

Inter-rater agreement 섹션은 2인 이상 리뷰어 확장 시 추가한다 (현재 생략).

## 3. 절차

1. `configs/dataset/tts_eval.yaml` 로드 → `TTSTestSuite` 객체.
2. 케이스별로 `(모델, 입력모드)` 쌍에 대해 TTS 합성 → `outputs/tts_eval/<model>/<mode>/<case_id>.wav` 저장 (해당 경로는 `.gitignore` 됨).
3. 각 wav에 대해 Whisper ASR 전사 수행.
4. 전사 결과를 기대 variants와 비교해 객관 지표 계산 (§2.1).
5. P0 및 주요 OOV 샘플에 대해 MOS 청취 (§2.2).
6. 세션 결과를 `reports/tts_eval_<YYYY-MM-DD>.md`에 기록 — 규칙별 실패율, 원칙/허용 매치 분포, MOS 평균, 모델별 장단점.

## 4. 의사결정 기준 (모델 선정)

순차 필터:

1. **P0 규칙 준수율**: `applied_rule_ids`별 실패율이 임계치 이하 (목표: 규칙당 실패율 ≤ 20%).
2. **OOV 치명 실패 없음**: 카테고리당 완전 합성 실패(글자 누락·엉뚱 발음) ≤ 1건.
3. **MOS 자연성**: 평균 ≥ 3.5 / 5.
4. **운영 조건**: 지연, 라이선스, 배포 가능성 (자체 호스팅 가능 여부, 요금 구조).

네 조건을 모두 만족하는 후보 중, **P0 규칙 준수율 + MOS 정확성** 가중 합이 높은 모델을 선정한다.

## 5. 재현성

실험 로그에 필수 기록:

- 모델 명칭·버전 (API: 엔드포인트 + 버전 헤더 / OSS: 리포지토리 commit SHA)
- `voice_id` / speaker 설정
- g2pK 버전 (PyPI 버전 고정)
- Whisper 모델 버전 및 language hint 설정
- 평가 스위트 `name` + `version` (`taxonomy.TAXONOMY_VERSION`)
- seed (TTS가 샘플링을 사용하는 경우)

W&B 연동은 후속 PR에서 `bareun_common.tracking`을 통해 붙인다.

## 6. 산출물

- `configs/experiment/tts_eval_<model>.yaml` — 각 모델용 Hydra 실험 설정 (추가 예정)
- `outputs/tts_eval/` — 합성 wav + ASR 전사 (모두 `.gitignore`)
- `reports/tts_eval_<date>.md` — 사람이 읽는 결과 요약 (tracked)

## 7. 범위 외

- 외국인 학습자 L1 간섭 오류: 별도 브랜치/평가 스위트에서 다룸.
- 운율(억양·강조·포커스): 본 반복에서는 쉼표·마침표 경계까지만. 문장 내 contrastive emphasis 등은 후속.
- 화자 적응·음색 변환: 모델 선정 이후 별도 연구 과제.
