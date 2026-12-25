"""Simulated probabilities of the title, the top 4 and relegation after every matchday."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px  # noqa: E402
import streamlit as st       # noqa: E402

from common import league_picker, query, require_data, season_label, seasons_for, show_chart, show_df, style_fig  # noqa: E402

st.set_page_config(page_title="Title Race", page_icon="🏆", layout="wide")
st.title("Title and Relegation Race")
require_data()

league = league_picker()
seasons = seasons_for(league, "sim_results")
if not seasons:
    st.warning("No simulations stored yet. Run `python -m src.model.simulate --league bl1 --season 2025`.")
    st.stop()
season = st.sidebar.selectbox("Season", seasons, format_func=season_label)
metric_label = st.sidebar.radio("Probability", ["Title", "Top 4", "Relegation (bottom 3)"])
metric = {"Title": "p_title", "Top 4": "p_top4", "Relegation (bottom 3)": "p_relegation"}[metric_label]

sims = query("""SELECT s.as_of_matchday AS matchday, t.team_name AS team, s.expected_points, s.p_title, s.p_top4,
                       s.p_relegation, s.n_sims
                FROM sim_results s JOIN dim_team t USING (team_id)
                WHERE s.league_shortcut = :l AND s.season_start_year = :s ORDER BY s.as_of_matchday""",
             {"l": league, "s": season})
last_md = int(sims["matchday"].max())
first_md = int(sims["matchday"].min())
md = st.sidebar.slider("Table as of matchday", first_md, last_md, last_md) if last_md > first_md else last_md
n_sims = int(sims["n_sims"].iloc[0])
st.caption(f"{n_sims:,} Monte Carlo simulations per matchday · Poisson goals from the Elo model · "
           "ratings frozen at the chosen matchday (no information from the future)")

now = sims[sims["matchday"] == md].sort_values(metric, ascending=False)
top_teams = list(sims[sims["matchday"] == last_md].sort_values(metric, ascending=False)["team"].head(6))
chosen = st.multiselect("Teams in the chart", sorted(sims["team"].unique()), default=top_teams)
if chosen:
    fig = px.line(sims[sims["team"].isin(chosen)], x="matchday", y=metric, color="team",
                  title=f"{metric_label} probability after each matchday", markers=True)
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    show_chart(style_fig(fig))

st.subheader(f"Probabilities after matchday {md}")
view = now[["team", "expected_points", "p_title", "p_top4", "p_relegation"]].copy()
for col in ("p_title", "p_top4", "p_relegation"):
    view[col] = (view[col].astype(float) * 100).round(1)
view.columns = ["team", "expected points", "title %", "top 4 %", "relegation %"]
show_df(view)
