"""Predictions, baseline, backtest scores and calibration tables."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.model.elo import brier_multiclass, log_loss_multiclass, outcome_codes, outcome_probs

MAX_GOALS = 10
_FACT = np.array([math.factorial(k) for k in range(MAX_GOALS + 1)], dtype=float)
BUCKET_EDGES = np.round(np.arange(0.0, 1.01, 0.1), 2)


def poisson_pmf(lam: np.ndarray, max_goals: int = MAX_GOALS) -> np.ndarray:
    """P(goals = 0..max_goals) for each lambda -> array (n, max_goals + 1)."""
    lam = np.asarray(lam, dtype=float).reshape(-1, 1)
    goals = np.arange(max_goals + 1).reshape(1, -1)
    return np.exp(-lam) * lam ** goals / _FACT[: max_goals + 1]


def expected_goals(rating_home, rating_away, goal_model: dict) -> tuple[np.ndarray, np.ndarray]:
    """Expected goals (lambda home, lambda away) from the fitted Poisson goal model."""
    x = (np.asarray(rating_home, dtype=float) - np.asarray(rating_away, dtype=float)) / 400.0
    lam_home = np.exp(goal_model["goal_a_home"] + goal_model["goal_b_home"] * x)
    lam_away = np.exp(goal_model["goal_a_away"] + goal_model["goal_b_away"] * x)
    return lam_home, lam_away


def scoreline_matrix(lam_home: float, lam_away: float, max_goals: int = 7) -> np.ndarray:
    """Matrix [home goals, away goals] of independent-Poisson scoreline probabilities."""
    return np.outer(poisson_pmf([lam_home], max_goals)[0], poisson_pmf([lam_away], max_goals)[0])


def poisson_outcome_probs(lam_home: np.ndarray, lam_away: np.ndarray) -> np.ndarray:
    """(n, 3) array of P(home win), P(draw), P(away win) from independent Poisson goals."""
    ph, pa = poisson_pmf(lam_home), poisson_pmf(lam_away)
    joint = ph[:, :, None] * pa[:, None, :]
    home = np.tril(np.ones((MAX_GOALS + 1, MAX_GOALS + 1)), -1)      # home goals > away goals
    draw = np.eye(MAX_GOALS + 1)
    p_home = (joint * home).sum(axis=(1, 2))
    p_draw = (joint * draw).sum(axis=(1, 2))
    p_away = (joint * home.T).sum(axis=(1, 2))
    total = p_home + p_draw + p_away
    return np.column_stack([p_home, p_draw, p_away]) / total[:, None]


def baseline_rates(train_matches: pd.DataFrame) -> dict[str, tuple[float, float, float]]:
    """Naive baseline: historical home / draw / away rates of the training seasons, per league."""
    rates = {}
    for league, group in train_matches.groupby("league_shortcut"):
        codes = outcome_codes(group["home_goals_ft"], group["away_goals_ft"])
        rates[league] = tuple(float(np.mean(codes == k)) for k in range(3))
    return rates


def build_predictions(matches: pd.DataFrame, match_ratings: pd.DataFrame, params,
                      goal_model: dict, base: dict, train_end_season: int) -> pd.DataFrame:
    """One prediction row per finished match (pre-match ratings only)."""
    df = matches.merge(match_ratings, on="match_id")
    p_home, p_draw, p_away = outcome_probs(df["rating_home"], df["rating_away"], params.home_bonus, params.theta)
    lam_h, lam_a = expected_goals(df["rating_home"], df["rating_away"], goal_model)
    pois = poisson_outcome_probs(lam_h, lam_a)
    base_arr = np.array([base[lg] for lg in df["league_shortcut"]])
    codes = outcome_codes(df["home_goals_ft"], df["away_goals_ft"])
    out = pd.DataFrame({
        "match_id": df["match_id"], "league_shortcut": df["league_shortcut"],
        "season_start_year": df["season_start_year"],
        "is_test": df["season_start_year"] > train_end_season,
        "rating_home": df["rating_home"].round(2), "rating_away": df["rating_away"].round(2),
        "p_home": p_home, "p_draw": p_draw, "p_away": p_away,
        "pp_home": pois[:, 0], "pp_draw": pois[:, 1], "pp_away": pois[:, 2],
        "b_home": base_arr[:, 0], "b_draw": base_arr[:, 1], "b_away": base_arr[:, 2],
        "outcome": np.array(list("HDA"))[codes],
    })
    for col in ["p_home", "p_draw", "p_away", "pp_home", "pp_draw", "pp_away", "b_home", "b_draw", "b_away"]:
        out[col] = out[col].clip(0, 1).round(6)
    return out


MODELS = {"elo": ("p_home", "p_draw", "p_away"),
          "elo_poisson": ("pp_home", "pp_draw", "pp_away"),
          "baseline": ("b_home", "b_draw", "b_away")}


def score_table(pred: pd.DataFrame) -> pd.DataFrame:
    """Brier score and log loss per model, league ('ALL' = both) and split (train / test)."""
    rows = []
    for name, cols in MODELS.items():
        for split, flag in (("train", False), ("test", True)):
            subset = pred[pred["is_test"] == flag]
            for league in ["ALL"] + sorted(subset["league_shortcut"].unique()):
                part = subset if league == "ALL" else subset[subset["league_shortcut"] == league]
                if part.empty:
                    continue
                probs = part[list(cols)].to_numpy(dtype=float)
                outcomes = part["outcome"].map({"H": 0, "D": 1, "A": 2}).to_numpy()
                rows.append({"model_name": name, "league_shortcut": league, "split": split,
                             "n_matches": len(part), "brier": round(brier_multiclass(probs, outcomes), 5),
                             "log_loss": round(log_loss_multiclass(probs, outcomes), 5)})
    return pd.DataFrame(rows)


def calibration_table(pred: pd.DataFrame, split: str = "test") -> pd.DataFrame:
    """Predicted-probability buckets vs actual frequency, per model and outcome class."""
    subset = pred[pred["is_test"] == (split == "test")]
    rows = []
    for name, cols in MODELS.items():
        probs = subset[list(cols)].to_numpy(dtype=float)
        onehot = np.eye(3)[subset["outcome"].map({"H": 0, "D": 1, "A": 2}).to_numpy()]
        for label, idx in (("H", [0]), ("D", [1]), ("A", [2]), ("ALL", [0, 1, 2])):
            p, y = probs[:, idx].ravel(), onehot[:, idx].ravel()
            bucket = np.minimum(np.digitize(p, BUCKET_EDGES[1:-1], right=False), 9)
            for b in range(10):
                mask = bucket == b
                if mask.sum() == 0:
                    continue
                rows.append({"model_name": name, "outcome_class": label,
                             "bucket_low": float(BUCKET_EDGES[b]), "bucket_high": float(BUCKET_EDGES[b + 1]),
                             "n": int(mask.sum()), "mean_predicted": round(float(p[mask].mean()), 6),
                             "actual_frequency": round(float(y[mask].mean()), 6)})
    return pd.DataFrame(rows)
