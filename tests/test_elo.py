"""Elo model tests, including the no-data-leakage proof."""
import numpy as np
import pandas as pd
import pytest

from src.model import elo
from src.model.elo import EloParams, brier_multiclass, goal_diff_multiplier, outcome_probs, run_elo

PARAMS = EloParams(k=20, home_bonus=60, theta=0.55)


def make_matches(n=60, seed=3):
    rng = np.random.default_rng(seed)
    rows, mid = [], 0
    for i in range(n):
        home, away = rng.choice([1, 2, 3, 4], size=2, replace=False)
        mid += 1
        rows.append({"match_id": mid, "league_shortcut": "bl1", "season_start_year": 2010 + i // 30,
                     "kickoff_utc": pd.Timestamp("2010-08-01", tz="UTC") + pd.Timedelta(days=7 * i),
                     "home_team_id": int(home), "away_team_id": int(away),
                     "home_goals_ft": int(rng.poisson(1.5)), "away_goals_ft": int(rng.poisson(1.1))})
    return pd.DataFrame(rows)


def test_goal_difference_multiplier():
    assert [goal_diff_multiplier(g) for g in (0, 1, -1, 2, -2)] == [1.0, 1.0, 1.0, 1.5, 1.5]
    assert goal_diff_multiplier(3) == pytest.approx(14 / 8) and goal_diff_multiplier(-4) == pytest.approx(15 / 8)


def test_rating_changes_are_zero_sum_and_start_at_1500():
    team_rows, _ = run_elo(make_matches(), PARAMS)
    assert team_rows.iloc[0]["rating_before"] == 1500.0
    delta = (team_rows["rating_after"] - team_rows["rating_before"]).groupby(team_rows["match_id"]).sum()
    assert np.allclose(delta, 0.0)


def test_no_leakage_rating_before_ignores_the_match_itself_and_the_future():
    """Change the result of match i and of EVERY later match: rating_before of match i must not move."""
    matches = make_matches()
    _, base = run_elo(matches, PARAMS)
    base = base.set_index("match_id")
    for i in (0, 10, 25, 40, 59):
        changed = matches.copy()
        future = changed.index >= i
        changed.loc[future, "home_goals_ft"] = (changed.loc[future, "home_goals_ft"] + 3) % 7
        changed.loc[future, "away_goals_ft"] = (changed.loc[future, "away_goals_ft"] + 1) % 5
        _, alt = run_elo(changed, PARAMS)
        alt = alt.set_index("match_id")
        mid = matches.loc[i, "match_id"]
        assert alt.loc[mid, "rating_home"] == base.loc[mid, "rating_home"]
        assert alt.loc[mid, "rating_away"] == base.loc[mid, "rating_away"]
        earlier = matches.loc[matches.index < i, "match_id"]
        assert alt.loc[earlier].equals(base.loc[earlier])


def test_rating_before_equals_rating_after_of_the_previous_match():
    team_rows, _ = run_elo(make_matches(), PARAMS)
    kickoff = make_matches().set_index("match_id")["kickoff_utc"]
    team_rows["kickoff"] = team_rows["match_id"].map(kickoff)
    for _, group in team_rows.sort_values("kickoff").groupby("team_id"):
        assert np.allclose(group["rating_before"].iloc[1:].to_numpy(), group["rating_after"].iloc[:-1].to_numpy())


def test_input_order_does_not_matter():
    matches = make_matches()
    shuffled = matches.sample(frac=1, random_state=1)
    a = run_elo(matches, PARAMS)[0].sort_values(["match_id", "team_id"]).reset_index(drop=True)
    b = run_elo(shuffled, PARAMS)[0].sort_values(["match_id", "team_id"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_newcomer_starts_at_league_average_and_not_from_same_kickoff_results():
    ko = lambda d: pd.Timestamp(d, tz="UTC")  # noqa: E731
    season1 = [(1, 2010, "2010-08-01", 1, 2, 3, 0), (2, 2010, "2010-08-08", 2, 1, 0, 1)]
    def build(result_same_kickoff):
        rows = season1 + [(3, 2011, "2011-08-01", 1, 2, *result_same_kickoff), (4, 2011, "2011-08-01", 5, 6, 1, 1)]
        return pd.DataFrame([{"match_id": m, "league_shortcut": "bl1", "season_start_year": s, "kickoff_utc": ko(d),
                              "home_team_id": h, "away_team_id": a, "home_goals_ft": hg, "away_goals_ft": ag}
                             for m, s, d, h, a, hg, ag in rows])
    _, win = run_elo(build((5, 0)), PARAMS)
    _, loss = run_elo(build((0, 5)), PARAMS)
    newcomer_win = win.set_index("match_id").loc[4, ["rating_home", "rating_away"]]
    newcomer_loss = loss.set_index("match_id").loc[4, ["rating_home", "rating_away"]]
    assert newcomer_win.equals(newcomer_loss)                       # same-kickoff result did not leak
    team_rows, _ = run_elo(build((5, 0)), PARAMS)
    before_season2 = team_rows[team_rows.match_id == 2].set_index("team_id")["rating_after"]
    assert newcomer_win["rating_home"] == pytest.approx(before_season2.mean())


def test_probabilities_sum_to_one_and_favour_the_stronger_home_team():
    ph, pdw, pa = outcome_probs(np.array([1700.0, 1500.0]), np.array([1400.0, 1500.0]), 60, 0.55)
    assert np.allclose(ph + pdw + pa, 1.0) and (pdw > 0).all()
    assert ph[0] > pa[0] and ph[1] > pa[1]                          # home bonus favours home when equal


def test_brier_score_hand_calculated():
    probs = np.array([[0.5, 0.3, 0.2], [0.2, 0.2, 0.6]])
    outcomes = np.array([0, 2])
    # match 1: .25 + .09 + .04 = .38 ; match 2: .04 + .04 + .16 = .24 ; mean = .31
    assert brier_multiclass(probs, outcomes) == pytest.approx(0.31)
    assert brier_multiclass(np.full((3, 3), 1 / 3), np.array([0, 1, 2])) == pytest.approx(2 / 3)


def test_poisson_regression_recovers_known_coefficients():
    rng = np.random.default_rng(0)
    x = rng.normal(size=20000)
    y = rng.poisson(np.exp(0.3 + 0.5 * x))
    a, b = elo.fit_poisson_log(x, y)
    assert a == pytest.approx(0.3, abs=0.03) and b == pytest.approx(0.5, abs=0.03)
