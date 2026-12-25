"""Monte Carlo simulation tests (pure numpy, no database)."""
import numpy as np
import pytest

from src.model.simulate import simulate_table
from src.model.predict import poisson_outcome_probs, scoreline_matrix


def round_robin_fixtures(n):
    home, away = zip(*[(i, j) for i in range(n) for j in range(n) if i != j])
    return np.array(home), np.array(away)


def test_probabilities_sum_correctly_and_are_reproducible():
    n = 8
    home, away = round_robin_fixtures(n)
    lam = np.full(len(home), 1.3)
    args = (list(range(n)), np.zeros(n), np.zeros(n), np.zeros(n), home, away, lam, lam, 4000)
    one = simulate_table(*args, np.random.default_rng(1))
    two = simulate_table(*args, np.random.default_rng(1))
    assert one["p_title"].sum() == pytest.approx(1.0)
    assert one["p_top4"].sum() == pytest.approx(4.0)
    assert one["p_relegation"].sum() == pytest.approx(3.0)
    assert one.equals(two)


def test_team_with_unreachable_lead_always_wins_the_title():
    n = 6
    home, away = round_robin_fixtures(n)
    lam = np.full(len(home), 1.2)
    points0 = np.array([500.0, 0, 0, 0, 0, 0])
    res = simulate_table(list(range(n)), points0, np.zeros(n), np.zeros(n), home, away, lam, lam, 500,
                         np.random.default_rng(0))
    assert res.loc[0, "p_title"] == 1.0 and res.loc[0, "p_relegation"] == 0.0


def test_no_goals_means_every_remaining_match_is_a_draw():
    n = 4
    home, away = round_robin_fixtures(n)           # each team plays 6 matches
    zero = np.zeros(len(home))
    res = simulate_table(list(range(n)), np.arange(n, dtype=float), np.zeros(n), np.zeros(n), home, away, zero, zero,
                         50, np.random.default_rng(0), n_relegated=1, n_top=2)
    assert np.allclose(res["expected_points"], np.arange(n) + 6.0)


def test_no_remaining_fixtures_returns_the_current_table():
    res = simulate_table([10, 11, 12], np.array([9.0, 6.0, 3.0]), np.zeros(3), np.zeros(3),
                         np.array([], dtype=int), np.array([], dtype=int), np.array([]), np.array([]), 100,
                         np.random.default_rng(0), n_relegated=1, n_top=2)
    assert list(res.loc[res["p_title"] == 1.0, "team_id"]) == [10]
    assert list(res.loc[res["p_relegation"] == 1.0, "team_id"]) == [12]


def test_scoreline_matrix_and_poisson_outcomes_are_proper_distributions():
    grid = scoreline_matrix(1.6, 1.1, 10)
    assert grid.sum() == pytest.approx(1.0, abs=1e-4)
    probs = poisson_outcome_probs(np.array([1.6]), np.array([1.1]))
    assert probs.sum() == pytest.approx(1.0) and probs[0, 0] > probs[0, 2]
