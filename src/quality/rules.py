"""Data-quality rules. Each rule is a SQL query that returns the number of FAILING rows.

Results are written to dq_results. A failed ERROR rule of the 'core' stage stops the load of the
mart tables (Elo, predictions, simulations). Seasons that are not complete are reported (WARN),
never hidden.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)


class DataQualityError(RuntimeError):
    """Raised when at least one ERROR rule fails."""


@dataclass(frozen=True)
class Rule:
    name: str
    table: str
    severity: str      # 'ERROR' or 'WARN'
    stage: str         # 'core' (before marts) or 'mart' (after marts)
    sql: str           # returns ONE number = failing rows


RULES: list[Rule] = [
    # ------------------------------------------------------------- core stage
    Rule("all_league_seasons_loaded", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM (SELECT l.league_shortcut, s AS season
                              FROM dim_league l CROSS JOIN generate_series(:first, :last) s) x
        LEFT JOIN season_completeness c ON c.league_shortcut = x.league_shortcut AND c.season_start_year = x.season
        WHERE c.n_matches IS NULL"""),
    Rule("season_has_306_matches", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM season_completeness WHERE n_matches <> 306"""),
    Rule("complete_season_all_matches_finished", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM season_completeness WHERE n_matches = 306 AND n_finished <> 306
          AND season_start_year < :last"""),
    Rule("team_plays_34_matches_in_complete_season", "fact_match", "ERROR", "core", """
        SELECT COUNT(*) FROM (
            SELECT t.league_shortcut, t.season_start_year, t.team_id, COUNT(*) AS n
            FROM (SELECT league_shortcut, season_start_year, home_team_id AS team_id FROM fact_match
                  UNION ALL SELECT league_shortcut, season_start_year, away_team_id FROM fact_match) t
            JOIN season_completeness c USING (league_shortcut, season_start_year)
            WHERE c.n_matches = 306
            GROUP BY 1, 2, 3 HAVING COUNT(*) <> 34) bad"""),
    Rule("home_team_differs_from_away_team", "fact_match", "ERROR", "core",
         "SELECT COUNT(*) FROM fact_match WHERE home_team_id = away_team_id"),
    Rule("no_negative_scores", "fact_match", "ERROR", "core", """
        SELECT COUNT(*) FROM fact_match
        WHERE LEAST(home_goals_ht, away_goals_ht, home_goals_ft, away_goals_ft) < 0"""),
    Rule("kickoff_inside_season_window", "fact_match", "ERROR", "core", """
        SELECT COUNT(*) FROM fact_match
        WHERE kickoff_utc < make_timestamptz(season_start_year, 7, 1, 0, 0, 0, 'UTC')
           OR kickoff_utc >= make_timestamptz(season_start_year + 1, 8, 1, 0, 0, 0, 'UTC')"""),
    Rule("goal_match_exists_in_fact_match", "fact_goal", "ERROR", "core", """
        SELECT COUNT(*) FROM fact_goal g LEFT JOIN fact_match m USING (match_id) WHERE m.match_id IS NULL"""),
    Rule("team_plays_once_per_matchday", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM (
            SELECT league_shortcut, season_start_year, matchday, team_id
            FROM (SELECT league_shortcut, season_start_year, matchday, home_team_id AS team_id FROM fact_match
                  UNION ALL SELECT league_shortcut, season_start_year, matchday, away_team_id FROM fact_match) t
            GROUP BY 1, 2, 3, 4 HAVING COUNT(*) > 1) bad"""),
    Rule("finished_match_has_final_score", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM fact_match WHERE is_finished AND (home_goals_ft IS NULL OR away_goals_ft IS NULL)"""),
    Rule("halftime_goals_not_above_final_goals", "fact_match", "WARN", "core", """
        SELECT COUNT(*) FROM fact_match WHERE home_goals_ht > home_goals_ft OR away_goals_ht > away_goals_ft"""),
    Rule("attendance_plausible_0_to_100000", "fact_match", "WARN", "core",
         "SELECT COUNT(*) FROM fact_match WHERE attendance > 100000"),
    Rule("goal_rows_equal_final_goals", "fact_goal", "WARN", "core", """
        SELECT COUNT(*) FROM fact_match m
        LEFT JOIN (SELECT match_id, COUNT(*) AS n FROM fact_goal GROUP BY match_id) g USING (match_id)
        WHERE m.is_finished AND m.home_goals_ft IS NOT NULL
          AND COALESCE(g.n, 0) <> m.home_goals_ft + m.away_goals_ft"""),
    Rule("goal_row_has_positive_running_score", "fact_goal", "WARN", "core", """
        SELECT COUNT(*) FROM fact_goal WHERE score_home_after + score_away_after = 0"""),
    Rule("points_diff_zero_except_documented", "table_validation", "WARN", "core", """
        SELECT COUNT(*) FROM table_validation v
        LEFT JOIN documented_exception d USING (league_shortcut, season_start_year, team_id)
        WHERE v.points_diff <> 0 AND d.team_id IS NULL"""),
    Rule("official_table_has_18_teams", "table_validation", "WARN", "core", """
        SELECT COUNT(*) FROM (SELECT 1 FROM table_validation GROUP BY league_shortcut, season_start_year
                              HAVING COUNT(*) <> 18) x"""),
    # ------------------------------------------------------------- mart stage
    Rule("elo_two_rows_per_finished_match", "elo_rating", "ERROR", "mart", """
        SELECT COUNT(*) FROM fact_match m
        LEFT JOIN (SELECT match_id, COUNT(*) AS n FROM elo_rating GROUP BY match_id) e USING (match_id)
        WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND COALESCE(e.n, 0) <> 2"""),
    Rule("elo_never_null_and_between_1000_and_2200", "elo_rating", "ERROR", "mart", """
        SELECT COUNT(*) FROM elo_rating
        WHERE rating_before IS NULL OR rating_after IS NULL
           OR rating_before NOT BETWEEN 1000 AND 2200 OR rating_after NOT BETWEEN 1000 AND 2200"""),
    Rule("p_title_sums_to_1_per_simulation", "sim_results", "ERROR", "mart", """
        SELECT COUNT(*) FROM (SELECT 1 FROM sim_results
            GROUP BY league_shortcut, season_start_year, as_of_matchday
            HAVING ABS(SUM(p_title) - 1) > 0.001) x"""),
    Rule("p_top4_and_relegation_sums_per_simulation", "sim_results", "ERROR", "mart", """
        SELECT COUNT(*) FROM (SELECT 1 FROM sim_results
            GROUP BY league_shortcut, season_start_year, as_of_matchday
            HAVING ABS(SUM(p_top4) - 4) > 0.002 OR ABS(SUM(p_relegation) - 3) > 0.002) x"""),
    Rule("prediction_probabilities_sum_to_1", "model_predictions", "ERROR", "mart", """
        SELECT COUNT(*) FROM model_predictions
        WHERE ABS(p_home + p_draw + p_away - 1) > 0.0001 OR ABS(pp_home + pp_draw + pp_away - 1) > 0.0001"""),
]


