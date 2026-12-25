"""Generate docs/report_generated.md with REAL numbers from your database.

    python -m src.report

Copy the sections into your final report (workflow, insights, exceptions, model verdict).
Nothing in this file is typed in by hand - every number comes from a SQL query.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import text

from src import config
from src.db import get_engine
from src.sqlfile import load_queries


def md_table(df: pd.DataFrame, max_rows: int = 40) -> str:
    if df.empty:
        return "_(no rows)_"
    shown = df.head(max_rows).astype(object).where(df.head(max_rows).notna(), "")
    lines = ["| " + " | ".join(map(str, shown.columns)) + " |", "|" + "---|" * len(shown.columns)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in shown.itertuples(index=False)]
    if len(df) > max_rows:
        lines.append(f"\n_({len(df) - max_rows} more rows not shown)_")
    return "\n".join(lines)


def main() -> None:
    engine = get_engine()
    q = {item["id"]: item["sql"] for item in load_queries()}

    def run(sql: str) -> pd.DataFrame:
        with engine.connect() as conn:
            return pd.read_sql(text(sql), conn)

    out = [f"# Bundesliga Match Intelligence - generated results ({datetime.now():%Y-%m-%d %H:%M})", ""]
    counts = run("""SELECT 'fact_match' AS "table", COUNT(*) AS rows FROM fact_match UNION ALL SELECT 'fact_goal', COUNT(*) FROM fact_goal
                    UNION ALL SELECT 'elo_rating', COUNT(*) FROM elo_rating UNION ALL SELECT 'sim_results', COUNT(*) FROM sim_results""")
    out += ["## 1. Data loaded", md_table(counts), ""]
    comp = run("SELECT * FROM season_completeness WHERE NOT is_complete ORDER BY 1, 2")
    out += ["## 2. Seasons that are NOT complete (306 matches, all finished)",
            md_table(comp) if not comp.empty else "All league-seasons are complete.", ""]
    out += ["## 3. Points exceptions against the official table (explain each one!)", md_table(run(q["q11a_points_exceptions"])),
            "", "Same points but a different number of matches:", md_table(run(q["q11b_match_count_exceptions"])), ""]
    out += ["## 4. Goal rows vs final score", md_table(run(q["q12a_goal_rows_vs_score"])), ""]
    out += ["## 5. Home advantage", md_table(run(q["q02b_lowest_home_win_rate"])), "", md_table(run(q["q03_closed_stadiums"])), ""]
    params = run("SELECT * FROM elo_params")
    out += ["## 6. Model", md_table(params), ""]
    scores = run("SELECT * FROM model_scores WHERE split = 'test' ORDER BY league_shortcut, brier")
    out += ["Brier score on the TEST seasons (2019 onwards; lower is better):", md_table(scores), ""]
    base = scores[(scores.model_name == "baseline") & (scores.league_shortcut == "ALL")]["brier"].astype(float)
    elo = scores[(scores.model_name == "elo") & (scores.league_shortcut == "ALL")]["brier"].astype(float)
    if len(base) and len(elo):
        gain = 100 * (base.iloc[0] - elo.iloc[0]) / base.iloc[0]
        out += [f"**Verdict:** the Elo model {'beats' if gain > 0 else 'does not beat'} the naive baseline by {gain:.2f}% (Brier).", ""]
    out += ["Elo favourite wins:", md_table(run(q["q17_elo_favourite_wins"])), ""]
    out += ["## 7. Promoted teams: does Elo before promotion predict first-season points?",
            md_table(run(q["q15b_promoted_summary"])), ""]
    out += ["## 8. Data-quality rules (latest run)", md_table(run("""SELECT rule_name, severity, passed, failed_rows
            FROM dq_results WHERE check_id IN (SELECT MAX(check_id) FROM dq_results GROUP BY rule_name)
            ORDER BY passed, severity, rule_name""")), ""]
    perf = config.DOCS_DIR / "explain_analyze_report.md"
    if perf.exists():
        out += ["## 9. EXPLAIN ANALYZE", perf.read_text(encoding="utf-8").split("## Plan")[0], ""]
    target = config.DOCS_DIR / "report_generated.md"
    target.write_text("\n".join(out), encoding="utf-8")
    print(f"Written {target}")


if __name__ == "__main__":
    main()
