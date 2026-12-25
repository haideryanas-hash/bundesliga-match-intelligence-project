"""Idempotent loads: INSERT ... ON CONFLICT through a staging table (shared helper from the brief).

`target` may be an Engine (own transaction) or an open Connection (so several loads can share
one transaction, e.g. delete + insert of the goals of a match).
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine


def _target_types(conn: Connection, table: str) -> dict[str, str]:
    """Column name -> PostgreSQL type of the target table (used to cast the staging columns)."""
    rows = conn.execute(text("""SELECT a.attname, format_type(a.atttypid, a.atttypmod)
                                FROM pg_attribute a
                                WHERE a.attrelid = CAST(:t AS regclass) AND a.attnum > 0 AND NOT a.attisdropped"""),
                        {"t": table}).all()
    return {name: pg_type for name, pg_type in rows}


def _upsert_on_connection(conn: Connection, df: pd.DataFrame, table: str, key_cols: list[str]) -> int:
    stage = f"stg_{table}"
    df.to_sql(stage, conn, if_exists="replace", index=False, method="multi", chunksize=2000)
    cols = list(df.columns)
    types = _target_types(conn, table)
    # An all-NULL column is created as TEXT in the staging table - cast everything to the target type
    select_list = ", ".join(f"CAST({c} AS {types[c]})" if c in types else c for c in cols)
    update_cols = [c for c in cols if c not in key_cols]
    if update_cols:
        action = "DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in update_cols)
    else:
        action = "DO NOTHING"
    sql = f"""
        INSERT INTO {table} ({", ".join(cols)})
        SELECT {select_list} FROM {stage}
        ON CONFLICT ({", ".join(key_cols)}) {action};
    """
    conn.execute(text(sql))
    conn.execute(text(f"DROP TABLE {stage}"))
    return len(df)


def upsert(target: Engine | Connection, df: pd.DataFrame, table: str, key_cols: list[str]) -> int:
    """Load a DataFrame into `table` without creating duplicates. Returns rows sent."""
    if df is None or df.empty:
        return 0
    if isinstance(target, Engine):
        with target.begin() as conn:
            return _upsert_on_connection(conn, df, table, key_cols)
    return _upsert_on_connection(target, df, table, key_cols)
