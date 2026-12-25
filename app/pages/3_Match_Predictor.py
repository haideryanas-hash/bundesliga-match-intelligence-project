"""Win / draw / loss probabilities and scoreline heatmap for any two teams."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd          # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st       # noqa: E402

from common import PALETTE, query, require_data, show_chart, show_df, style_fig  # noqa: E402
from src.model.elo import outcome_probs                                         # noqa: E402
from src.model.predict import expected_goals, scoreline_matrix                  # noqa: E402

st.set_page_config(page_title="Match Predictor", page_icon="🎯", layout="wide")
st.title("Match Predictor")
require_data()

params = query("SELECT * FROM elo_params WHERE param_id = 1")
if params.empty:
    st.warning("No fitted model yet - run the pipeline first.")
    st.stop()
p = params.iloc[0]
latest = query("""
    SELECT DISTINCT ON (e.team_id) e.team_id, t.team_name, e.rating_after AS elo, m.league_shortcut, m.season_start_year
    FROM elo_rating e JOIN fact_match m USING (match_id) JOIN dim_team t ON t.team_id = e.team_id
    ORDER BY e.team_id, m.kickoff_utc DESC, m.match_id DESC""")
newest = latest["season_start_year"].max()
latest = latest[latest["season_start_year"] >= newest - 1].sort_values("team_name").reset_index(drop=True)

col_a, col_b = st.columns(2)
home = col_a.selectbox("Home team", latest["team_name"], index=0)
away = col_b.selectbox("Away team", latest["team_name"], index=min(1, len(latest) - 1))
if home == away:
    st.info("Pick two different teams.")
    st.stop()
r_home = float(latest.loc[latest["team_name"] == home, "elo"].iloc[0])
r_away = float(latest.loc[latest["team_name"] == away, "elo"].iloc[0])

ph, pdraw, pa = (float(x) for x in outcome_probs(r_home, r_away, float(p.home_bonus), float(p.draw_theta)))
st.caption(f"Elo before kickoff: {home} {r_home:.0f} · {away} {r_away:.0f} · home bonus {float(p.home_bonus):.0f} points "
           f"(fitted on seasons {int(p.train_first_season)}-{int(p.train_last_season)})")
c1, c2, c3 = st.columns(3)
c1.metric(f"{home} win", f"{ph:.1%}")
c2.metric("Draw", f"{pdraw:.1%}")
c3.metric(f"{away} win", f"{pa:.1%}")

goal_model = {k: float(p[k]) for k in ("goal_a_home", "goal_b_home", "goal_a_away", "goal_b_away")}
lam_h, lam_a = (float(x[0]) for x in expected_goals([r_home], [r_away], goal_model))
grid = scoreline_matrix(lam_h, lam_a, 6)
fig = px.imshow(grid * 100, x=[str(i) for i in range(7)], y=[str(i) for i in range(7)], text_auto=".1f",
                color_continuous_scale=[[0, "#fbfbf8"], [1, PALETTE["green"]]], aspect="equal",
                labels=dict(x=f"{away} goals", y=f"{home} goals", color="%"),
                title=f"Scoreline probabilities (%) - expected goals {lam_h:.2f} : {lam_a:.2f}")
show_chart(style_fig(fig, 520))

flat = [(i, j, grid[i, j]) for i in range(7) for j in range(7)]
top = sorted(flat, key=lambda x: -x[2])[:5]
st.subheader("Most likely scorelines")
show_df(pd.DataFrame({"scoreline": [f"{i}:{j}" for i, j, _ in top],
                                         "probability": [f"{v:.1%}" for _, _, v in top]}))
st.caption("Scorelines assume independent Poisson goals; win/draw/loss above comes from the Elo ordered-logit model.")
