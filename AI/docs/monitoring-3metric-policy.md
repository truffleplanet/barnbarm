# 3-Metric Frame 모니터링 정책

**작성일**: 2026-05-19  
**근거**: `AI/docs/gop-realogit-sweep-2026-05-19.md` §6  
**담당 스크립트**: `AI/scripts/monitoring_3metric_daily.py`  
**인프라 설정**: `Infra/monitoring/cron/3metric-daily.sh` (또는 docker-compose scheduler 서비스)

---

## 1. 왜 단일 native_FP_rate 를 교체했는가

GOP 실측 sweep (`gop-realogit-sweep-2026-05-19`) 결과, `native_FP_rate` 단일 지표는 세 가지
독립적 효과를 혼합하고 있었다:

| 효과 | 설명 |
|---|---|
| 실제 over-surfacing | native 화자에게 불필요한 피드백 노출 |
| 정당한 변이 억압 | 연음/방언/동화 등 descriptively 합당한 실현형을 오류로 처리 |
| L2 recall 붕괴 | `l1_only` 정책에서 L2 utterance의 100% 침묵 (cure worse than disease) |

세 지표를 분리하면 정책 회귀를 *방향까지* 진단할 수 있다.

---

## 2. 3-지표 정의

| 지표 | 수식 | 측정 대상 | 건강한 방향 |
|---|---|---|---|
| `native_surface_rate` | `Σ(surfaced messages) / N_native` | native utterance 슬라이스 | 낮을수록 좋음 |
| `L2_recall` | `count(N_surfaced ≥ 1) / N_L2` | L2 utterance 슬라이스 | 높을수록 좋음 |
| `L2_silence_rate` | `count(N_surfaced = 0) / N_L2` | L2 utterance 슬라이스 | 낮을수록 좋음 |

참고: `L2_recall + L2_silence_rate = 1.0` (항등식).

현재 운영 기준값 (`surface_policy=all`, `min_posterior=0.20`):

| 지표 | 현재값 (sweep 기준) | 기준 데이터 |
|---|---|---|
| `native_surface_rate` | 1.70 msg/utt | 1500 native utts (2026-05-19) |
| `L2_recall` | 69.4% | 1500 L2 utts (ZH/JA/VI 각 500) |
| `L2_silence_rate` | 30.6% | 동상 |

---

## 3. Alert 임계값

### 3-1. Absolute threshold alert

| 지표 | 경고(Warning) | 심각(Critical) |
|---|---|---|
| `native_surface_rate` | > 2.5 msg/utt | > 4.0 msg/utt |
| `L2_recall` | < 60% | < 45% |
| `L2_silence_rate` | > 40% | > 55% |

**근거**:
- `native_surface_rate > 4.0`: sweep에서 `surface_policy=all`로도 1.70이었으므로 2.5×배 상승은 과도한 피드백을 의미.
- `L2_recall < 45%`: sweep의 `l1_only` 정책 시 0%까지 떨어졌으므로 45%는 "절반 이상 작동 불능"의 경계.
- `L2_silence_rate > 55%`: `l1_only` 수준(`=100%`)의 절반을 넘기면 회귀가 시작된 것으로 간주.

### 3-2. Relative threshold alert (7일 롤링 평균 대비)

| 지표 | 경고 조건 |
|---|---|
| `native_surface_rate` | 7일 평균보다 **+1.0 이상** 상승 |
| `L2_recall` | 7일 평균보다 **-7pp 이상** 하락 |
| `L2_silence_rate` | 7일 평균보다 **+5pp 이상** 상승 |

7일 롤링 평균은 Grafana `avg_over_time(metric[7d])` 식으로 표현.

**비율 기반 alert 예시 (PromQL)**:

