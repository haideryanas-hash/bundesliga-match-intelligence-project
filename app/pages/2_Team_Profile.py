"""Elo curve over 16 years, home vs away points, last 10 results."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px  # noqa: E402
import streamlit as st       # noqa: E402

from common import PALETTE, query, require_data, season_label, show_chart, show_df, style_fig  # noqa: E402

st.set_page_config(page_title="Team Profile", page_icon="🛡", layout="wide")
st.title("Team Profile")
require_data()

teams = query("""SELECT DISTINCT t.team_id, t.team_name FROM dim_team t
                 JOIN elo_rating e USING (team_id) ORDER BY t.team_name""")
if teams.empty:
    st.warning("No Elo ratings yet - run the pipeline first.")
    st.stop()
name = st.sidebar.selectbox("Team", teams["team_name"],
                            index=int(teams["team_name"].str.contains("Bayern").idxmax())
                            if teams["team_name"].str.contains("Bayern").any() else 0)
team_id = int(teams.loc[teams["team_name"] == name, "team_id"].iloc[0])

elo = query("""SELECT m.kickoff_utc, e.rating_after AS elo, m.league_shortcut, m.season_start_year
               FROM elo_rating e JOIN fact_match m USING (match_id)
               WHERE e.team_id = :t ORDER BY m.kickoff_utc""", {"t": team_id})
c1, c2, c3 = st.columns(3)
c1.metric("Current Elo", f"{elo['elo'].iloc[-1]:.0f}")
peak = elo.loc[elo["elo"].idxmax()]
c2.metric("Peak Elo", f"{peak['elo']:.0f}", f"{peak['kickoff_utc']:%b %Y}", delta_color="off")
c3.metric("Seasons in data", elo["season_start_year"].nunique())

fig = px.line(elo, x="kickoff_utc", y="elo", color="league_shortcut", title=f"{name}: Elo rating over time",
              color_discrete_map={"bl1": PALETTE["green"], "bl2": PALETTE["amber"]})
show_chart(style_fig(fig))

split = query("""SELECT season_start_year, CASE WHEN is_home THEN 'Home' ELSE 'Away' END AS venue,
                        SUM(points) AS points
                 FROM fact_team_match WHERE team_id = :t GROUP BY season_start_year, is_home
                 ORDER BY season_start_year""", {"t": team_id})
split["season"] = split["season_start_year"].map(season_label)
fig2 = px.bar(split, x="season", y="points", color="venue", barmode="group", title="Points at home vs away",
              color_discrete_map={"Home": PALETTE["green"], "Away": PALETTE["grey"]})
show_chart(style_fig(fig2, 360))

st.subheader("Last 10 results")
last = query("""SELECT CAST(f.kickoff_utc AS date) AS date, f.league_shortcut AS league,
                       CASE WHEN f.is_home THEN 'H' ELSE 'A' END AS venue, o.team_name AS opponent,
                       f.goals_for || ':' || f.goals_against AS score, f.result
                FROM fact_team_match f JOIN dim_team o ON o.team_id = f.opponent_id
                WHERE f.team_id = :t ORDER BY f.kickoff_utc DESC LIMIT 10""", {"t": team_id})
show_df(last)
