"""Home win rate per season, with the empty-stadium season 2020/21 highlighted."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.graph_objects as go  # noqa: E402
import streamlit as st             # noqa: E402

from common import LEAGUE_LABELS, PALETTE, query, require_data, season_label, show_chart, show_df, style_fig  # noqa: E402

st.set_page_config(page_title="Home Advantage Lab", page_icon="🏟", layout="wide")
st.title("Home Advantage Lab")
require_data()

rates = query("""
    SELECT league_shortcut, season_start_year, COUNT(*) AS matches,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0 END), 1) AS home_win_pct,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft = away_goals_ft THEN 1.0 ELSE 0 END), 1) AS draw_pct,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft < away_goals_ft THEN 1.0 ELSE 0 END), 1) AS away_win_pct,
           ROUND(AVG(home_goals_ft - away_goals_ft), 2) AS avg_goal_margin
    FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
    GROUP BY league_shortcut, season_start_year ORDER BY season_start_year""")

fig = go.Figure()
for league, color in (("bl1", PALETTE["green"]), ("bl2", PALETTE["amber"])):
    part = rates[rates["league_shortcut"] == league]
    fig.add_trace(go.Scatter(x=part["season_start_year"].map(season_label), y=part["home_win_pct"], mode="lines+markers",
                             name=LEAGUE_LABELS[league], line=dict(color=color)))
fig.add_vrect(x0="2019/20", x1="2021/22", fillcolor=PALETTE["red"], opacity=0.10, line_width=0)
covid = rates[rates["season_start_year"] == 2020]
if not covid.empty:
    fig.add_trace(go.Scatter(x=covid["season_start_year"].map(season_label), y=covid["home_win_pct"], mode="markers",
                             name="2020/21 (stadiums closed)", marker=dict(size=14, color=PALETTE["red"], symbol="diamond")))
fig.update_yaxes(title="home win %")
fig.update_layout(title="Home win rate per season")
show_chart(style_fig(fig))

st.subheader("Season 2020/21 against the seasons around it")
period = query("""
    WITH base AS (
        SELECT league_shortcut, attendance, home_goals_ft, away_goals_ft,
               CASE WHEN season_start_year < 2020 THEN '1 before (2010-2019)'
                    WHEN season_start_year = 2020 THEN '2 season 2020/21' ELSE '3 after (2021 onwards)' END AS period,
               CASE WHEN COALESCE(attendance, 0) = 0 THEN 'attendance 0 or NULL' ELSE 'attendance > 0' END AS fans
        FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL)
    SELECT league_shortcut AS league, period,
           CASE WHEN period = '2 season 2020/21' THEN fans ELSE 'all matches' END AS subgroup, COUNT(*) AS matches,
           ROUND(100.0 * AVG(CASE WHEN attendance IS NULL THEN 1.0 ELSE 0 END), 1) AS attendance_null_pct,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft > away_goals_ft THEN 1.0 ELSE 0 END), 1) AS home_win_pct,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft = away_goals_ft THEN 1.0 ELSE 0 END), 1) AS draw_pct,
           ROUND(100.0 * AVG(CASE WHEN home_goals_ft < away_goals_ft THEN 1.0 ELSE 0 END), 1) AS away_win_pct
    FROM base GROUP BY league_shortcut, period, CASE WHEN period = '2 season 2020/21' THEN fans ELSE 'all matches' END
    ORDER BY league_shortcut, period, subgroup""")
show_df(period)
st.caption("OpenLigaDB often has no attendance for ordinary matches either (see attendance_null_pct), "
           "so 'attendance 0 or NULL' is only a reliable empty-stadium signal inside 2020/21.")

fit = query("SELECT home_bonus FROM elo_params WHERE param_id = 1")
if not fit.empty:
    st.info(f"The Elo model, fitted on 2010-2018 only, values home advantage at {float(fit['home_bonus'].iloc[0]):.0f} rating points.")
with st.expander("Full table"):
    show_df(rates)
