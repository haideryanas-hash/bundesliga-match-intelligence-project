"""Load the transformed DataFrames into PostgreSQL (all loads are upserts)."""
from __future__ import annotations

import csv
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src import config
from src.load.upsert import upsert

log = logging.getLogger(__name__)


def load_dimensions(engine: Engine, dims: dict[str, pd.DataFrame]) -> int:
    rows = 0
    with engine.begin() as conn:
        rows += upsert(conn, dims["league"], "dim_league", ["league_shortcut"])
        rows += upsert(conn, dims["team"], "dim_team", ["team_id"])
        rows += upsert(conn, dims["venue"], "dim_venue", ["venue_id"])
    return rows


def load_matches_and_goals(engine: Engine, matches: pd.DataFrame, goals: pd.DataFrame) -> int:
    """Upsert matches; replace the goals of every loaded match as a set - one transaction."""
    if matches.empty:
        return 0
    rows = 0
    with engine.begin() as conn:
        # Matches that vanished from a re-fetched league-season (volunteers deleted/recreated them)
        for (league, season), group in matches.groupby(["league_shortcut", "season_start_year"]):
            conn.execute(
                text("""DELETE FROM fact_match
                         WHERE league_shortcut = :l AND season_start_year = :s
                           AND match_id <> ALL(:ids)"""),
                {"l": league, "s": int(season), "ids": [int(i) for i in group["match_id"]]},
            )
        rows += upsert(conn, matches, "fact_match", ["match_id"])
        conn.execute(text("DELETE FROM fact_goal WHERE match_id = ANY(:ids)"),
                     {"ids": [int(i) for i in matches["match_id"]]})
        rows += upsert(conn, goals, "fact_goal", ["goal_id"])
    return rows


VALIDATION_SQL = """
WITH computed AS (
    SELECT league_shortcut, season_start_year, team_id,
           SUM(points)::int AS computed_points, COUNT(*)::int AS computed_matches
    FROM fact_team_match
    WHERE (league_shortcut, season_start_year) IN (SELECT league_shortcut, season_start_year FROM official_table)
    GROUP BY league_shortcut, season_start_year, team_id
)
INSERT INTO table_validation (league_shortcut, season_start_year, team_id, official_points,
                              computed_points, points_diff, official_matches, computed_matches, diagnosis)
SELECT COALESCE(o.league_shortcut, c.league_shortcut),
       COALESCE(o.season_start_year, c.season_start_year),
       COALESCE(o.team_id, c.team_id),
       COALESCE(o.official_points, 0),
       COALESCE(c.computed_points, 0),
       COALESCE(c.computed_points, 0) - COALESCE(o.official_points, 0),
       o.official_matches, c.computed_matches,
       CASE
         WHEN o.team_id IS NULL THEN 'TEAM_NOT_IN_OFFICIAL_TABLE'
         WHEN c.team_id IS NULL THEN 'TEAM_NOT_IN_MATCHES'
         WHEN COALESCE(c.computed_points, 0) = o.official_points
              AND COALESCE(c.computed_matches, 0) = COALESCE(o.official_matches, c.computed_matches) THEN 'OK'
         WHEN COALESCE(c.computed_matches, 0) <> COALESCE(o.official_matches, c.computed_matches)
              THEN 'MISSING_OR_EXTRA_MATCHES'
         WHEN c.computed_points > o.official_points THEN 'POINTS_DEDUCTION_CANDIDATE'
         ELSE 'OFFICIAL_HIGHER_SAME_MATCHES'
       END
FROM official_table o
FULL OUTER JOIN computed c
  ON c.league_shortcut = o.league_shortcut AND c.season_start_year = o.season_start_year
 AND c.team_id = o.team_id
ON CONFLICT (league_shortcut, season_start_year, team_id) DO UPDATE SET
    official_points = EXCLUDED.official_points, computed_points = EXCLUDED.computed_points,
    points_diff = EXCLUDED.points_diff, official_matches = EXCLUDED.official_matches,
    computed_matches = EXCLUDED.computed_matches, diagnosis = EXCLUDED.diagnosis
"""


def load_official_and_validate(engine: Engine, official: pd.DataFrame) -> int:
    """Load getbltable rows, then rebuild table_validation (computed points vs official points)."""
    if official.empty:
        return 0
    known_teams = pd.read_sql(text("SELECT team_id FROM dim_team"), engine)["team_id"]
    missing = ~official["team_id"].isin(known_teams)
    if missing.any():   # a team that never played a match in our data cannot satisfy the FK
        log.warning("Official table has %s teams without matches (ignored)", int(missing.sum()))
        official = official[~missing]
    with engine.begin() as conn:
        rows = upsert(conn, official, "official_table",
                      ["league_shortcut", "season_start_year", "team_id"])
        conn.execute(text("DELETE FROM table_validation WHERE (league_shortcut, season_start_year) IN "
                          "(SELECT league_shortcut, season_start_year FROM official_table)"))
        conn.exec_driver_sql(VALIDATION_SQL)
    return rows


def load_documented_exceptions(engine: Engine, path: Path | None = None) -> int:
    """Load docs/documented_exceptions.csv (your written explanations of points_diff <> 0)."""
    path = path or (config.DOCS_DIR / "documented_exceptions.csv")
    if not path.exists():
        return 0
    with path.open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r.get("explanation", "").strip()]
    if not rows:
        return 0
    df = pd.DataFrame(rows)[["league_shortcut", "season_start_year", "team_id", "explanation"]]
    df["season_start_year"] = df["season_start_year"].astype(int)
    df["team_id"] = df["team_id"].astype(int)
    return upsert(engine, df, "documented_exception", ["league_shortcut", "season_start_year", "team_id"])
