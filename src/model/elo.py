"""Elo rating model for football with goal-difference multiplier and a home-advantage bonus.

Leakage rule: the rating used for a match is computed ONLY from matches with an earlier kickoff.
Matches with the same kickoff are handled as one batch: every `rating_before` of the batch is read
before any rating of that batch is updated.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src import config

LN10_OVER_400 = math.log(10) / 400.0


@dataclass(frozen=True)
class EloParams:
    k: float = 20.0           # base K factor
    home_bonus: float = 65.0  # rating points added to the home team when predicting
    theta: float = 0.55       # draw width of the ordered-logit mapping


def goal_diff_multiplier(goal_diff: int) -> float:
    """World-football-Elo style multiplier: 1, 1.5, then (11 + gd) / 8 for gd >= 3."""
    gd = abs(int(goal_diff))
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11.0 + gd) / 8.0


def expected_home_score(r_home: float, r_away: float, home_bonus: float) -> float:
    """Logistic expected score of the home team (win = 1, draw = 0.5)."""
    return 1.0 / (1.0 + 10.0 ** (-(r_home + home_bonus - r_away) / 400.0))


def run_elo(matches: pd.DataFrame, params: EloParams,
            initial_rating: float = config.INITIAL_RATING) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the Elo model over finished matches in kickoff order.

    matches needs: match_id, league_shortcut, season_start_year, kickoff_utc, home_team_id,
                   away_team_id, home_goals_ft, away_goals_ft
    Returns (team_rows, match_rows):
      team_rows  : team_id, match_id, rating_before, rating_after, k_factor, is_home (2 per match)
      match_rows : match_id, rating_home, rating_away  (pre-match ratings, for predictions)
    """
    if matches.empty:
        return (pd.DataFrame(columns=["team_id", "match_id", "rating_before", "rating_after",
                                      "k_factor", "is_home"]),
                pd.DataFrame(columns=["match_id", "rating_home", "rating_away"]))
    df = matches.sort_values(["kickoff_utc", "match_id"]).reset_index(drop=True)
    first_season = int(df["season_start_year"].min())
    ratings: dict[int, float] = {}
    team_league: dict[int, str] = {}
    team_rows, match_rows = [], []

    records = list(df[["match_id", "league_shortcut", "season_start_year", "kickoff_utc", "home_team_id",
                       "away_team_id", "home_goals_ft", "away_goals_ft"]].itertuples(index=False, name=None))
    i = 0
    while i < len(records):
        j = i
        while j < len(records) and records[j][3] == records[i][3]:   # same kickoff = one batch
            j += 1
        batch = records[i:j]
        # snapshot of league averages BEFORE this batch (newcomers must not see this batch)
        league_avg: dict[str, float] = {}
        for lg in {r[1] for r in batch}:
            members = [ratings[t] for t, l in team_league.items() if l == lg]
            league_avg[lg] = sum(members) / len(members) if members else initial_rating
        before = []
        for match_id, league, season, _ko, home, away, hg, ag in batch:
            pair = []
            for team in (home, away):
                if team not in ratings:
                    ratings[team] = initial_rating if season == first_season else league_avg[league]
                pair.append(ratings[team])
            before.append((pair[0], pair[1]))
        for (match_id, league, season, _ko, home, away, hg, ag), (rh, ra) in zip(batch, before):
            exp_home = expected_home_score(rh, ra, params.home_bonus)
            actual = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
            k_eff = params.k * goal_diff_multiplier(hg - ag)
            delta = k_eff * (actual - exp_home)
            ratings[home], ratings[away] = rh + delta, ra - delta
            team_league[home] = team_league[away] = league
            team_rows.append((home, match_id, rh, rh + delta, k_eff, True))
            team_rows.append((away, match_id, ra, ra - delta, k_eff, False))
            match_rows.append((match_id, rh, ra))
        i = j
    team_df = pd.DataFrame(team_rows, columns=["team_id", "match_id", "rating_before",
                                               "rating_after", "k_factor", "is_home"])
    match_df = pd.DataFrame(match_rows, columns=["match_id", "rating_home", "rating_away"])
    return team_df, match_df


# ------------------------------------------------------------------ probabilities
def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def outcome_probs(rating_home, rating_away, home_bonus: float, theta: float):
    """Ordered-logit mapping of the rating difference to (p_home, p_draw, p_away)."""
    x = (np.asarray(rating_home, dtype=float) + home_bonus - np.asarray(rating_away, dtype=float)) * LN10_OVER_400
    p_home = _sigmoid(x - theta)
    p_away = _sigmoid(-x - theta)
    return p_home, 1.0 - p_home - p_away, p_away


