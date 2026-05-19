"""Track 2 — surface_policy A/B reward report.

Joins two data sources keyed by ``ab_bucket``:

1. Utterance counts per bucket from the Prometheus counter
   ``bareun_worker_utterances_total{ab_bucket, surface_policy, gop_method}``.
2. Bookmark counts per bucket from the ``user_practices.ab_bucket`` column
   that ``BE/core-service`` persists on every bookmark write.

The bookmark/utterance ratio per bucket is the **reward signal** for the
A/B test:  if bucket A has a meaningfully higher save-rate than B over a
calibrated window, learners surfaced under A's surface_policy are getting
more "this is worth practicing again" reactions.

Two modes:

* ``--mode prom`` — scrape live Prometheus + query DB.  Suitable for
  operator dashboards and ad-hoc checks.
* ``--mode db`` — DB-only (no Prometheus) using counters maintained in
  ``user_practices`` as the canonical source.  Pre-computed bucket totals
  via a single ``GROUP BY ab_bucket``.

Outputs a small markdown table on stdout plus a JSON blob suitable for
piping into ``jq`` / W&B.

Example::

    uv run python scripts/ab_report.py \
        --db-url postgresql://core:core@localhost:5432/core \
        --mode db \
        --since "2026-05-19 00:00"

Designed to be re-run idempotently; no writes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any


def _query_db_bucket_stats(db_url: str, since: str | None) -> dict[str, int]:
    """Return ``{ab_bucket: bookmark_count}`` from user_practices.

    Counts each UserPractice row once.  Filters NULL (pre-rollout) buckets
    so the table only shows A/B/off.  When ``since`` is provided, restrict
    to rows whose ``created_at`` is >= that timestamp (ISO-format string).
    """
    try:
        import psycopg
    except ImportError:
        print(
            "ERROR: psycopg is required for --mode db. Install it with:\n"
            "  uv pip install 'psycopg[binary]'",
            file=sys.stderr,
        )
        sys.exit(2)

    sql = (
        "SELECT ab_bucket, COUNT(*) "
        "FROM user_practices "
        "WHERE ab_bucket IS NOT NULL "
    )
    params: list[Any] = []
    if since:
        sql += "AND created_at >= %s "
        params.append(since)
    sql += "GROUP BY ab_bucket"

    out: dict[str, int] = {}
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            for bucket, count in cur.fetchall():
                out[bucket] = int(count)
    return out


def _scrape_prometheus_utterance_counts(prom_url: str) -> dict[str, float]:
    """Query Prometheus for utterance totals per ab_bucket.

    Returns ``{ab_bucket: utterance_count}``.  Sums across surface_policy
    and gop_method since the A/B reward is purely bucket-level.
    """
    import urllib.parse
    import urllib.request

    query = "sum by (ab_bucket) (bareun_worker_utterances_total)"
    encoded = urllib.parse.quote(query)
    url = f"{prom_url.rstrip('/')}/api/v1/query?query={encoded}"
    with urllib.request.urlopen(url, timeout=15) as resp:
        body = json.loads(resp.read())
    if body.get("status") != "success":
        raise RuntimeError(f"prometheus query failed: {body}")
    out: dict[str, float] = {}
    for row in body["data"]["result"]:
        bucket = row["metric"].get("ab_bucket", "")
        value = float(row["value"][1])
        out[bucket] = value
    return out


def _render_markdown_table(rows: list[dict[str, Any]]) -> str:
    """Render the bucket comparison as a small markdown table."""
    header = (
        "| bucket | utterances | bookmarks | save_rate |\n"
        "| --- | ---: | ---: | ---: |"
    )
    lines = [header]
    for row in rows:
        save_rate = (
            f"{row['bookmarks'] / row['utterances']:.3f}"
            if row.get("utterances")
            else "n/a"
        )
        lines.append(
            f"| {row['bucket']} | {row['utterances']:.0f} | "
            f"{row['bookmarks']} | {save_rate} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("prom", "db"),
        default="db",
        help="Data source. 'db' is canonical for bookmark counts; 'prom' adds "
        "utterance denominators from the live counter.",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="postgresql://user:pass@host:port/db  Required for any mode that "
        "reads bookmarks.",
    )
    parser.add_argument(
        "--prom-url",
        default="http://localhost:9090",
        help="Prometheus base URL. Only used by --mode prom.",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="ISO-format timestamp; only bookmarks created at or after this "
        "instant are counted. e.g. '2026-05-19 00:00'.",
    )
    parser.add_argument(
        "--json-out",
        action="store_true",
        help="Print the raw JSON blob after the markdown table.",
    )
    args = parser.parse_args(argv)

    if args.mode in ("db", "prom") and not args.db_url:
        parser.error("--db-url is required to count bookmarks.")

    bookmarks_by_bucket = _query_db_bucket_stats(args.db_url, args.since)

    if args.mode == "prom":
        utts_by_bucket = _scrape_prometheus_utterance_counts(args.prom_url)
    else:
        # In db-only mode we don't have a clean "utterance" denominator —
        # report bookmarks per bucket and a null utterance count so the
        # consumer doesn't compute a wrong rate.
        utts_by_bucket = {}

    rows = []
    for bucket in sorted(set(bookmarks_by_bucket) | set(utts_by_bucket)):
        rows.append(
            {
                "bucket": bucket,
                "utterances": utts_by_bucket.get(bucket, 0.0),
                "bookmarks": bookmarks_by_bucket.get(bucket, 0),
            }
        )

    print("# surface_policy A/B reward report")
    print(f"# generated_at: {datetime.utcnow().isoformat()}Z")
    if args.since:
        print(f"# since: {args.since}")
    print(_render_markdown_table(rows))

    if args.json_out:
        print()
        print(json.dumps(rows, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
