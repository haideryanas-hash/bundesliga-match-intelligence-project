"""Parser / cleaning tests. Fixtures are two REAL match objects copied from the OpenLigaDB API."""
import json
from pathlib import Path

import pandas as pd

from src.transform import parse

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "real_api_matches.json").read_text(encoding="utf-8"))
GLADBACH_LEVERKUSEN, HEIDENHEIM_LEIPZIG = FIXTURE


def test_final_and_halftime_score_are_found_by_name_and_type():
    assert parse.pick_result(GLADBACH_LEVERKUSEN["matchResults"], "final") == (2, 3)
    assert parse.pick_result(GLADBACH_LEVERKUSEN["matchResults"], "halftime") == (0, 2)


def test_result_found_by_type_id_when_name_is_unknown():
    results = [{"resultName": "???", "resultTypeID": 2, "pointsTeam1": 4, "pointsTeam2": 1}]
    assert parse.pick_result(results, "final") == (4, 1)


def test_missing_results_give_none_not_zero():
    assert parse.pick_result([], "final") == (None, None)
    assert parse.pick_result(None, "halftime") == (None, None)


def test_parse_match_flattens_all_fields():
    row = parse.parse_match(GLADBACH_LEVERKUSEN, "bl1", 2024)
    assert row["match_id"] == 72214 and row["matchday"] == 1
    assert (row["home_team_id"], row["away_team_id"]) == (87, 6)
    assert (row["home_goals_ft"], row["away_goals_ft"]) == (2, 3)
    assert (row["home_goals_ht"], row["away_goals_ht"]) == (0, 2)
    assert row["is_finished"] is True
    assert row["kickoff_utc"].isoformat() == "2024-08-23T18:30:00+00:00"
    assert row["venue_id"] == 32 and row["attendance"] is None


def test_missing_location_and_attendance_do_not_drop_the_match():
    row = parse.parse_match(HEIDENHEIM_LEIPZIG, "bl1", 2024)
    assert row is not None
    assert row["venue_id"] is None and row["attendance"] is None


def test_unfinished_match_keeps_null_scores():
    match = {**GLADBACH_LEVERKUSEN, "matchIsFinished": False, "matchResults": [], "goals": []}
    row = parse.parse_match(match, "bl1", 2024)
    assert row["is_finished"] is False and row["home_goals_ft"] is None and row["away_goals_ft"] is None


def test_kickoff_falls_back_to_berlin_time_when_utc_is_missing():
    match = {**GLADBACH_LEVERKUSEN, "matchDateTimeUTC": None}
    assert parse.to_utc(match).isoformat() == "2024-08-23T18:30:00+00:00"      # CEST = UTC+2


def test_parse_goals_flags_penalty_overtime_and_running_score():
    goals = parse.parse_goals(GLADBACH_LEVERKUSEN)
    assert len(goals) == 5
    last = goals[-1]
    assert (last["score_home_after"], last["score_away_after"]) == (2, 3)
    assert last["is_penalty"] and last["is_overtime"] and not last["is_own_goal"]


def test_goal_without_minute_is_kept_with_null_minute():
    goals = parse.parse_goals(HEIDENHEIM_LEIPZIG)
    assert goals[0]["minute"] is None and goals[0]["score_home_after"] == 0 == goals[0]["score_away_after"]


def test_clean_league_name_strips_season_suffix():
    assert parse.clean_league_name("1. Fußball-Bundesliga 2024/2025", "x") == "1. Fußball-Bundesliga"
    assert parse.clean_league_name(None, "fallback") == "fallback"


def test_to_int_handles_garbage():
    assert parse.to_int("7") == 7 and parse.to_int(None) is None and parse.to_int("abc") is None


def test_parse_official_table_row():
    rows = parse.parse_official_table([{"teamInfoId": 40, "points": 82, "matches": 34, "goals": 99,
                                        "opponentGoals": 32}], "bl1", 2024)
    assert rows == [{"league_shortcut": "bl1", "season_start_year": 2024, "team_id": 40, "official_points": 82,
                     "official_matches": 34, "official_goals": 99, "official_goals_against": 32}]


def test_dedupe_fixtures_keeps_latest_update():
    base = dict(league_shortcut="bl1", season_start_year=2024, home_team_id=1, away_team_id=2)
    df = pd.DataFrame([{**base, "match_id": 1, "last_update_utc": pd.Timestamp("2024-01-01", tz="UTC")},
                       {**base, "match_id": 2, "last_update_utc": pd.Timestamp("2024-02-01", tz="UTC")}])
    kept = parse.dedupe_fixtures(df)
    assert list(kept["match_id"]) == [2]
