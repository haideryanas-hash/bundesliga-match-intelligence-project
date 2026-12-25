"""SQL tests against a throw-away schema: hand-calculated results, idempotent upserts, DQ rules."""
import pandas as pd
from sqlalchemy import text

from src.load.upsert import upsert
from src.quality.rules import RULES
from src.sqlfile import load_queries
from tests.conftest import insert_match


def test_final_table_query_matches_hand_calculation(pg_engine):
    """A-B 2:0, B-C 1:1, C-A 0:3  ->  A: 6 pts (+5), B: 1 pt (-2), C: 1 pt (-3)."""
    with pg_engine.begin() as conn:
        insert_match(conn, 1, 1, 2, 2, 0, matchday=1, day=1)
        insert_match(conn, 2, 2, 3, 1, 1, matchday=2, day=8)
        insert_match(conn, 3, 3, 1, 0, 3, matchday=3, day=15)
    sql = next(q["sql"] for q in load_queries() if q["id"] == "q01a_final_tables")
    table = pd.read_sql(text(sql), pg_engine).set_index("team_name")
    assert table.loc["A", ["position", "points", "goal_diff", "won"]].tolist() == [1, 6, 5, 2]
    assert table.loc["B", ["position", "points", "goal_diff"]].tolist() == [2, 1, -2]   # B beats C on goal difference
    assert table.loc["C", ["position", "points", "goal_diff"]].tolist() == [3, 1, -3]


def test_unbeaten_streak_query_hand_calculated(pg_engine):
    """A: W, D, L, W  -> longest unbeaten streak = 2."""
    with pg_engine.begin() as conn:
        insert_match(conn, 1, 1, 2, 1, 0, matchday=1, day=1)
        insert_match(conn, 2, 1, 3, 2, 2, matchday=2, day=8)
        insert_match(conn, 3, 2, 1, 1, 0, matchday=3, day=15)
        insert_match(conn, 4, 3, 1, 1, 4, matchday=4, day=22)
    sql = next(q["sql"] for q in load_queries() if q["id"] == "q13_unbeaten_streaks")
    streaks = pd.read_sql(text(sql), pg_engine).set_index("team_name")["streak_matches"]
    assert streaks["A"] == 2


def test_upsert_twice_creates_no_duplicates_and_updates_values(pg_engine):
    df = pd.DataFrame({"team_id": [10, 11], "team_name": ["X", "Y"], "short_name": [None, "y"], "icon_url": [None, None]})
    upsert(pg_engine, df, "dim_team", ["team_id"])
    upsert(pg_engine, df, "dim_team", ["team_id"])
    df.loc[0, "team_name"] = "X renamed"
    upsert(pg_engine, df, "dim_team", ["team_id"])
    rows = pd.read_sql(text("SELECT team_id, team_name FROM dim_team WHERE team_id >= 10 ORDER BY 1"), pg_engine)
    assert rows["team_name"].tolist() == ["X renamed", "Y"]


def test_goal_replacement_is_a_set_in_one_transaction(pg_engine):
    from src.load.loaders import load_matches_and_goals
    from src.transform import parse
    match = {"matchID": 5, "matchDateTimeUTC": "2024-09-01T13:30:00Z", "group": {"groupOrderID": 1},
             "team1": {"teamId": 1, "teamName": "A"}, "team2": {"teamId": 2, "teamName": "B"}, "matchIsFinished": True,
             "matchResults": [{"resultName": "Endergebnis", "resultTypeID": 2, "pointsTeam1": 1, "pointsTeam2": 0}],
             "goals": [{"goalID": 50, "scoreTeam1": 1, "scoreTeam2": 0, "matchMinute": 10}]}
    def load(goals):
        parsed = parse.parse_season([{**match, "goals": goals}], "bl1", 2024)
        goal_df = pd.DataFrame(parsed["goal"], columns=parse.GOAL_COLUMNS)
        load_matches_and_goals(pg_engine, pd.DataFrame(parsed["match"], columns=parse.MATCH_COLUMNS), goal_df)
    load(match["goals"])
    load([{"goalID": 51, "scoreTeam1": 1, "scoreTeam2": 0, "matchMinute": 11}])     # volunteer corrected the goal
    ids = pd.read_sql(text("SELECT goal_id FROM fact_goal WHERE match_id = 5"), pg_engine)["goal_id"].tolist()
    assert ids == [51]


def test_data_quality_rules_pass_on_clean_data_and_catch_a_double_booked_team(pg_engine):
    rules = {r.name: r for r in RULES}
    with pg_engine.begin() as conn:
        insert_match(conn, 1, 1, 2, 1, 0, matchday=1, day=1)
    def check(name):
        with pg_engine.connect() as conn:
            return conn.execute(text(rules[name].sql), {"first": 2024, "last": 2024}).scalar()
    assert check("team_plays_once_per_matchday") == 0
    with pg_engine.begin() as conn:
        insert_match(conn, 2, 1, 3, 0, 0, matchday=1, day=2)           # team 1 twice on matchday 1
    assert check("team_plays_once_per_matchday") == 1


def test_all_18_analysis_queries_are_defined():
    ids = [q["id"] for q in load_queries()]
    for n in range(1, 19):
        assert any(i.startswith(f"q{n:02d}") for i in ids), f"query {n} missing"
