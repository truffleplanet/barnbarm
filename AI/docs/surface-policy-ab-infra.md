# surface_policy A/B infrastructure (2026-05-19)

**Branch**: `BE/Feat/gop-forced-and-ab-infra`
**Owner**: speech-worker + core-service
**Status**: infrastructure landed; A/B disabled by default (no behaviour change until `SURFACE_POLICY_AB_ENABLED=true`).

## 1. Why

S1 set the production default to `surface_policy=all` based on the
`gop-realogit-sweep-2026-05-19` qualitative review (n=100 native-surfaced
messages, 77% `standard_violation`, only 3% `system_error`). That review
was a calibration step — not a decision over the long run. To know whether
`all` is actually better than the previous default `l1_plus_process` (the
WS1 behaviour) we need a continuously running comparison rather than
another offline sweep.

This document describes the request-level split now wired into speech-worker
and the bookmark-save reward signal stitched through core-service so the
result is queryable from a single SQL.

## 2. Split decision

| | mode |
| --- | --- |
| Bucket A | `surface_policy=all` (current default — wording-branching, every diagnosed error surfaces) |
| Bucket B | `surface_policy=l1_plus_process` (legacy WS1 — L1 + process-level matches only) |

We deliberately do **not** A/B `l1_only` against anything: the
`gop-realogit-sweep` showed `l1_only` silences 100% of L2 utterances in
this checkpoint, i.e. negative recall vs. `all`. Putting it on the menu
would shift live users into a definitely-worse policy for the chance of
discovering nothing useful. `l1_plus_process` is the only policy that
might plausibly compete with `all` on a save-rate metric.

Override via env (`BE/speech-worker/app/config/settings.py`):

```env
SURFACE_POLICY_AB_ENABLED=true
SURFACE_POLICY_AB_MODE_A=all
SURFACE_POLICY_AB_MODE_B=l1_plus_process
```

## 3. Split policy

* The bucket is keyed by **`jobId`** — every speech request carries one
  and it is constant across retries for a given utterance. We chose `jobId`
  over `userId` for two reasons:
  * users may not be authenticated for every speech request (placement-test
    flow) — `userId` would force us to drop a non-trivial fraction;
  * within-user contamination across utterances is fine for this experiment:
    the reward signal (bookmark) is per-utterance, not per-user.
* Hash: `blake2b(jobId.utf-8)[:8] → int`. We deliberately avoid Python's
  `hash()` (per-process PYTHONHASHSEED salt) so the bucket is stable across
  worker restarts and processes — the histogram you see in Prometheus and
  the bucket label persisted on `user_practices.ab_bucket` must agree.
* Distribution: 50/50 modulo 2 of the hash. Verified empirically by
  `test_surface_policy_ab.py::TestAbBucketHelper::test_distribution_roughly_50_50`
  to land within ±3 % over 2 000 synthetic `jobId`s.
* When the env var is `false` (the default), every utterance receives
  `ab_bucket="off"` and the static `settings.surface_policy` is applied
  — preserving the pre-A/B path exactly.

## 4. Plumbing

```
                                                                    ┌────────────────────────┐
            jobId hash                                              │ user_practices         │
   speech-worker ───────────────► SpeechResponse.abBucket           │   ab_bucket: A|B|off   │
       │                                  │                         │   (V8 migration)       │
       │                                  ▼                         │                        │
       │                            ai-service                      │                        │
       │                                  │                         │   SpeechService        │
       │                                  ▼                         │   ↑   abBucket=…       │
       │                            FE (GET /speech)                │   │                    │
       │                                  │                         │   │                    │
       │                                  ▼                         │   │                    │
       │                            POST /bookmarks                 │   │                    │
       │                            { ..., abBucket }   ───────────►│ persisted              │
       │                                                            └────────────────────────┘
       │
       └──► Prometheus counter:
            bareun_worker_utterances_total{surface_policy, gop_method, ab_bucket}
```

Touch points:

| Component | Change |
| --- | --- |
| `BE/speech-worker/app/config/settings.py` | `SURFACE_POLICY_AB_*` env vars |
| `BE/speech-worker/app/core/pipeline.py` | `_ab_bucket_for_request`, `_surface_policy_for_bucket`, response stamping, Prometheus label |
| `BE/speech-worker/app/core/models.py` | `SpeechResponse.abBucket` |
| `BE/ai-service/app/api/routes/speech_router.py` | passthrough `abBucket` to FE |
| `BE/core-service/.../V8__add_ab_bucket_to_user_practice.sql` | column + partial index |
| `BE/core-service/.../user/entity/UserPractice.kt` | `abBucket` field |
| `BE/core-service/.../speech/dto/request/SaveBookmarkRequest.kt` + `RetryAttemptRequest.kt` | optional `abBucket` field |
| `BE/core-service/.../speech/service/SpeechService.kt` | persist on save + retry |

## 5. Reward signal

The reward is `bookmarks_per_bucket / utterances_per_bucket`. Higher save
rate = users find the surface_policy's feedback more bookmark-worthy.

* `bookmarks` ← `SELECT COUNT(*) FROM user_practices WHERE ab_bucket = ? AND created_at >= ?`
* `utterances` ← `sum by (ab_bucket) (bareun_worker_utterances_total)` (Prometheus)

Both denominators are bucket-labelled at write time so there is no
cross-source join risk — the labels come from the same hash on the same
`jobId`.

### Running the report

```bash
cd BE/speech-worker
uv run python scripts/ab_report.py \
    --db-url postgresql://core:core@localhost:5432/core \
    --mode prom \
    --prom-url http://localhost:9090 \
    --since "2026-05-19 00:00"
```

Output (markdown):

```
# surface_policy A/B reward report
| bucket | utterances | bookmarks | save_rate |
| --- | ---: | ---: | ---: |
| A    |  12345 |  1023 | 0.083 |
| B    |  12410 |   978 | 0.079 |
| off  |    312 |    18 | 0.058 |
```

`off` rows are pre-rollout / disabled traffic; treat them as a sanity
floor not as a third treatment arm.

## 6. When to call it

Aim for **≥10 000 utterances per bucket** before drawing conclusions —
the bookmark-save event is rare (~5–10 %) so the variance on the rate is
non-trivial below that threshold. The script prints the count alongside
the rate so operators can see whether the sample is mature.

Sanity rules before promoting either bucket to the new default:

1. Total `save_rate` for whichever bucket wins must be ≥ the pre-rollout
   `off` rate (rules out a silent regression in feedback quality).
2. No spike in `bareun_worker_skipped_total` correlated with the bucket
   (the surface_policy split should not affect upstream diagnosis quality).
3. The reading-gate short-circuit rate must be roughly equal across
   buckets (it short-circuits before the surface_policy is consulted — if
   it diverges, the split is leaking).

## 7. Rollback

```env
SURFACE_POLICY_AB_ENABLED=false
```

re-stamps everything `off`. Existing `A`/`B` rows in `user_practices`
remain; the next analysis run can be sliced by `created_at` to exclude
the experiment window.

Schema rollback is a single statement (V9 won't be needed unless we add
constraints that depend on the column):

```sql
ALTER TABLE user_practices DROP COLUMN ab_bucket;
DROP INDEX IF EXISTS idx_user_practices_ab_bucket;
```