```promql
# L2_silence_rate 7일 평균 대비 +5pp 이상 상승
(
  bareun_l2_silence_rate{slice="L2:ALL", surface_policy="all"}
  - avg_over_time(bareun_l2_silence_rate{slice="L2:ALL", surface_policy="all"}[7d] offset 1d)
) > 0.05

# L2_recall 7일 평균 대비 -7pp 이상 하락
(
  avg_over_time(bareun_l2_recall{slice="L2:ALL", surface_policy="all"}[7d] offset 1d)
  - bareun_l2_recall{slice="L2:ALL", surface_policy="all"}
) > 0.07

# native_surface_rate 절대 임계 (Critical)
bareun_native_surface_rate{slice="native", surface_policy="all"} > 4.0
```

---

## 4. Prometheus 메트릭 목록

스크립트가 방출하는 메트릭 (`Infra/monitoring/prometheus/prometheus.yml`에 pushgateway 또는
textfile job 추가 필요):

| 메트릭명 | 타입 | 레이블 | 설명 |
|---|---|---|---|
| `bareun_native_surface_rate` | gauge | `slice`, `surface_policy`, `run_date` | native 슬라이스 평균 메시지 수/utt |
| `bareun_l2_recall` | gauge | 동상 | L2 슬라이스 메시지 ≥1 비율 |
| `bareun_l2_silence_rate` | gauge | 동상 | L2 슬라이스 메시지 = 0 비율 |
| `bareun_avg_per` | gauge | 동상 | 슬라이스 평균 PER |
| `bareun_skipped_rate` | gauge | 동상 | skip(길이 이탈 등) 비율 |
| `bareun_3metric_n_utts` | gauge | 동상 | 슬라이스 utterance 수 |
| `bareun_native_std_violation_rate` | gauge | 동상 | native 메시지 중 standard_violation 비율 |
| `bareun_native_nonstandard_variation_rate` | gauge | 동상 | native 메시지 중 nonstandard_variation 비율 |
| `bareun_native_system_error_rate` | gauge | 동상 | native 메시지 중 system_error 비율 |

---

## 5. 실행 주기 및 조건

- **주기**: 매일 04:00 KST (UTC 19:00 전일)
- **실행 환경**: Monitoring VM (GCP) — GPU 없음; ASR cache warm 상태에서 CPU only로 실행
- **cache cold 시**: 별도로 RunPod L4에서 cache warm-up 먼저 실행 후 결과 파일을 Monitoring VM으로 복사
- **소요 시간 (cache warm)**: ~30초 이내 (golden manifest 기준)
- **실패 처리**: cron이 exit code != 0 반환 시 메일 또는 슬랙 알림; Prometheus scrape miss도 별도 alert

---

## 6. 회귀 응답 절차

| 단계 | 조건 | 조치 |
|---|---|---|
| 1 | Warning 1회 | Slack 알림 → 담당자 확인 |
| 2 | Warning 2일 연속 또는 Critical 1회 | 긴급 분석 → `scripts/gop_realogit_sweep.py` 재실행 |
| 3 | Critical + L2_recall < 45% | 즉시 BE 팀에 `surface_policy` 롤백 검토 요청 |
| 4 | 원인 미확인 48시간 | 이전 안정 checkpoint로 ASR 롤백 |

---

## 7. 보조 보조 지표 (native sub-classification)

`native_surface_rate` 경고 시, sub-classification 지표로 원인을 구분:

| 상황 | 주요 지표 | 판단 |
|---|---|---|
| `std_violation_rate` 상승 | 실제 오류 증가 → ASR/G2P 회귀 가능성 |
| `nonstandard_variation_rate` 상승 | variation suppression 테이블 미갱신 |
| `system_error_rate` 상승 | ASR mis-recognition 증가 → 모델 회귀 |

---

## 8. Grafana 대시보드 패널 권장 구성

1. **Time series**: `bareun_l2_recall` + `bareun_l2_silence_rate` (dual Y-axis)
2. **Stat panel**: 오늘 `native_surface_rate` (단일 숫자, 7일 평균과 비교)
3. **Table**: per-slice 현황 (`L2:ZH`, `L2:JA`, `L2:VI`, `native`)
4. **Alert annotations**: PromQL 기반 alert 발화 시점 자동 표시
