"""League table as of any matchday of any season."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px  # noqa: E402
import streamlit as st       # noqa: E402

from common import (league_picker, query, require_data, season_label, seasons_for,  # noqa: E402
                    show_chart, show_df, style_fig)

st.set_page_config(page_title="Time Machine Table", page_icon="⏱", layout="wide")
st.title("Time Machine Table")
require_data()

league = league_picker()
seasons = seasons_for(league)
season = st.sidebar.selectbox("Season", seasons, format_func=season_label)
max_md = int(query("SELECT COALESCE(MAX(matchday), 1) AS m FROM fact_team_match "
                   "WHERE league_shortcut = :l AND season_start_year = :s",
                   {"l": league, "s": season})["m"].iloc[0])
matchday = st.sidebar.slider("As of matchday", 1, max_md, max_md)

table = query("""
    WITH t AS (
        SELECT team_id, COUNT(*) AS played,
               SUM(CASE WHEN result = 'W' THEN 1 ELSE 0 END) AS won,
               SUM(CASE WHEN result = 'D' THEN 1 ELSE 0 END) AS drawn,
               SUM(CASE WHEN result = 'L' THEN 1 ELSE 0 END) AS lost,
               SUM(goals_for) AS gf, SUM(goals_against) AS ga, SUM(points) AS points
        FROM fact_team_match
        WHERE league_shortcut = :l AND season_start_year = :s AND matchday <= :md
        GROUP BY team_id)
    SELECT ROW_NUMBER() OVER (ORDER BY points DESC, gf - ga DESC, gf DESC, team_name) AS pos,
           team_name AS team, played, won, drawn, lost, gf, ga, gf - ga AS gd, points
    FROM t JOIN dim_team USING (team_id) ORDER BY pos""", {"l": league, "s": season, "md": matchday})
st.subheader(f"{season_label(season)} · after matchday {matchday}")
show_df(table)

curve = query("""
    WITH per_md AS (
        SELECT team_id, matchday, SUM(points) AS pts FROM fact_team_match
        WHERE league_shortcut = :l AND season_start_year = :s AND matchday <= :md GROUP BY team_id, matchday)
    SELECT team_name AS team, matchday,
           SUM(pts) OVER (PARTITION BY team_id ORDER BY matchday) AS cumulative_points
    FROM per_md JOIN dim_team USING (team_id) ORDER BY matchday""", {"l": league, "s": season, "md": matchday})
default = list(table["team"].head(5))
chosen = st.multiselect("Teams in the points race chart", sorted(curve["team"].unique()), default=default)
if chosen:
    fig = px.line(curve[curve["team"].isin(chosen)], x="matchday", y="cumulative_points", color="team",
                  title="Points after each matchday")
    show_chart(style_fig(fig))
