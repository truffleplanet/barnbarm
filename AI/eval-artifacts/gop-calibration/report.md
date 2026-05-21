# GOP threshold calibration — 2026-05-19

- Cache root: `/home/j-k14a302/S14P31A302/AI/outputs/gop-realogit-sweep-2026-05-19/cache`
- Sample meta: `/home/j-k14a302/S14P31A302/AI/outputs/gop-threshold-calibration-2026-05-19/sample_meta_extended.json`
- Calibration policy: per-phoneme threshold = percentile **0.85** of native substitution-op GOP ratios (fallback when native n < min_n: global heuristic 0.75)
- Min sample size to derive: **n ≥ 30**
- Total phonemes covered: **36**
- Source of threshold: native_substitute=32, l2_substitute=0, default_fallback=0

## TOP changes vs. heuristic 0.75

| phoneme | new threshold | delta | method | n_used |
|---|---:|---:|---|---:|
| `hh` | 0.300 | -0.450 | native_substitute_percentile | 65 |
| `yo` | 0.300 | -0.450 | native_substitute_percentile | 70 |
| `ph` | 0.303 | -0.447 | native_substitute_percentile | 42 |
| `pp` | 0.317 | -0.433 | native_substitute_percentile | 30 |
| `s0` | 0.394 | -0.356 | native_substitute_percentile | 97 |
| `ll` | 0.397 | -0.353 | native_substitute_percentile | 198 |
| `ye` | 0.398 | -0.352 | native_substitute_percentile | 31 |
| `tt` | 0.412 | -0.338 | native_substitute_percentile | 54 |
| `k0` | 0.418 | -0.332 | native_substitute_percentile | 224 |
| `p0` | 0.441 | -0.309 | native_substitute_percentile | 156 |

## Phonemes whose threshold barely moved (|Δ|<0.05)

| phoneme | threshold | n_used | method |
|---|---:|---:|---|
| `aa` | 0.702 | 242 | native_substitute_percentile |
| `kk` | 0.724 | 72 | native_substitute_percentile |
| `yu` | 0.750 | 28 | default_fallback_thin_native |
| `wv` | 0.750 | 27 | default_fallback_thin_native |
| `wi` | 0.750 | 26 | default_fallback_thin_native |
| `xi` | 0.750 | 13 | default_fallback_thin_native |

## Full table (sorted by threshold)

| phoneme | threshold | method | n_native_sub | n_l2_sub | native_sub_p85 | l2_sub_p85 |
|---|---:|---|---:|---:|---:|---:|
| `hh` | 0.300 | native_substitute_percentile | 65 | 48 | 0.217 | 0.056 |
| `yo` | 0.300 | native_substitute_percentile | 70 | 104 | 0.272 | 0.046 |
| `ph` | 0.303 | native_substitute_percentile | 42 | 41 | 0.303 | 0.024 |
| `pp` | 0.317 | native_substitute_percentile | 30 | 28 | 0.316 | 0.050 |
| `s0` | 0.394 | native_substitute_percentile | 97 | 96 | 0.394 | 0.298 |
| `ll` | 0.397 | native_substitute_percentile | 198 | 226 | 0.397 | 0.025 |
| `ye` | 0.398 | native_substitute_percentile | 31 | 8 | 0.398 | 0.011 |
| `tt` | 0.412 | native_substitute_percentile | 54 | 37 | 0.412 | 0.146 |
| `k0` | 0.418 | native_substitute_percentile | 224 | 244 | 0.418 | 0.167 |
| `p0` | 0.441 | native_substitute_percentile | 156 | 149 | 0.441 | 0.090 |
| `we` | 0.456 | native_substitute_percentile | 50 | 51 | 0.456 | 0.240 |
| `nn` | 0.472 | native_substitute_percentile | 333 | 214 | 0.472 | 0.200 |
| `t0` | 0.480 | native_substitute_percentile | 183 | 169 | 0.480 | 0.284 |
| `wa` | 0.488 | native_substitute_percentile | 66 | 34 | 0.488 | 0.236 |
| `ng` | 0.490 | native_substitute_percentile | 238 | 131 | 0.490 | 0.148 |
| `yv` | 0.500 | native_substitute_percentile | 166 | 65 | 0.500 | 0.337 |
| `ya` | 0.504 | native_substitute_percentile | 39 | 15 | 0.504 | 0.265 |
| `ee` | 0.539 | native_substitute_percentile | 205 | 73 | 0.539 | 0.192 |
| `ii` | 0.571 | native_substitute_percentile | 203 | 90 | 0.570 | 0.315 |
| `vv` | 0.574 | native_substitute_percentile | 507 | 169 | 0.574 | 0.256 |
| `ch` | 0.593 | native_substitute_percentile | 70 | 85 | 0.592 | 0.024 |
| `xx` | 0.609 | native_substitute_percentile | 391 | 137 | 0.608 | 0.247 |
| `cc` | 0.611 | native_substitute_percentile | 84 | 48 | 0.611 | 0.090 |
| `mm` | 0.617 | native_substitute_percentile | 197 | 87 | 0.617 | 0.197 |
| `ss` | 0.617 | native_substitute_percentile | 60 | 34 | 0.617 | 0.286 |
| `kh` | 0.618 | native_substitute_percentile | 59 | 62 | 0.617 | 0.028 |
| `c0` | 0.629 | native_substitute_percentile | 212 | 144 | 0.629 | 0.322 |
| `th` | 0.638 | native_substitute_percentile | 59 | 63 | 0.638 | 0.043 |
| `uu` | 0.659 | native_substitute_percentile | 314 | 276 | 0.659 | 0.149 |
| `oo` | 0.696 | native_substitute_percentile | 459 | 267 | 0.696 | 0.210 |
| `aa` | 0.702 | native_substitute_percentile | 242 | 65 | 0.702 | 0.321 |
| `kk` | 0.724 | native_substitute_percentile | 72 | 95 | 0.724 | 0.055 |
| `wi` | 0.750 | default_fallback_thin_native | 26 | 31 | 0.643 | 0.073 |
| `wv` | 0.750 | default_fallback_thin_native | 27 | 29 | 0.593 | 0.006 |
| `xi` | 0.750 | default_fallback_thin_native | 13 | 39 | 0.250 | 0.076 |
| `yu` | 0.750 | default_fallback_thin_native | 28 | 11 | 0.447 | 0.002 |