def outcome_codes(home_goals, away_goals) -> np.ndarray:
    """0 = home win, 1 = draw, 2 = away win."""
    hg, ag = np.asarray(home_goals), np.asarray(away_goals)
    return np.where(hg > ag, 0, np.where(hg == ag, 1, 2))


def brier_multiclass(probs: np.ndarray, outcomes: np.ndarray) -> float:
    """Mean over matches of sum_k (p_k - y_k)^2. 0 is perfect; always-1/3 scores 0.667."""
    probs = np.asarray(probs, dtype=float)
    onehot = np.eye(3)[np.asarray(outcomes, dtype=int)]
    return float(np.mean(np.sum((probs - onehot) ** 2, axis=1)))


def log_loss_multiclass(probs: np.ndarray, outcomes: np.ndarray, eps: float = 1e-12) -> float:
    probs = np.clip(np.asarray(probs, dtype=float), eps, 1.0)
    return float(-np.mean(np.log(probs[np.arange(len(outcomes)), np.asarray(outcomes, dtype=int)])))


# ------------------------------------------------------------------ fitting (training seasons only)
K_GRID = (8, 12, 16, 20, 24, 28, 32, 40, 50)
HOME_BONUS_GRID = tuple(range(0, 130, 10))
THETA_GRID = np.round(np.arange(0.30, 0.91, 0.01), 2)


def fit_parameters(train_matches: pd.DataFrame, burn_in_seasons: int = 1) -> tuple[EloParams, float, int]:
    """Grid-search K, home bonus and draw width by multi-class Brier on the TRAINING seasons.

    The first `burn_in_seasons` seasons only warm up the ratings and are not scored.
    Pass only training matches - this function never sees the test seasons.
    Returns (best params, best training Brier, number of scored matches).
    """
    first_season = int(train_matches["season_start_year"].min())
    ordered = train_matches.sort_values(["kickoff_utc", "match_id"]).reset_index(drop=True)
    outcome_all = outcome_codes(ordered["home_goals_ft"], ordered["away_goals_ft"])
    scored = (ordered["season_start_year"] >= first_season + burn_in_seasons).to_numpy()
    outcomes = outcome_all[scored]
    best = (None, float("inf"))
    for k in K_GRID:
        for bonus in HOME_BONUS_GRID:
            _, match_df = run_elo(ordered, EloParams(k=k, home_bonus=bonus))
            joined = ordered[["match_id"]].merge(match_df, on="match_id", how="left")
            rh = joined["rating_home"].to_numpy()[scored]
            ra = joined["rating_away"].to_numpy()[scored]
            for theta in THETA_GRID:
                ph, pd_, pa = outcome_probs(rh, ra, bonus, theta)
                score = brier_multiclass(np.column_stack([ph, pd_, pa]), outcomes)
                if score < best[1]:
                    best = (EloParams(k=float(k), home_bonus=float(bonus), theta=float(theta)), score)
    return best[0], best[1], int(scored.sum())


def fit_poisson_log(x: np.ndarray, y: np.ndarray, iterations: int = 50) -> tuple[float, float]:
    """Poisson regression y ~ Poisson(exp(a + b x)) by Newton-Raphson. Returns (a, b)."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    design = np.column_stack([np.ones_like(x), x])
    beta = np.array([math.log(max(y.mean(), 1e-6)), 0.0])
    for _ in range(iterations):
        mu = np.exp(design @ beta)
        gradient = design.T @ (y - mu)
        hessian = design.T @ (design * mu[:, None])
        step = np.linalg.solve(hessian, gradient)
        beta += step
        if np.max(np.abs(step)) < 1e-10:
            break
    return float(beta[0]), float(beta[1])


def fit_goal_model(train_matches: pd.DataFrame, match_ratings: pd.DataFrame) -> dict[str, float]:
    """Fit expected goals as exp(a + b * rating_diff / 400) for the home and the away side."""
    joined = train_matches.merge(match_ratings, on="match_id")
    x = ((joined["rating_home"] - joined["rating_away"]) / 400.0).to_numpy()
    a_h, b_h = fit_poisson_log(x, joined["home_goals_ft"].to_numpy())
    a_a, b_a = fit_poisson_log(x, joined["away_goals_ft"].to_numpy())
    return {"goal_a_home": a_h, "goal_b_home": b_h, "goal_a_away": a_a, "goal_b_away": b_a}
