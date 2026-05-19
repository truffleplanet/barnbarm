# Track-Z — Motor instruction wording (2026-05-19)

## 1. 개요

학습자 피드백을 "ㅎ을 ㄱ로 발음했어요" 수준에서 **"어떻게 발음하라"** 행동 안내
까지 받을 수 있도록, `bareun_feedback`이 산출하는 모든 메시지에 입 모양 / 혀 위치
/ 호기 / 행동 유도 중 하나 이상의 motor cue를 포함하도록 wording을 재작성했다.

### 사용자 의도

> "이전에 사용자에게 입을 더 벌려라, 어떤식으로 발음해라 등등 피드백을 주고
> 싶었거든... 이게 임팩트가 큰 차원일것같은데... 사용자가 이전보다 구체적인
> 안내를 받는 정도로 한번 구현해보자"

### 핵심 원칙

- 음향 feature 분석(formant, VOT, F0 등) 없이 **enum-rule** + L1 deterministic
  매핑만으로 진행. 학습자-specific 진단("당신은 입을 덜 벌렸어요")은 본 트랙
  범위 밖.
- doc 기반 일반 motor instruction을 baseline 으로 채택, L1 매처 wording은
  contrastive 차원으로 강화.
- 학습자 친화 톤 — 짧은 2문장, 행동 유도, 모욕적 wording 금지.

## 2. 톤 가이드

| 항목 | 규칙 |
|---|---|
| 길이 | 한국어 2 문장 이내 |
| 1번째 문장 | 진단 — "ㄹ 받침이 약하게 들렸어요" |
| 2번째 문장 | 행동 유도 + motor cue — "혀끝을 윗니 뒤 잇몸에 대고 떼지 않은 채 멈춰 보세요" |
| 금지 어휘 | "틀렸다", "잘못됐다", "외국인스럽다" 등 부정·모욕적 wording |
| 음향 단서 | VOT / F0 / formant / posterior 등 학습자가 행동으로 풀 수 없는 지표 노출 X |
| 전문 용어 | "권설음", "측음", "무성무기음" 등은 거의 회피 — "혀를 말지 마세요", "혀끝을 가볍게 한 번 두드리세요" 같은 손가락으로 짚을 수 있는 표현 |
| 학습자 행동 cue | "거울 보고 입 모양 확인", "손바닥을 입 앞에 대고 입김 확인", "손가락을 턱 아래에 대고 벌림 확인" 등 즉시 실행 가능한 행동 |

FE 디자인 참고 — `FE/bareunbaleum/features/articulation/data/phoneme-guides.ts`
이 같은 톤을 establish 했으므로 그 패턴을 그대로 차용했다.

## 3. 우선순위 (`builder._pick_template`)

```
1. L1_MESSAGES[l1_signature]              — L1 매처 hit; 가장 contrastive
2. LOW_CONFIDENCE_L1_MESSAGES / LOW_CONFIDENCE_MESSAGES
                                           — Track-W foreignness signal
3. PROCESS_MESSAGES[phonological_process]  — 음운 규칙 미적용
4. PAIR_MOTOR_MESSAGES[(canon, realized)]  — ★ Track-Z 신규: raw 음소 페어
5. GENERIC_MESSAGES[(domain, form)]        — 최종 fallback (Domain×Form)
```

신규 4번 단계는 **L1 시그니처도 음운 규칙도 매칭되지 않은 경우** 학습자가
일반 fallback ("정확한 자음을 다시 시도해 보세요") 대신 음소 페어별 구체적인
motor cue를 받도록 한다. (canon, realized) 또는 (canon, None) 키.

## 4. 매핑 통계

