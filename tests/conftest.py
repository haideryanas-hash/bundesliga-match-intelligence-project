"""Shared fixtures. Database tests use a throw-away schema and are skipped if PostgreSQL is not reachable."""
import uuid

import pytest
from sqlalchemy import create_engine, text

from src import config


@pytest.fixture
def pg_engine():
    """Engine whose search_path is a fresh schema holding the full project schema."""
    admin = create_engine(config.DATABASE_URL)
    try:
        with admin.connect():
            pass
    except Exception:                                    # noqa: BLE001
        pytest.skip("PostgreSQL is not reachable (start it with: docker compose up -d)")
    schema = "t_" + uuid.uuid4().hex[:8]
    with admin.begin() as conn:
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    engine = create_engine(config.DATABASE_URL, connect_args={"options": f"-csearch_path={schema}"})
    with engine.begin() as conn:
        conn.exec_driver_sql((config.SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))
        conn.exec_driver_sql("INSERT INTO dim_league VALUES ('bl1','Test League',1)")
        conn.exec_driver_sql("INSERT INTO dim_team (team_id, team_name) VALUES (1,'A'),(2,'B'),(3,'C')")
    yield engine
    engine.dispose()
    with admin.begin() as conn:
        conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
    admin.dispose()


def insert_match(conn, match_id, home, away, hg, ag, matchday=1, day=1, season=2024):
    conn.execute(text("""INSERT INTO fact_match (match_id, league_shortcut, season_start_year, matchday, kickoff_utc,
                         home_team_id, away_team_id, home_goals_ft, away_goals_ft, is_finished)
                         VALUES (:m,'bl1',:s,:md, make_timestamptz(:s, 9, :d, 15, 30, 0, 'UTC'), :h,:a,:hg,:ag, TRUE)"""),
                 {"m": match_id, "s": season, "md": matchday, "d": day, "h": home, "a": away, "hg": hg, "ag": ag})
