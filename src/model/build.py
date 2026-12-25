"""Mart step: fit / load Elo parameters, rebuild elo_rating and the prediction + backtest tables."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src import config
from src.load.upsert import upsert
from src.model import elo, predict

log = logging.getLogger(__name__)


def load_finished_matches(engine: Engine) -> pd.DataFrame:
    return pd.read_sql(text("""
        SELECT match_id, league_shortcut, season_start_year, kickoff_utc, home_team_id, away_team_id,
               home_goals_ft, away_goals_ft
        FROM fact_match
        WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
        ORDER BY kickoff_utc, match_id"""), engine)


def load_params(engine: Engine) -> tuple[elo.EloParams, dict] | None:
    row = pd.read_sql(text("SELECT * FROM elo_params WHERE param_id = 1"), engine)
    if row.empty:
        return None
    r = row.iloc[0]
    params = elo.EloParams(k=float(r.k_factor), home_bonus=float(r.home_bonus), theta=float(r.draw_theta))
    goal_model = {c: float(r[c]) for c in ("goal_a_home", "goal_b_home", "goal_a_away", "goal_b_away")}
    return params, goal_model


def rebuild_models(engine: Engine, refit: bool = True,
                   train_end: int = config.TRAIN_END_SEASON) -> dict:
    """Recompute everything that depends on the matches. Returns a small summary dict."""
    matches = load_finished_matches(engine)
    if matches.empty:
        return {"matches": 0}
    train = matches[matches["season_start_year"] <= train_end]
    stored = None if refit else load_params(engine)
    if stored is None:
        log.info("Fitting K, home bonus and draw width on seasons <= %s (%s matches)", train_end, len(train))
        params, train_brier, n_scored = elo.fit_parameters(train)
        _, train_match_ratings = elo.run_elo(train, params)
        goal_model = elo.fit_goal_model(train, train_match_ratings)
        param_row = pd.DataFrame([{
            "param_id": 1, "fitted_at": datetime.now(timezone.utc),
            "train_first_season": int(train["season_start_year"].min()), "train_last_season": train_end,
            "k_factor": params.k, "home_bonus": params.home_bonus, "draw_theta": params.theta,
            **goal_model, "train_brier": round(train_brier, 5), "n_train_matches": n_scored}])
        upsert(engine, param_row, "elo_params", ["param_id"])
    else:
        params, goal_model = stored

    team_rows, match_ratings = elo.run_elo(matches, params)
    base = predict.baseline_rates(train)
    predictions = predict.build_predictions(matches, match_ratings, params, goal_model, base, train_end)
    scores = predict.score_table(predictions)
    calibration = predict.calibration_table(predictions, "test")

    team_rows["rating_before"] = team_rows["rating_before"].round(2)
    team_rows["rating_after"] = team_rows["rating_after"].round(2)
    team_rows["k_factor"] = team_rows["k_factor"].round(2)
    with engine.begin() as conn:                      # full rebuild in one transaction = idempotent
        for table in ("elo_rating", "model_predictions", "model_scores", "model_calibration"):
            conn.execute(text(f"DELETE FROM {table}"))
        upsert(conn, team_rows, "elo_rating", ["team_id", "match_id"])
        upsert(conn, predictions, "model_predictions", ["match_id"])
        upsert(conn, scores, "model_scores", ["model_name", "league_shortcut", "split"])
        upsert(conn, calibration, "model_calibration", ["model_name", "outcome_class", "bucket_low"])
    return {"matches": len(matches), "elo_rows": len(team_rows), "params": params, "scores": scores}
