"""Generate a blinded MOS listening session as a self-contained HTML page.

Reads one or more `reports/tts_eval_runs/*.jsonl`, samples cases (default:
top-priority failures + random stratified picks), shuffles, and writes a
self-contained session directory:

    <session_dir>/
        session.html        # blinded listening page (open in any browser)
        key.json            # tag -> {backend, mode, case_id, cer, ...}
        S01.wav ... SNN.wav # copies of the picked wavs, renamed

The HTML embeds an <audio> player, 자연성/정확성 5-point inputs, a memo box,
and an "Export scores" button that downloads `mos_scores.json`. The model
identity for each tag is hidden behind a `<details>` block (collapsed by
default); reviewers should expand it only after scoring.

Usage:
    uv run python scripts/generate_mos_session.py \\
        --inputs reports/tts_eval_runs/20260427_*.jsonl \\
        --output-dir reports/mos_session_$(date +%Y%m%d) \\
        --samples 20
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass
class _Row:
    case_id: str
    backend_name: str
    input_mode: str
    wav_path: str
    priority: str
    passed: bool
    cer: float


def _load(paths: list[Path]) -> list[_Row]:
    rows: list[_Row] = []
    for p in paths:
        with p.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                rows.append(
                    _Row(
                        case_id=d["case_id"],
                        backend_name=d["backend_name"],
                        input_mode=d["input_mode"],
                        wav_path=d["wav_path"],
                        priority=d["priority"],
                        passed=d["passed"],
                        cer=d["cer"],
                    )
                )
    return rows


def _sample(rows: list[_Row], n: int, rng: random.Random) -> list[_Row]:
    # Prefer P0 failures; pad with P0 passes, then P1.
    p0_fail = [r for r in rows if r.priority == "P0" and not r.passed]
    p0_pass = [r for r in rows if r.priority == "P0" and r.passed]
    p1_any = [r for r in rows if r.priority == "P1"]
    rng.shuffle(p0_fail)
    rng.shuffle(p0_pass)
    rng.shuffle(p1_any)
    picked = (p0_fail + p0_pass + p1_any)[:n]
    rng.shuffle(picked)
    return picked


def _render_html(key: list[dict]) -> str:
    """Build the self-contained listening page."""
    items_html: list[str] = []
    for entry in key:
        tag = entry["tag"]
        items_html.append(
            f"""
    <section class="item" data-tag="{tag}">
      <h2>{tag}</h2>
      <audio controls preload="none" src="./{tag}.wav"></audio>
      <div class="grid">
        <label>자연성 (1=부자연, 5=사람 수준)
          <select name="natural" data-tag="{tag}">
            <option value="">-</option>
            <option>1</option><option>2</option><option>3</option>
            <option>4</option><option>5</option>
          </select>
        </label>
        <label>정확성 (1=틀린 발음, 5=완벽)
          <select name="accuracy" data-tag="{tag}">
            <option value="">-</option>
            <option>1</option><option>2</option><option>3</option>
            <option>4</option><option>5</option>
          </select>
        </label>
      </div>
      <label class="memo">메모
        <textarea name="memo" data-tag="{tag}" rows="2"></textarea>
      </label>
    </section>"""
        )

    # The key block is rendered last and wrapped in <details> so it stays
    # collapsed until the reviewer explicitly opens it.
    key_rows = "\n".join(
        f"<li><b>{e['tag']}</b>: {e['backend']} / {e['input_mode']} / "
        f"{e['case_id']} / cer={e['cer']:.3f} / {'pass' if e['passed'] else 'fail'}</li>"
        for e in key
    )

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <title>MOS 청취 세션 (블라인드)</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
            max-width: 760px; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }}
    h1 {{ margin-bottom: 0.25rem; }}
    .lead {{ color: #555; margin-top: 0; }}
    .item {{ border: 1px solid #ddd; border-radius: 6px; padding: 1rem 1.25rem;
             margin: 1rem 0; background: #fafafa; }}
    .item h2 {{ margin: 0 0 0.5rem 0; font-family: ui-monospace, SFMono-Regular,
                                   Consolas, monospace; }}
    audio {{ width: 100%; margin-bottom: 0.75rem; }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }}
    label {{ display: block; font-size: 0.92rem; }}
    select, textarea {{ width: 100%; padding: 0.4rem; font-size: 1rem;
                        margin-top: 0.25rem; box-sizing: border-box; }}
    .memo {{ margin-top: 0.75rem; }}
    .toolbar {{ position: sticky; top: 0; background: white; padding: 0.75rem 0;
                border-bottom: 1px solid #eee; z-index: 10; display: flex;
                gap: 0.75rem; align-items: center; }}
    button {{ padding: 0.55rem 1rem; font-size: 1rem; cursor: pointer;
              border-radius: 4px; border: 1px solid #888; background: #fff; }}
    button.primary {{ background: #2563eb; color: #fff; border-color: #2563eb; }}
    .progress {{ color: #666; }}
    details {{ margin-top: 2rem; padding: 1rem; background: #fff8e1;
               border: 1px solid #f0c43d; border-radius: 6px; }}
    summary {{ cursor: pointer; font-weight: 600; }}
    code {{ background: #f3f3f3; padding: 0 0.25rem; border-radius: 3px; }}
  </style>
</head>
<body>
  <h1>MOS 청취 세션 (블라인드)</h1>
  <p class="lead">각 항목을 재생하고 자연성·정확성을 1-5로 채점하세요. 모두 채점한 뒤 <b>Export scores</b> 버튼으로 결과를 내보내고, 그 후에야 하단 키를 펼쳐 모델 정체를 확인하세요.</p>

  <div class="toolbar">
    <button id="export-btn" class="primary" type="button">Export scores</button>
    <span class="progress" id="progress">0 / {len(key)} 채점 완료</span>
  </div>

{"".join(items_html)}

  <details>
    <summary>블라인드 키 (채점 완료 후 열람)</summary>
    <ul>
{key_rows}
    </ul>
  </details>

  <script>
    const TOTAL = {len(key)};
    const progressEl = document.getElementById('progress');

    function collect() {{
      const items = document.querySelectorAll('section.item');
      const out = [];
      let scored = 0;
      items.forEach(item => {{
        const tag = item.dataset.tag;
        const natural = item.querySelector('select[name=natural]').value || null;
        const accuracy = item.querySelector('select[name=accuracy]').value || null;
        const memo = item.querySelector('textarea[name=memo]').value;
        if (natural || accuracy || memo) scored += 1;
        out.push({{ tag,
                    natural: natural ? Number(natural) : null,
                    accuracy: accuracy ? Number(accuracy) : null,
                    memo }});
      }});
      return {{ scored, scores: out }};
    }}

    function updateProgress() {{
      const {{ scored }} = collect();
      progressEl.textContent = `${{scored}} / ${{TOTAL}} 채점 완료`;
    }}
    document.addEventListener('input', updateProgress);
    document.addEventListener('change', updateProgress);
    updateProgress();

    document.getElementById('export-btn').addEventListener('click', () => {{
      const {{ scores }} = collect();
      const blob = new Blob([JSON.stringify({{
        scored_at: new Date().toISOString(),
        scores
      }}, null, 2)], {{ type: 'application/json' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      const stamp = new Date().toISOString().slice(0,10);
      a.href = url; a.download = `mos_scores_${{stamp}}.json`;
      a.click();
      URL.revokeObjectURL(url);
    }});
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory to create. Will contain session.html, key.json, and SNN.wav copies.",
    )
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    rows = _load(args.inputs)
    if not rows:
        print("[FAIL] no rows loaded from inputs", flush=True)
        return 1
    sampled = _sample(rows, args.samples, rng)

    session_dir: Path = args.output_dir
    session_dir.mkdir(parents=True, exist_ok=True)

    key: list[dict] = []
    missing: list[str] = []
    for i, row in enumerate(sampled, start=1):
        tag = f"S{i:02d}"
        anon_wav = session_dir / f"{tag}.wav"
        src = Path(row.wav_path)
        if not src.exists():
            missing.append(row.wav_path)
            continue
        shutil.copy2(src, anon_wav)
        key.append(
            {
                "tag": tag,
                "backend": row.backend_name,
                "input_mode": row.input_mode,
                "case_id": row.case_id,
                "cer": row.cer,
                "passed": row.passed,
                "priority": row.priority,
            }
        )

    if missing:
        print(f"[WARN] skipped {len(missing)} missing wav(s): {missing[:3]}...", flush=True)

    (session_dir / "session.html").write_text(_render_html(key), encoding="utf-8")
    (session_dir / "key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"[OK] wrote {len(key)} samples to {session_dir}/ "
        f"(session.html + key.json + SNN.wav x{len(key)})"
    )
    print(f"  Open: file://{session_dir.resolve()}/session.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
