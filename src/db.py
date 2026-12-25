"""Database helpers: engine, schema creation, run log context manager."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src import config

log = logging.getLogger(__name__)

# Drop order matters (views / children first). Used by --reset only.
_ALL_OBJECTS = [
    ("MATERIALIZED VIEW", "mv_team_match"), ("VIEW", "season_completeness"),
    ("VIEW", "fact_team_match"), ("TABLE", "sim_results"), ("TABLE", "model_calibration"),
    ("TABLE", "model_scores"), ("TABLE", "model_predictions"), ("TABLE", "elo_params"),
    ("TABLE", "elo_rating"), ("TABLE", "documented_exception"), ("TABLE", "table_validation"),
    ("TABLE", "official_table"), ("TABLE", "fact_goal"), ("TABLE", "fact_match"),
    ("TABLE", "dim_venue"), ("TABLE", "dim_team"), ("TABLE", "dim_league"),
    ("TABLE", "dq_results"), ("TABLE", "etl_run_log"),
]


def get_engine(url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine from DATABASE_URL (or the given URL)."""
    return create_engine(url or config.DATABASE_URL, pool_pre_ping=True)


def run_sql_file(engine: Engine, path: Path) -> None:
    """Execute a whole .sql file (several statements) in one transaction."""
    sql = Path(path).read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)


def init_schema(engine: Engine) -> None:
    """Create tables, views and indexes if they do not exist yet (idempotent)."""
    run_sql_file(engine, config.SQL_DIR / "01_schema.sql")
    run_sql_file(engine, config.SQL_DIR / "02_indexes.sql")


def reset_db(engine: Engine) -> None:
    """Drop every object this project owns. Destructive - only used with --reset."""
    with engine.begin() as conn:
        for kind, name in _ALL_OBJECTS:
            conn.exec_driver_sql(f"DROP {kind} IF EXISTS {name} CASCADE")
    log.warning("All project tables were dropped")


@dataclass
class StepInfo:
    """Mutable record a pipeline step fills in; written to etl_run_log when the step ends."""
    run_id: int
    rows_extracted: int | None = None
    rows_loaded: int | None = None
    watermark: str | None = None
    note: str | None = None


@contextmanager
def logged_step(engine: Engine, step_name: str):
    """Write RUNNING to etl_run_log, then SUCCESS or FAILED (with the error text)."""
    with engine.begin() as conn:
        run_id = conn.execute(
            text("INSERT INTO etl_run_log (pipeline_step, status) VALUES (:s, 'RUNNING') RETURNING run_id"),
            {"s": step_name},
        ).scalar_one()
    info = StepInfo(run_id=run_id)
    try:
        yield info
    except Exception as exc:  # noqa: BLE001 - we re-raise after logging
        _finish(engine, info, "FAILED", f"{type(exc).__name__}: {exc}"[:2000])
        raise
    else:
        _finish(engine, info, "SUCCESS", info.note)


def _finish(engine: Engine, info: StepInfo, status: str, message: str | None) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE etl_run_log
                       SET finished_at = now(), status = :status, rows_extracted = :re,
                           rows_loaded = :rl, watermark = :wm, error_message = :msg
                     WHERE run_id = :rid"""),
            {"status": status, "re": info.rows_extracted, "rl": info.rows_loaded,
             "wm": info.watermark, "msg": message, "rid": info.run_id},
        )