| 카테고리 | 항목 수 | 비고 |
|---|---:|---|
| `L1_MESSAGES` (ZH/JA/VI base + cycle expansions) | 46 | ZH 16 / JA 16 / VI 14. prosody 시그니처 3종 (`ZH_TONAL_INTERFERENCE`, `JA_MORA_TIMING`, `VI_TONAL_INTERFERENCE`) 은 음향 단서 없이 motor cue가 부적합하여 의도적 제외 |
| `PROCESS_MESSAGES` (음운 변동) | 14 | 비음화, 격음화, 평음화, 연음, ㄴ첨가, ㅎ탈락, 경음화 5종(파열음 / 어간 / 한자어 / 관형사형 / 합성어), 구개음화, 유음화, 음절말 평파열음화, 겹받침 단순화 — 전 enum 커버 |
| `GENERIC_MESSAGES` (Domain×Form fallback) | 22 | 5 도메인 × 4 form (prosody는 2 form), Track-W LOW_CONFIDENCE 별도 |
| `PAIR_MOTOR_MESSAGES` (Track-Z 신규) | 57 | 자음 28 + 모음 22 + 받침 탈락 7 |
| `LOW_CONFIDENCE_MESSAGES` (Track-W 기본) | 2 | LOW / VERY_LOW 밴드 |
| `LOW_CONFIDENCE_L1_MESSAGES` (Track-Z 신규) | 6 | (ZH / JA / VI) × (LOW / VERY_LOW) — 모국어 별 일반 흐림 패턴 hint |

### `PAIR_MOTOR_MESSAGES` 음운적 그룹

| 그룹 | 항목 수 | 매핑 |
|---|---:|---|
| Laryngeal 3-way (평·경·격) | 16 | 평→격 / 평→경 / 격→평 / 경→평 각 4개 (k/t/p/c 4 위치) |
| 마찰음 긴장 (ㅅ↔ㅆ) | 2 | ss↔s0 양방향 |
| 유음·비음 (ㄹ↔ㄴ) | 2 | ll↔nn 양방향 |
| 받침 비음 (ㄴ/ㅁ/ㅇ) | 6 | 3 위치 양방향 6 페어 |
| 모음 단모음 contrasts | 12 | ㅓ↔ㅗ / ㅡ↔ㅜ / ㅓ↔ㅡ / ㅏ↔ㅔ / ㅗ↔ㅜ / ㅔ↔ㅣ 6쌍 양방향 |
| 이중모음 → 단모음 활음 탈락 | 10 | ya/yv/yo/yu/wa/wi/xi/wv/we/xi(→uu) — 시작 입 모양 + 도착 입 모양 명시 |
| 받침 탈락 (canon, None) | 7 | ㄱ/ㄷ/ㅂ/ㄹ/ㄴ/ㅁ/ㅇ 모든 받침 |
| ㅎ 어두 substitution | 2 | hh→k0 / hh→kh |

## 5. 변경 항목

### 5.1 `AI/packages/feedback/src/bareun_feedback/templates.py`

- **L1_MESSAGES (46건)** — 기존 모든 시그니처의 wording을 motor cue 포함 형태로
  재작성. 비교 진단 + 거울/손바닥/혀끝 손가락 cue.
- **PROCESS_MESSAGES (14건)** — 표기↔표면형 차이 설명에 받침 자리 / 콧길 /
  입김 cue 추가.
- **GENERIC_MESSAGES (22건)** — 5 도메인 × form 매트릭스. fallback 도 "거울로
  입 모양 확인" / "받침 자리에서 그대로 멈춤" 같은 즉시 실행 가능한 행동 cue.
- **PAIR_MOTOR_MESSAGES (신규, 57건)** — `dict[tuple[str, str | None], str]`.
  K-SAMPA canon ↔ realized 쌍별 일반 motor cue. L1 매처가 비커버 한 경우의
  fallback 으로 builder 가 사용.
- **LOW_CONFIDENCE_MESSAGES (2건)** — Track-W base 메시지에 거울 / 입 벌림 cue
  추가.
- **LOW_CONFIDENCE_L1_MESSAGES (신규, 6건)** — `(L1 NationalCode, ConfidenceBand)`
  키 (CHINA/JAPAN/VIETNAM × LOW/VERY_LOW). 학습자 모국어 별 일반 흐림 패턴 hint
  (ZH=입김+입술 모양, JA=받침 정지+모음 첨가 차단, VI=받침 ㄹ+경음).

### 5.2 `AI/packages/feedback/src/bareun_feedback/builder.py`

- `_pick_template` signature 에 `op` 인자 추가 (`err.op`). 우선순위 4번 단계
  (`PAIR_MOTOR_MESSAGES` 라우팅) 에 (canon, realized) 페어 키가 필요.
- 우선순위 PROCESS → PAIR_MOTOR → GENERIC 순으로 fallthrough.

### 5.3 테스트

