"""Shared helpers for the Streamlit app. The app reads SQL only - it never calls the API."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd            # noqa: E402
import streamlit as st         # noqa: E402
from sqlalchemy import text    # noqa: E402

from src.db import get_engine  # noqa: E402

LEAGUE_LABELS = {"bl1": "1. Bundesliga", "bl2": "2. Bundesliga"}
PALETTE = {"green": "#0b6e4f", "red": "#b23a48", "amber": "#d9a441", "ink": "#1d2421", "grey": "#9aa5a0"}


@st.cache_resource
def engine():
    """One SQLAlchemy engine for the whole app."""
    return get_engine()


@st.cache_data(ttl=600, show_spinner=False)
def query(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run a read-only SQL query; results are cached for 10 minutes."""
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def season_label(year: int) -> str:
    return f"{int(year)}/{str(int(year) + 1)[-2:]}"


def require_data() -> None:
    """Stop the page with a helpful message when the database is empty or unreachable."""
    try:
        n = int(query("SELECT COUNT(*) AS n FROM fact_match")["n"].iloc[0])
    except Exception as error:  # noqa: BLE001
        st.error("Cannot read the database. Is PostgreSQL running and DATABASE_URL set in .env?")
        st.code(str(error).splitlines()[0])
        st.stop()
    if n == 0:
        st.warning("The database is empty. Run `python -m src.pipeline --mode full` first.")
        st.stop()


def seasons_for(league: str, table: str = "fact_match") -> list[int]:
    df = query(f"SELECT DISTINCT season_start_year FROM {table} WHERE league_shortcut = :l "
               "ORDER BY season_start_year DESC", {"l": league})
    return [int(x) for x in df["season_start_year"]]


def league_picker(key: str = "league", sidebar: bool = True) -> str:
    box = st.sidebar if sidebar else st
    return box.selectbox("League", list(LEAGUE_LABELS), format_func=LEAGUE_LABELS.get, key=key)


# Streamlit renamed use_container_width -> width="stretch"; support both.
def show_chart(fig) -> None:
    try:
        st.plotly_chart(fig, width="stretch")
    except TypeError:
        st.plotly_chart(fig, use_container_width=True)


def show_df(df: pd.DataFrame, **kwargs) -> None:
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kwargs)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kwargs)


def style_fig(fig, height: int = 420):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="#fbfbf8",
                      paper_bgcolor="#fbfbf8", font=dict(color=PALETTE["ink"]), legend_title_text="")
    fig.update_xaxes(gridcolor="#e5e8e2")
    fig.update_yaxes(gridcolor="#e5e8e2")
    return fig
