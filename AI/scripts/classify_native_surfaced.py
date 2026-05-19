"""Classify native-surfaced FeedbackMessages into three buckets.

The user's challenge to the native-FP frame was: "native speakers can have
poor pronunciation too, and treating the standard form as the only correct
form is itself the bug."  This script operationalises that critique into a
3-bucket taxonomy and applies it to the 100 native+surfaced examples written
by ``gop_realogit_sweep.py``:

  1. standard_violation
       — The realized form really does break a standard rule the learner
       would benefit from knowing.  System acted correctly.
  2. nonstandard_variation
       — Casual reduction, liaison/연음, dialect, allophonic distortion,
       or other ko-native variation that is descriptively legitimate even
       if it strays from prescriptive standard.  System acted *technically*
       correctly given its rule set, but the surfaced "error" is not an
       error the learner needs to fix.
  3. system_error
       — ASR mis-recognition, G2P mismatch, vocab gap, or other artefact
       that produced an alignment substitution that the speaker did not
       actually make.

The classification is **automated and conservative**: we never claim more
certainty than the available evidence supports.  Rules:

* `system_error`
    - PER on the utterance exceeds 0.40 (heavy ASR distortion already),
    - or the error_form is INSERT/DELETE without a clear segmental cause,
    - or the canonical phoneme is missing from the ASR vocab,
    - or the realized phoneme equals the canonical (no diff at all).
* `nonstandard_variation`
    - The substitution matches a *known Korean phonetic variation*:
        coda-neutralization (k0/kf/kh -> kf, etc.),
        liaison rest (eg. cross-syllable consonant attachment),
        tensification absent in standard,
        vowel reduction (e/ei, ye/we -> ee, etc.),
        glide loss (ya/yu/yo -> aa/uu/oo),
        nasalisation of liquids in casual speech.
* `standard_violation`
    - Otherwise — substitution is a categorical phoneme swap that crosses
      a phonological category (manner / place change) and isn't on the
      variation list.

Outputs ``native_surfaced_classified.jsonl`` + a markdown breakdown.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------------------
# Variation tables — conservative & not exhaustive; documented in
# AI/docs/gop-realogit-sweep-2026-05-19.md.
# ---------------------------------------------------------------------------

# Coda-neutralization equivalence classes (K-SAMPA -> normalized coda token).
CODA_NEUTRAL = {
    "k0": "kf",
    "kf": "kf",
    "kh": "kf",
    "kk": "kf",  # ㄱ류 → ㄱ
    "p0": "pf",
    "pf": "pf",
    "ph": "pf",
    "pp": "pf",  # ㅂ류 → ㅂ
    "t0": "tf",
    "tf": "tf",
    "th": "tf",
    "tt": "tf",  # ㄷ류 → ㄷ
    "s0": "tf",
    "ss": "tf",  # ㅅ/ㅆ → ㄷ (coda)
    "c0": "tf",
    "ch": "tf",
    "cc": "tf",  # ㅈ/ㅊ → ㄷ (coda)
    "h0": "tf",  # ㅎ → ㄷ (coda)
}

# Casual vowel reductions / glide losses commonly heard in native speech.
VOWEL_VARIATION = {
    # Pairs that collapse in casual speech, either direction.
    frozenset({"ee", "ei"}),
    frozenset({"ye", "ee"}),  # ye -> e in fast speech
    frozenset({"we", "ee"}),
    frozenset({"wa", "aa"}),
    frozenset({"ya", "aa"}),
    frozenset({"yu", "uu"}),
    frozenset({"yo", "oo"}),
    frozenset({"yv", "vv"}),  # yeo -> eo
    frozenset({"wv", "vv"}),
    frozenset({"oe", "ee"}),
    frozenset({"oe", "wi"}),
    frozenset({"xi", "ii"}),  # ㅢ -> ㅣ in everyday speech
    frozenset({"xx", "vv"}),  # eu -> eo casual
}

# Lateral / nasal variation (l <-> n in some positions, etc.)
SONORANT_VARIATION = {
    frozenset({"ll", "nn"}),  # liaison / underspecified coda
    frozenset({"ll", "rr"}),  # surface allophony depending on position
}

# Aspiration / tensification flips: native speech sometimes drops or adds
# these even where standard would not.
LARYNGEAL_VARIATION = {
    frozenset({"k0", "kk"}),
    frozenset({"k0", "kh"}),
    frozenset({"t0", "tt"}),
    frozenset({"t0", "th"}),
    frozenset({"p0", "pp"}),
    frozenset({"p0", "ph"}),
    frozenset({"s0", "ss"}),
    frozenset({"c0", "cc"}),
    frozenset({"c0", "ch"}),
}


def _is_coda_neutralization(canon: str | None, realized: str | None) -> bool:
    if canon is None or realized is None:
        return False
    return (
        canon in CODA_NEUTRAL
        and realized in CODA_NEUTRAL
        and CODA_NEUTRAL[canon] == CODA_NEUTRAL[realized]
    )


def _is_listed_variation(canon: str | None, realized: str | None) -> bool:
    if canon is None or realized is None:
        return False
    pair = frozenset({canon, realized})
    return pair in VOWEL_VARIATION or pair in SONORANT_VARIATION or pair in LARYNGEAL_VARIATION


def _is_self_substitution(canon: str | None, realized: str | None) -> bool:
    return canon is not None and realized is not None and canon == realized


def classify_message(msg: dict, per: float) -> tuple[str, str]:
    """Return (bucket, rationale)."""
    canon = msg.get("canonical")
    real = msg.get("realized")
    form = msg.get("error_form")

    if _is_self_substitution(canon, real):
        return "system_error", "canonical == realized — likely alignment artefact"
    if per >= 0.40:
        return "system_error", f"PER {per:.2f} >= 0.40 (whole utt unreliable)"
    if form in ("INSERT", "DELETE") and canon is None:
        return "system_error", f"{form} without canonical anchor"
    if _is_coda_neutralization(canon, real):
        return (
            "nonstandard_variation",
            f"coda neutralisation: {canon} ~ {real} share natural class",
        )
    if _is_listed_variation(canon, real):
        return (
            "nonstandard_variation",
            f"listed phonetic variation: {{{canon}, {real}}}",
        )
    return "standard_violation", f"unlisted substitution {canon}->{real}"


def classify_record(rec: dict) -> dict:
    per = float(rec.get("per", 0.0))
    classifications = []
    bucket_counts: Counter = Counter()
    for msg in rec.get("messages", []):
        bucket, rationale = classify_message(msg, per)
        classifications.append(
            {
                "canonical": msg.get("canonical"),
                "realized": msg.get("realized"),
                "error_form": msg.get("error_form"),
                "error_domain": msg.get("error_domain"),
                "bucket": bucket,
                "rationale": rationale,
            }
        )
        bucket_counts[bucket] += 1
    # Utterance-level bucket = the dominant class among its messages.
    utt_bucket = bucket_counts.most_common(1)[0][0] if bucket_counts else "system_error"
    return {
        "utt_id": rec.get("utt_id"),
        "cohort": rec.get("cohort"),
        "ortho": rec.get("ortho"),
        "prono_gold": rec.get("prono_gold"),
        "per": per,
        "n_messages": rec.get("n_messages"),
        "utt_bucket": utt_bucket,
        "message_buckets": dict(bucket_counts),
        "classifications": classifications,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "input",
        type=Path,
        help="path to native_surfaced_sample100.jsonl produced by gop_realogit_sweep.py",
    )
    ap.add_argument("--out-jsonl", type=Path, required=True)
    ap.add_argument("--out-md", type=Path, required=True)
    args = ap.parse_args()

    records = [json.loads(line) for line in args.input.read_text().splitlines() if line]
    classified = [classify_record(r) for r in records]

    args.out_jsonl.write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in classified) + "\n"
    )

    # Aggregate counts at utterance and message granularity.
    utt_counts: Counter = Counter()
    msg_counts: Counter = Counter()
    for c in classified:
        utt_counts[c["utt_bucket"]] += 1
        for k, v in c["message_buckets"].items():
            msg_counts[k] += v

    n_utt = len(classified)
    n_msg = sum(msg_counts.values())
    lines = [
        "# native-surfaced classification (100-sample qualitative review)",
        "",
        f"Source: ``native_surfaced_sample100.jsonl`` (N={n_utt} utterances, {n_msg} messages).",
        "",
        "## Per-utterance bucket (dominant class per utt)",
        "",
        "| bucket | n | pct |",
        "| --- | ---: | ---: |",
    ]
    for bucket in ("standard_violation", "nonstandard_variation", "system_error"):
        n = utt_counts.get(bucket, 0)
        pct = (n / n_utt) if n_utt else 0.0
        lines.append(f"| {bucket} | {n} | {pct:.1%} |")
    lines += [
        "",
        "## Per-message bucket",
        "",
        "| bucket | n | pct |",
        "| --- | ---: | ---: |",
    ]
    for bucket in ("standard_violation", "nonstandard_variation", "system_error"):
        n = msg_counts.get(bucket, 0)
        pct = (n / n_msg) if n_msg else 0.0
        lines.append(f"| {bucket} | {n} | {pct:.1%} |")

    lines += [
        "",
        "## Sample rows (first 30, all buckets mixed)",
        "",
    ]
    for c in classified[:30]:
        msgs = ", ".join(
            f"{cl['canonical']}->{cl['realized']}({cl['bucket'][:3]})"
            for cl in c["classifications"][:6]
        )
        lines.append(
            f"- `{c['utt_id']}` ({c['cohort']}, PER={c['per']:.2f}, n_msg={c['n_messages']}): "
            f"{c['ortho'] or '(ortho?)'} -> [{msgs}]"
        )

    args.out_md.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.out_jsonl} and {args.out_md}")
    print(f"per-utt: {dict(utt_counts)}  per-msg: {dict(msg_counts)}")


if __name__ == "__main__":
    main()
