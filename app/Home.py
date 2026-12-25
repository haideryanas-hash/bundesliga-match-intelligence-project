"""Bundesliga Match Intelligence - start page.  Run:  streamlit run app/Home.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import streamlit as st  # noqa: E402

from common import LEAGUE_LABELS, query, require_data, season_label, show_df  # noqa: E402

st.set_page_config(page_title="Bundesliga Match Intelligence", page_icon="⚽", layout="wide")
st.title("Bundesliga Match Intelligence")
st.caption("16 seasons of 1. and 2. Bundesliga from OpenLigaDB · Elo ratings · season simulations · "
           "everything on this site is read from PostgreSQL")
require_data()

stats = query("""
    SELECT (SELECT COUNT(*) FROM fact_match) AS matches,
           (SELECT COUNT(*) FROM fact_goal) AS goals,
           (SELECT COUNT(*) FROM dim_team) AS teams,
           (SELECT MIN(season_start_year) FROM fact_match) AS first_season,
           (SELECT MAX(season_start_year) FROM fact_match) AS last_season,
           (SELECT COUNT(*) FROM season_completeness WHERE is_complete) AS complete_seasons,
           (SELECT COUNT(*) FROM season_completeness) AS all_seasons""").iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Matches", f"{int(stats.matches):,}")
c2.metric("Goals", f"{int(stats.goals):,}")
c3.metric("Clubs", int(stats.teams))
c4.metric("Complete league-seasons", f"{int(stats.complete_seasons)} of {int(stats.all_seasons)}")

st.subheader("Champions")
champs = query("""
    WITH tm AS (SELECT league_shortcut, season_start_year, team_id, SUM(points) AS pts,
                       SUM(goals_for - goals_against) AS gd, SUM(goals_for) AS gf
                FROM fact_team_match GROUP BY league_shortcut, season_start_year, team_id),
         r AS (SELECT tm.*, ROW_NUMBER() OVER (PARTITION BY league_shortcut, season_start_year
                                               ORDER BY pts DESC, gd DESC, gf DESC) AS pos FROM tm)
    SELECT r.league_shortcut, r.season_start_year, t.team_name, r.pts
    FROM r JOIN dim_team t USING (team_id) WHERE pos = 1 ORDER BY r.season_start_year DESC""")
champs["season"] = champs["season_start_year"].map(season_label)
champs["league"] = champs["league_shortcut"].map(LEAGUE_LABELS)
wide = champs.pivot(index="season", columns="league", values="team_name").sort_index(ascending=False)
show_df(wide.reset_index())

st.markdown("""
**Pages**  
Time Machine Table · Team Profile · Match Predictor · Title Race · Home Advantage Lab ·
Model Report Card · Data Health · SQL Query Results (all 18 analysis tasks)
""")
