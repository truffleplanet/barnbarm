# Eval Artifacts — 보존용 실험 산출물

`AI/outputs/`·`AI/data/`(둘 다 gitignored)에서 추려낸, **재현·인용 가치가 있는 소형 산출물** 모음입니다. 대용량 가중치(`.safetensors` — 모델은 HuggingFace), raw 오디오, 대용량 manifest, logits 캐시(`.pkl`)는 제외했습니다. 전체 실험 추적은 W&B `kangseunghun9927-sw-/barnbarm`.

## asr-eval/ — ASR 모델 평가 (validation PER, source×tier stratified)

| 파일 | 모델 | 핵심 수치 |
|---|---|---|
| `v2-multilingual_eval_results.json` | **배포 v2** (Native + AIHub L2 다국어 VI/ZH/JA) | **val PER 4.13%** (seoul 9.56 / zeroth 1.46) |
| `v1-vimix_eval_results.json` | v1 (Native + AIHub VI) | val PER 4.24% |
| `stage3-seoul-zeroth_eval_results.json` | 구버전 (Native only) | val PER 4.63% |
| `stage7_*.json` | LM rescoring sweep | test PER 7.07% (beam+LM, α=0.3) |

원본: `AI/outputs/2026-05-19/20-42-03`, `11-28-18`, `2026-05-07/10-51-08`, `stage7/`

## gop-calibration/ — GOP 임계값 캘리브레이션
음소별 native GOP ratio 분포(`distributions.json`)와 사람이 읽는 임계값 표(`report.md`), 그리고 3지표(native_surface / L2_recall / L2_silence) 검증(`realogit-3metric_summary.json`). 원본: `AI/outputs/gop-threshold-calibration-2026-05-19`, `gop-realogit-sweep-2026-05-19`.

## matcher-recall/ — L1 발음 매처 recall smoke (VI/ZH/JA, n=50)
AIHub L2 manifest(`aihub_l2_korean/manifest_speech.v3`) 기반 L1별 매처 recall 검증 메타. 원본: `AI/outputs/{vi,zh,ja}-matcher-recall-smoke*/`.

## demo/ — 시연 플로우 검증
큐레이션 30 케이스 hit_rate 100%, native FP 0%. 원본: `AI/outputs/demo-eval/`.

## aihub-l2-eval/ — L2 발음 평가
음소 오류 태그별 lift/TPR/FPR, Whisper WER baseline(L1/proficiency별), v1 L2 전체 평가. 원본: `AI/outputs/eval_aihub_l2/`.

## dataset-meta/ — 학습 데이터셋 정의
39-entry K-SAMPA `vocab.json`, split 통계(`split_summary.json`: train 58,235 / val 6,144 / test 4,353, speaker-disjoint), 음소 인벤토리(`phonemes.txt`), Zeroth 통계(`inventory_summary.json`). 원본: `AI/data/dataset_build/artifacts/`.

## diagnosis/ — 디코딩 진단
CTC blank penalty sweep(최적 penalty=0), English L1 false-positive audit(surface=l1_only → 0 FP). 원본: `AI/outputs/asr_diagnosis/`, `audit/`.