- `AI/packages/feedback/tests/test_motor_wording.py` (신규):
  - `PAIR_MOTOR_MESSAGES` 의 모든 엔트리에 대한 정적 톤 가드 (parametrize):
    2문장 이내, 모욕적/전문 jargon wording 없음, motor cue 명시.
  - `PAIR_MOTOR_MESSAGES` 라우팅 검증 (3건) — 자음 / 모음 / 받침 탈락.
  - `LOW_CONFIDENCE_L1_MESSAGES` overlay 진입 검증 (3건) — CHINA LOW /
    VIETNAM VERY_LOW / unknown L1 fallback.
  - 우선순위 검증 — L1 시그니처 > PAIR_MOTOR (같은 음소 페어 케이스).
- `test_builder.py::test_l1_signature_message_picks_targeted_template`,
  `test_low_confidence_feedback.py::test_l1_signature_takes_priority_over_low_confidence_wording`
  — 기존 wording assert 가 새 motor copy 와 잘 맞도록 갱신.

## 6. 회귀

| 패키지 | 결과 |
|---|---|
| `AI/packages/feedback` | 152 passed |
| `AI/packages/scoring` | 656 passed, 2 failed (`test_scoring_result` g2pk2 module missing — pre-existing 환경 이슈, develop baseline 에서도 동일) |
| `BE/speech-worker` (env-stable subset) | 138 passed |

회귀 영향 없음. AI/packages 전체 808 passed.

## 7. 한계

- **음향 진단 없음** — 학습자-specific "당신이 입을 덜 벌렸어요" 처럼 본인 산출
  과 표준 사이의 거리를 측정하는 진단은 본 트랙 범위 밖. doc 기반 일반 motor
  instruction 만 채택.
- **L1 × enum 매트릭스 비완전** — 각 L1 시그니처 별 wording 은 1건, 모든
  PhonologicalProcess × L1 조합을 다 채우지 않았다. 빈도 패턴 (n=500 cohort
  미커버 통계) 기반 우선순위로만 작성. 추가 expansion 은 후속 트랙.
- **음성학자 검수 + 학습자 dogfood 미진** — 본 트랙은 wording baseline 까지.
  Phase 2 에서 음성학자 검수 / 학습자 A/B 응답으로 가치 검증 필요.
- **Prosody 3종 (`*_TONAL_INTERFERENCE`, `JA_MORA_TIMING`) 제외** — 음향
  feature 없이 motor cue 를 의미 있게 제공할 수 없어 의도적 미커버. tone /
  timing 차원 진단은 별도 트랙으로 분리되어야 한다.
- **K-SAMPA 단위** — 한국어 음운 변동 (예: ㄹ↔ㄴ 유음화 / ㅎ + ㄱ 격음화) 이
  연속된 두 음절에 걸친 경우, 매핑은 첫 음절 위치 기준으로 한정. 두 음절 모두
  강조하는 cue 는 process wording 단계에서만.

## 8. 후속

- **Phase 2 음향 feature 진단** — formant analysis 또는 GOP 페어 비교로 학습자
  실제 산출의 입 모양 / 벌림 / 호기 측정 후 specific wording. 본 트랙 wording
  은 그때 fallback / baseline 으로 retain.
- **음성학자 검수** — 톤·기술적 정확성. K-SLA(L2 한국어) 발음 교육 경험 있는
  음성학자 1~2명 review.
- **학습자 dogfood** — ZH/JA/VI 각 N≥5 학습자 발음 + 피드백 응답 → 행동 변화
  / 수용도 측정.
- **L1 × enum 매트릭스 확장** — 빈도 패턴 외 cohort 별 미커버 case 보충
  (n=500 분석 outputs 와 함께).

## 9. 관련 파일

- `AI/packages/feedback/src/bareun_feedback/templates.py` — 모든 wording 테이블
- `AI/packages/feedback/src/bareun_feedback/builder.py` — `_pick_template` 우선순위
- `AI/packages/feedback/tests/test_motor_wording.py` — 정적 톤 가드 + 라우팅 회귀
- `AI/docs/음운변화, 조음장애 유형 정의.md` — enum 별 음성학적 근거
- `FE/bareunbaleum/features/articulation/data/phoneme-guides.ts` — 톤 establish
- `AI/docs/foreignness-signal-2026-05-19.md` — Track-W LOW_CONFIDENCE 흐름
