"""Regression check: monkey-patches must not alter g2pk2's pronunciation output.

We compare two pronunciation streams over a manifest sample:
  A) `to_g2p_result(text).pronunciation` — g2pk2 with our patches installed.
  B) Pristine `g2pk2.G2p()(text)` — fresh subprocess to keep B isolated
     from any global module state mutated by A.

Mismatches between A and B mean our patches changed g2pk2 behavior;
treat as a bug. We also report the rate at which `phoneme_seq derived
from A` matches the manifest's `phonemes` field — divergences there
expose g2pk2's coverage limits (see asr-dataset-handoff.md), not our
wrapper.

Run:
    cd AI && VIRTUAL_ENV= uv run python prototypes/g2p_trace/regression.py \\
        --manifest data/dataset_build/artifacts/combined/manifest_train.jsonl \\
        --sample 500
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

from bareun_g2p.frontend import to_g2p_result
from bareun_g2p.k_sampa import hangul_to_ksampa

PRISTINE_RUNNER = """
import sys, json
from g2pk2 import G2p
g = G2p()
in_path, out_path = sys.argv[1], sys.argv[2]
with open(in_path) as f:
    texts = json.load(f)
out = [g(t) for t in texts]
with open(out_path, 'w') as f:
    json.dump(out, f, ensure_ascii=False)
"""


def pristine_pronunciations(texts: list[str]) -> list[str]:
    """Run g2pk2 in a clean subprocess so it has none of our patches.

    Pass texts via temp files because g2pk2 / mecab print init banners
    on stdout, which would corrupt any in-band protocol.
    """
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fin:
        json.dump(texts, fin, ensure_ascii=False)
        in_path = fin.name
    out_path = in_path + ".out"
    try:
        subprocess.run(
            [sys.executable, "-c", PRISTINE_RUNNER, in_path, out_path],
            check=True,
        )
        with open(out_path) as f:
            out = json.load(f)
    finally:
        Path(in_path).unlink(missing_ok=True)
        Path(out_path).unlink(missing_ok=True)
    if len(out) != len(texts):
        raise RuntimeError(f"pristine returned {len(out)} lines for {len(texts)} inputs")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--sample", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--source", choices=["seoul", "zeroth_korean", "all"], default="all")
    args = parser.parse_args()

    rng = random.Random(args.seed)

    records = []
    with args.manifest.open() as f:
        for line in f:
            r = json.loads(line)
            if args.source != "all" and r.get("source") != args.source:
                continue
            records.append(r)
    rng.shuffle(records)
    records = records[: args.sample]
    if not records:
        print("no records matched filter", file=sys.stderr)
        return 1
    print(f"sampling {len(records)} records (source={args.source})")

    texts = [r["ortho"] for r in records]

    print("running pristine g2pk2 in subprocess...")
    pristine = pristine_pronunciations(texts)

    print("running patched bareun-g2p...")
    patched = [to_g2p_result(t).pronunciation for t in texts]

    # ---- A vs B: monkey-patch invariance ----
    mismatches_ab = [
        (t, a, b) for t, a, b in zip(texts, patched, pristine, strict=True) if a != b
    ]
    print(f"\n[patch invariance] patched == pristine: "
          f"{len(texts) - len(mismatches_ab)}/{len(texts)}")
    for t, a, b in mismatches_ab[:10]:
        print(f"  text={t!r}\n    patched={a!r}\n    pristine={b!r}")

    # ---- Manifest coverage ----
    matches_phon = 0
    diffs = []
    for r, pron in zip(records, patched, strict=True):
        ksampa = " ".join(hangul_to_ksampa(pron))
        manifest_phon = r["phonemes"]
        if ksampa == manifest_phon:
            matches_phon += 1
        elif len(diffs) < 10:
            diffs.append((r["ortho"], r.get("prono"), pron, manifest_phon, ksampa))
    print(f"\n[manifest coverage] patched K-SAMPA == manifest.phonemes: "
          f"{matches_phon}/{len(records)} "
          f"({matches_phon/len(records)*100:.1f}%)")
    for ortho, prono, pron, mp, ks in diffs:
        print(f"  ortho={ortho!r}")
        print(f"    manifest.prono   ={prono!r}")
        print(f"    g2pk2.pronunciation={pron!r}")
        print(f"    manifest.phonemes={mp}")
        print(f"    our_ksampa       ={ks}")

    # Patch invariance is a hard correctness condition.
    return 0 if not mismatches_ab else 2


if __name__ == "__main__":
    sys.exit(main())