def run_checks(engine: Engine, stage: str, run_id: int, first: int, last: int) -> list[dict]:
    """Run all rules of one stage, store pass/fail in dq_results, raise on failed ERROR rules."""
    results = []
    for rule in (r for r in RULES if r.stage == stage):
        with engine.begin() as conn:
            failed = int(conn.execute(text(rule.sql), {"first": first, "last": last}).scalar() or 0)
            conn.execute(text("""INSERT INTO dq_results (run_id, rule_name, table_name, severity, passed, failed_rows)
                                 VALUES (:r, :n, :t, :s, :p, :f)"""),
                         {"r": run_id, "n": rule.name, "t": rule.table, "s": rule.severity,
                          "p": failed == 0, "f": failed})
        results.append({"rule": rule.name, "severity": rule.severity, "passed": failed == 0, "failed_rows": failed})
        level = logging.INFO if failed == 0 else (logging.ERROR if rule.severity == "ERROR" else logging.WARNING)
        log.log(level, "DQ %-5s %-48s %s (%s failing)", rule.severity, rule.name,
                "PASS" if failed == 0 else "FAIL", failed)
    errors = [r for r in results if r["severity"] == "ERROR" and not r["passed"]]
    if errors:
        raise DataQualityError("ERROR rules failed: " + ", ".join(r["rule"] for r in errors))
    return results
