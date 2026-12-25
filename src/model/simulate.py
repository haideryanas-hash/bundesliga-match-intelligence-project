"""Monte Carlo season simulation (fully vectorised with numpy).

For one league-season and a matchday N:
  * the table so far = matches finished by the end of matchday N
  * ratings = Elo ratings after those matches (nothing from the future)
  * every remaining fixture gets Poisson goals whose means come from the Elo goal model
  * all `n_sims` seasons are drawn at once as (n_sims x fixtures) arrays - no Python loop
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src import config
from src.load.upsert import upsert
from src.model.build import load_params
from src.model.predict import expected_goals

log = logging.getLogger(__name__)


def simulate_table(team_ids: list[int], points0: np.ndarray, gd0: np.ndarray, gf0: np.ndarray,
                   home_idx: np.ndarray, away_idx: np.ndarray, lam_home: np.ndarray, lam_away: np.ndarray,
                   n_sims: int, rng: np.random.Generator, n_relegated: int = 3, n_top: int = 4) -> pd.DataFrame:
    """Simulate the remaining fixtures n_sims times and summarise the final-table distribution."""
    n_teams, n_fix = len(team_ids), len(home_idx)
    hg = rng.poisson(lam_home, size=(n_sims, n_fix))
    ag = rng.poisson(lam_away, size=(n_sims, n_fix))
    home_pts = np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
    away_pts = np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
    home_onehot = np.zeros((n_fix, n_teams)); home_onehot[np.arange(n_fix), home_idx] = 1.0
    away_onehot = np.zeros((n_fix, n_teams)); away_onehot[np.arange(n_fix), away_idx] = 1.0
    points = points0 + home_pts @ home_onehot + away_pts @ away_onehot
    goal_diff = gd0 + (hg - ag) @ home_onehot + (ag - hg) @ away_onehot
    goals_for = gf0 + hg @ home_onehot + ag @ away_onehot
    # Bundesliga order: points, goal difference, goals scored (tiny noise breaks exact ties)
    key = points * 1e6 + (goal_diff + 1000) * 1e3 + goals_for + rng.random(points.shape) * 0.5
    order = np.argsort(-key, axis=1)                         # (n_sims, n_teams): team index by rank
    title = np.bincount(order[:, 0], minlength=n_teams) / n_sims
    top = np.bincount(order[:, :n_top].ravel(), minlength=n_teams) / n_sims
    relegated = np.bincount(order[:, -n_relegated:].ravel(), minlength=n_teams) / n_sims
    return pd.DataFrame({"team_id": team_ids, "expected_points": points.mean(axis=0),
                         "p_title": title, "p_top4": top, "p_relegation": relegated})


def latest_matchday(engine: Engine, league: str, season: int) -> int | None:
    with engine.connect() as conn:
        return conn.execute(
            text("""SELECT MAX(matchday) FROM fact_match WHERE league_shortcut = :l
                    AND season_start_year = :s AND is_finished AND home_goals_ft IS NOT NULL"""),
            {"l": league, "s": season}).scalar()


def simulate_season(engine: Engine, league: str, season: int, as_of_matchday: int,
                    n_sims: int = config.N_SIMS, seed: int | None = config.RANDOM_SEED,
                    store: bool = True) -> pd.DataFrame:
    """Simulate the rest of a season as of a matchday and (optionally) store sim_results."""
    stored = load_params(engine)
    if stored is None:
        raise RuntimeError("Elo parameters missing - run the pipeline (update Elo step) first")
    _, goal_model = stored
    matches = pd.read_sql(text("""
        SELECT match_id, matchday, kickoff_utc, home_team_id, away_team_id, home_goals_ft, away_goals_ft,
               (is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL) AS done
        FROM fact_match WHERE league_shortcut = :l AND season_start_year = :s"""),
        engine, params={"l": league, "s": season})
    if matches.empty:
        raise ValueError(f"No matches for {league} {season}")
    boundary = matches[(matches["matchday"] == as_of_matchday) & matches["done"]]["kickoff_utc"]
    if boundary.empty:
        raise ValueError(f"Matchday {as_of_matchday} has no finished matches in {league} {season}")
    cutoff = boundary.max()
    played = matches[matches["done"] & (matches["kickoff_utc"] <= cutoff)]
    remaining = matches[~matches["match_id"].isin(played["match_id"])]

    team_ids = sorted(set(matches["home_team_id"]) | set(matches["away_team_id"]))
    index = {t: i for i, t in enumerate(team_ids)}
    n_teams = len(team_ids)

    points0, gd0, gf0 = np.zeros(n_teams), np.zeros(n_teams), np.zeros(n_teams)
    for r in played.itertuples():
        h, a = index[r.home_team_id], index[r.away_team_id]
        hg, ag = int(r.home_goals_ft), int(r.away_goals_ft)
        points0[h] += 3 if hg > ag else (1 if hg == ag else 0)
        points0[a] += 3 if ag > hg else (1 if hg == ag else 0)
        gd0[h] += hg - ag; gd0[a] += ag - hg
        gf0[h] += hg; gf0[a] += ag

    ratings = pd.read_sql(text("""
        SELECT DISTINCT ON (e.team_id) e.team_id, e.rating_after
        FROM elo_rating e JOIN fact_match m USING (match_id)
        WHERE m.kickoff_utc <= :cutoff AND e.team_id = ANY(:teams)
        ORDER BY e.team_id, m.kickoff_utc DESC, m.match_id DESC"""),
        engine, params={"cutoff": cutoff, "teams": team_ids}).set_index("team_id")["rating_after"]
    fallback = float(ratings.mean()) if len(ratings) else config.INITIAL_RATING
    rating_of = {t: float(ratings.get(t, fallback)) for t in team_ids}

    home_idx = np.array([index[t] for t in remaining["home_team_id"]], dtype=int)
    away_idx = np.array([index[t] for t in remaining["away_team_id"]], dtype=int)
    lam_h, lam_a = expected_goals([rating_of[t] for t in remaining["home_team_id"]],
                                  [rating_of[t] for t in remaining["away_team_id"]], goal_model)
    rng = np.random.default_rng(seed)
    result = simulate_table(team_ids, points0, gd0, gf0, home_idx, away_idx,
                            np.asarray(lam_h), np.asarray(lam_a), n_sims, rng)
    result.insert(0, "league_shortcut", league)
    result.insert(1, "season_start_year", season)
    result.insert(2, "as_of_matchday", as_of_matchday)
    result["expected_points"] = result["expected_points"].round(1)
    for col in ("p_title", "p_top4", "p_relegation"):
        result[col] = result[col].round(4)
    result["n_sims"] = n_sims
    result["run_at"] = datetime.now(timezone.utc)
    if store:
        upsert(engine, result, "sim_results", ["league_shortcut", "season_start_year", "as_of_matchday", "team_id"])
    return result


def simulate_all_matchdays(engine: Engine, league: str, season: int, n_sims: int = config.N_SIMS,
                           seed: int | None = config.RANDOM_SEED) -> int:
    """Simulate as of every matchday that has finished matches. Returns rows stored."""
    last = latest_matchday(engine, league, season)
    rows = 0
    for matchday in range(1, (last or 0) + 1):
        try:
            rows += len(simulate_season(engine, league, season, matchday, n_sims, seed))
        except ValueError as error:
            log.warning("Skipped %s %s matchday %s: %s", league, season, matchday, error)
    return rows


if __name__ == "__main__":
    import argparse
    from src.db import get_engine

    parser = argparse.ArgumentParser(description="Run season simulations and store sim_results")
    parser.add_argument("--league", default="bl1")
    parser.add_argument("--season", type=int, default=config.LAST_SEASON)
    parser.add_argument("--matchday", type=int, help="simulate only as of this matchday")
    parser.add_argument("--n-sims", type=int, default=config.N_SIMS)
    args = parser.parse_args()
    eng = get_engine()
    if args.matchday:
        print(simulate_season(eng, args.league, args.season, args.matchday, args.n_sims).to_string())
    else:
        print("rows stored:", simulate_all_matchdays(eng, args.league, args.season, args.n_sims))
