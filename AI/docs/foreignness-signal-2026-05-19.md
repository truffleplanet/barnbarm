# Foreignness signal — productization (2026-05-19)

**Track W · `AI/Feat/foreignness-signal`**
**Builds on:** [demo-flow-validation-2026-05-19.md](demo-flow-validation-2026-05-19.md) (Track U)
**Status:** prototype landed — caps + thresholds are env-overridable and
default to the conservative side of the Track-U distribution.

## Why this document exists

Track U validated that the ASR posterior gap between native and L2 cohorts
is a reliable foreign-accent signal even when the alignment op is `equal`:

| Cohort | n | Mean posterior | % < 0.7 | % < 0.5 |
|---|---|---|---|---|
| Native | 1659 | 0.989 | 1.4% | 0.0% |
| L2 (VI/ZH/JA, mean) | 1614 | 0.967 | 4.2% (3×) | 0.5% |

At Track-U's curated focal positions the gap is much larger:

| Class | n | Realized post | Native gap |
|---|---|---|---|
| **B** (subtle articulation, equal-op) | 9 | 0.551 | **+0.43** |
| **C** (foreign-only, posterior < 0.5) | 6 | 0.448 | **+0.54** |

K-SAMPA does *not* encode non-Korean phones, so we cannot pin a specific
foreign articulation. What we *can* surface is that the model is "less
sure" at a position where a native speaker would be — and turn that into
a soft prompt for the learner to compare with the reference.

## What this PR ships

### 1. Signal layer — `LOW_CONFIDENCE_ARTICULATION`

New `ErrorDomain` member in `bareun_common.taxonomy`. Emitted from
`bareun_scoring.diagnosis.diagnose_utterance` on every alignment position
that satisfies:

- `op == "equal"` (canonical was matched — no categorical edit), and
- realized ASR posterior falls in the `LOW` or `VERY_LOW`
  :class:`ConfidenceBand`, and
- the position survives the per-utterance cap (see below).

Substitution / process / generic feedback is unaffected; the new signal
*adds* to the existing diagnoses instead of replacing them.

### 2. `ConfidenceBand` — coarse posterior buckets

```text
HIGH:     posterior >= 0.95          # native-like; no signal
MEDIUM:   0.70 <= posterior < 0.95   # close to native
LOW:      0.50 <= posterior < 0.70   # subtle articulation; B-class regime
VERY_LOW: posterior < 0.50           # foreign-only signal; C-class regime
```

Cutoffs come straight from the Track-U native vs L2 distribution. Every
`DiagnosedError` now carries `tags.confidence_band`, propagated onto
`FeedbackMessage.confidence_band` so the LLM augmentation path / FE can
branch on band without reading the raw float.

Override via `BAREUN_CONFIDENCE_HIGH_POST` / `BAREUN_CONFIDENCE_LOW_POST`
/ `BAREUN_CONFIDENCE_VERY_LOW_POST` (or by passing arguments to
`diagnose_utterance`).

### 3. Learner-friendly messages

Wording principles (per user policy 2026-05-19):

- No internal jargon (`K-SAMPA`, `posterior`, percentages).
- No negative labels (`외국어식`, `외국인스럽다`).
- Every message names a concrete next action.
- LOW band invites comparison, VERY_LOW invites retry.

| Band | Default Korean copy |
|---|---|
| `HIGH` | (no message — clean realization) |
| `MEDIUM` | (no message — close enough to native) |
| `LOW` | "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. 가이드 발음을 한 번 더 들어 보고 입 모양을 따라 해 보세요." |
| `VERY_LOW` | "{syllable}의 발음이 표준 발음과 다르게 들렸어요. 가이드 발음을 천천히 들어 본 다음 다시 한번 발음해 보세요." |

When an L1 matcher attached *and* the L1 signature has its own template
(e.g. `VI_CODA_LIQUID_LOSS`), that wording wins — it's more actionable
than the soft "less clear here" framing. The Track-W copy is the fallback
for positions where no L1 / process / form template fired.

`LOW_CONFIDENCE_L1_MESSAGES` is intentionally empty for the first cut;
the data path is wired so each L1 can add a targeted version later
without touching the builder.

