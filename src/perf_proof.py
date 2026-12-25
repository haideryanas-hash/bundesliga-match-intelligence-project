"""EXPLAIN ANALYZE proof for query 14 (rolling form) - task 18.

    python -m src.perf_proof     ->  docs/explain_analyze_report.md

Three measurements of the same window query (median of 7 runs each):
  BEFORE   window over the plain view fact_team_match
  MIDDLE   window over the materialised view mv_team_match, index dropped
  AFTER    same, with the index (team_id, kickoff_utc)
plus the same three for a single team (what the Team Profile page needs).
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime

from sqlalchemy import text

from src import config
from src.db import get_engine

RUNS = 7
WINDOW = ("SUM(points) OVER (PARTITION BY team_id ORDER BY kickoff_utc, match_id "
          "ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS points_last_5")


def full_query(source: str) -> str:
    return f"SELECT team_id, match_id, kickoff_utc, points, {WINDOW} FROM {source}"


def team_query(source: str, team_id: int) -> str:
    return f"SELECT team_id, match_id, kickoff_utc, points, {WINDOW} FROM {source} WHERE team_id = {team_id}"


def last10_query(source: str, team_id: int) -> str:
    """The query behind the Team Profile page: last 10 matches of one team."""
    return (f"SELECT team_id, match_id, kickoff_utc, points FROM {source} "
            f"WHERE team_id = {team_id} ORDER BY kickoff_utc DESC LIMIT 10")


def explain(conn, sql: str) -> tuple[float, str]:
    rows = [r[0] for r in conn.exec_driver_sql("EXPLAIN (ANALYZE, BUFFERS) " + sql)]
    plan = "\n".join(rows)
    return float(re.search(r"Execution Time: ([\d.]+) ms", plan).group(1)), plan


def median_ms(conn, sql: str) -> tuple[float, str]:
    explain(conn, sql)                                    # warm-up (cache)
    times, plan = [], ""
    for _ in range(RUNS):
        ms, plan = explain(conn, sql)
        times.append(ms)
    return statistics.median(times), plan


def main() -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql("REFRESH MATERIALIZED VIEW mv_team_match")
        conn.exec_driver_sql("DROP INDEX IF EXISTS idx_mv_team_match_team_kickoff")
        conn.exec_driver_sql("ANALYZE fact_match")
        conn.exec_driver_sql("ANALYZE mv_team_match")
        team_id = conn.execute(text("SELECT team_id FROM mv_team_match GROUP BY team_id "
                                    "ORDER BY COUNT(*) DESC LIMIT 1")).scalar_one()
        results = {}
        results["before_full"] = median_ms(conn, full_query("fact_team_match"))
        results["before_team"] = median_ms(conn, team_query("fact_team_match", team_id))
        results["before_last10"] = median_ms(conn, last10_query("fact_team_match", team_id))
        results["middle_last10"] = median_ms(conn, last10_query("mv_team_match", team_id))
        results["middle_full"] = median_ms(conn, full_query("mv_team_match"))
        results["middle_team"] = median_ms(conn, team_query("mv_team_match", team_id))
        conn.exec_driver_sql("CREATE INDEX idx_mv_team_match_team_kickoff ON mv_team_match (team_id, kickoff_utc)")
        conn.exec_driver_sql("ANALYZE mv_team_match")
        results["after_full"] = median_ms(conn, full_query("mv_team_match"))
        results["after_team"] = median_ms(conn, team_query("mv_team_match", team_id))
        results["after_last10"] = median_ms(conn, last10_query("mv_team_match", team_id))
        rows = conn.execute(text("SELECT COUNT(*) FROM mv_team_match")).scalar_one()

    def row(label, key):
        return f"| {label} | {results['before_' + key][0]:.2f} | {results['middle_' + key][0]:.2f} | {results['after_' + key][0]:.2f} |"

    def verdict(key: str) -> str:
        before, after = results["before_" + key][0], results["after_" + key][0]
        ratio = before / after if after else float("inf")
        if ratio >= 1.2:
            return f"{ratio:.1f}x faster ({before:.2f} ms -> {after:.2f} ms)"
        if ratio <= 0.8:
            return f"slower ({before:.2f} ms -> {after:.2f} ms)"
        return f"no meaningful difference ({before:.2f} ms vs {after:.2f} ms, within run-to-run noise)"

    report = [
        "# EXPLAIN ANALYZE report - query 14 (rolling form, last 5 matches)", "",
        f"Generated {datetime.now():%Y-%m-%d %H:%M} on {rows:,} team-match rows. Median execution time of {RUNS} runs, in ms.", "",
        "| Query | BEFORE: plain view | MIDDLE: materialised view, no index | AFTER: materialised view + index (team_id, kickoff_utc) |",
        "|---|---|---|---|", row("Q14 rolling form, all teams", "full"),
        row(f"Q14 rolling form, one team (id {team_id})", "team"),
        row(f"last 10 matches of one team (Team Profile page, id {team_id})", "last10"), "",
        "## Result (computed from the measurements above)",
        f"* Q14, all teams: {verdict('full')}",
        f"* Q14, one team: {verdict('team')}",
        f"* Last 10 matches of one team: {verdict('last10')}", "",
        "Interpretation: the index lets PostgreSQL read rows already ordered by team and kickoff, so the Sort node in front of",
        "the window function (or the sort + LIMIT of a top-N query) disappears. A full scan of the whole table has to read",
        "every row anyway, so an index cannot help it much; selective per-team queries benefit most. With only about 20,000",
        "rows all variants run in milliseconds - the gap grows with the data. Always judge from the plans below.", "",
    ]
    for label, key in (("BEFORE (plain view, all teams)", "before_full"), ("AFTER (index, all teams)", "after_full"),
                       ("BEFORE (plain view, one team)", "before_team"), ("AFTER (index, one team)", "after_team"),
                       ("BEFORE (plain view, last 10 matches)", "before_last10"),
                       ("AFTER (index, last 10 matches)", "after_last10")):
        report += [f"## Plan: {label}", "```", results[key][1], "```", ""]
    target = config.DOCS_DIR / "explain_analyze_report.md"
    target.write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report[:9]))
    print(f"\nFull plans written to {target}")


if __name__ == "__main__":
    main()