### 4. Surface policy + spam control

- `surface_policy="all"` (production default since Track-C): the new
  signal **surfaces**.
- `surface_policy="l1_plus_process"` / `"l1_only"`: the new signal
  **does not surface** — those are QA / FP-defense floors and
  `LOW_CONFIDENCE_ARTICULATION` is a soft hint without L1 / process
  anchoring.

To keep a heavy-accent utterance from being buried in soft hints, the
diagnoser caps how many LOW / VERY_LOW signals surface per utterance.
Caps default to the Track-U cohort median:

- `BAREUN_MAX_LOW_CONFIDENCE_PER_UTT` (default `3`)
- `BAREUN_MAX_VERY_LOW_CONFIDENCE_PER_UTT` (default `3`)

Within each band the most extreme (lowest-posterior) positions are kept,
in alignment order. Set either cap to `0` to disable surfacing for that
band entirely.

Categorical errors (substitution, process, generic, distortion) keep
their priority; LOW_CONFIDENCE messages are appended *after* them in
`FeedbackResult.messages` so the learner's attention lands on the
actionable items first.

### 5. `HighlightSpan.kind = "low_confidence"`

New value alongside `"mispronounced"`, `"missing"`, `"rule_applied"`.
FE can render this with a softer treatment (e.g. dotted underline,
lighter tint) to communicate "compare with the reference" rather than
"this was wrong."

### 6. `GopScore.label` for LOW_CONFIDENCE positions

LOW_CONFIDENCE positions stay labelled `"correct"` on the wire — the
learner did not commit a categorical error. The `score` field reflects
the actual posterior so any FE component reading `gop_scores` can
render a softer fill for low-confidence positions while keeping the
existing label vocabulary stable.

## How to enable / tune in production

The default ships **enabled** — `surface_policy="all"` was already the
production default and the new caps default to conservative values
(Track-U cohort median). Roll-out steps:

1. Deploy with caps at the defaults (3 LOW + 3 VERY_LOW per utterance).
2. Monitor `feedback.build done` log's new `low_confidence_count` field
   over the first week. Expected per Track-U:
   - Native cohort: median 0 surfaced LOW_CONFIDENCE per utt.
   - L2 cohort (heavy accent): up to the cap (3+3) on the long tail.
3. If FP complaints rise on native users, lower the caps. The strict
   path is `BAREUN_MAX_LOW_CONFIDENCE_PER_UTT=0` (surface only VERY_LOW)
   or `BAREUN_CONFIDENCE_VERY_LOW_POST=0.40` (raise the bar for the
   tightest band).
4. If learners report not noticing the foreign-accent signal, *lower*
   the LOW cutoff modestly (e.g. `BAREUN_CONFIDENCE_LOW_POST=0.75`).

## Test coverage

```bash
cd AI && uv run pytest \
  packages/scoring/tests/test_low_confidence.py \
  packages/feedback/tests/test_low_confidence_feedback.py -q
```

- 10 scoring tests (band classification, emit at LOW/VERY_LOW, cap
  application, substitution + low-confidence coexistence, band
  propagation onto non-LC errors).
- 8 feedback tests (learner-friendly wording, severity = info, highlight
  kind, message ordering, L1 priority, surface_policy = l1_only hiding,
  default surfacing, no drill emitted).

All 18 pass on Python 3.11 / `bareun-{scoring,feedback}` editable
installs. Combined scoring + feedback suite: 395 passed + 2 skipped on
the worktree environment after `g2pk2` was added (existing tests are
unaffected by Track-W).

BE/speech-worker regression: 162/162 pass — no consumer of
`build_feedback` / `diagnose_utterance` was broken.

## Open follow-ups

- Calibrate the LOW / VERY_LOW cutoffs against a larger L2 cohort
  (cycle-3+ AIHub pronunciation data). The Track-U cutoffs are
  defensible defaults but the 0.7 boundary in particular is from a
  90-utterance sample.
- Populate `LOW_CONFIDENCE_L1_MESSAGES` with VI / ZH / JA variants
  once the wording lab can do A/B against the default copy.
- Consider a learner-mode "less aggressive" cap default for production
  once the Track-U finding can be reproduced on real session logs.
