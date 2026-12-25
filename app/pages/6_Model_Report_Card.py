"""Brier score and calibration of the Elo model on the test seasons (2019 onwards)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px        # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st             # noqa: E402

from common import LEAGUE_LABELS, PALETTE, query, require_data, season_label, show_chart, show_df, style_fig  # noqa: E402

st.set_page_config(page_title="Model Report Card", page_icon="📊", layout="wide")
st.title("Model Report Card")
require_data()

scores = query("SELECT * FROM model_scores")
if scores.empty:
    st.warning("No model scores yet - run the pipeline first.")
    st.stop()
params = query("SELECT * FROM elo_params WHERE param_id = 1").iloc[0]
st.caption(f"Parameters fitted on seasons {int(params.train_first_season)}-{int(params.train_last_season)} only: "
           f"K = {float(params.k_factor):.0f}, home bonus = {float(params.home_bonus):.0f}, "
           f"draw width = {float(params.draw_theta):.2f}. Test seasons were never used for tuning.")

NAMES = {"baseline": "Baseline (historical rates)", "elo": "Elo (ordered logit)", "elo_poisson": "Elo + Poisson goals"}
test = scores[scores["split"] == "test"].copy()
test["model"] = test["model_name"].map(NAMES)
base = test[test["model_name"] == "baseline"].set_index("league_shortcut")["brier"].astype(float)
test["improvement_vs_baseline_%"] = [round(100 * (base[l] - float(b)) / base[l], 2)
                                     for l, b in zip(test["league_shortcut"], test["brier"])]
st.subheader("Multi-class Brier score, test seasons (lower is better)")
view = test.pivot_table(index="model", columns="league_shortcut", values="brier").reset_index()
show_df(view)
show_df(test[["model", "league_shortcut", "n_matches", "brier", "log_loss", "improvement_vs_baseline_%"]]
        .sort_values(["league_shortcut", "brier"]))

elo_all = test[(test["model_name"] == "elo") & (test["league_shortcut"] == "ALL")].iloc[0]
if float(elo_all["improvement_vs_baseline_%"]) > 0:
    st.success(f"Elo beats the naive baseline by {float(elo_all['improvement_vs_baseline_%']):.1f}% on the Brier score.")
else:
    st.error("On these data the Elo model does NOT beat the naive baseline.")

per_season = query("""
    SELECT season_start_year, league_shortcut,
           AVG(POWER(p_home - CASE WHEN outcome = 'H' THEN 1 ELSE 0 END, 2) + POWER(p_draw - CASE WHEN outcome = 'D' THEN 1 ELSE 0 END, 2)
             + POWER(p_away - CASE WHEN outcome = 'A' THEN 1 ELSE 0 END, 2)) AS elo,
           AVG(POWER(b_home - CASE WHEN outcome = 'H' THEN 1 ELSE 0 END, 2) + POWER(b_draw - CASE WHEN outcome = 'D' THEN 1 ELSE 0 END, 2)
             + POWER(b_away - CASE WHEN outcome = 'A' THEN 1 ELSE 0 END, 2)) AS baseline
    FROM model_predictions WHERE is_test GROUP BY season_start_year, league_shortcut ORDER BY season_start_year""")
per_season["season"] = per_season["season_start_year"].map(season_label)
long = per_season.melt(id_vars=["season", "league_shortcut"], value_vars=["elo", "baseline"],
                       var_name="model", value_name="brier")
long["brier"] = long["brier"].astype(float)
fig = px.line(long, x="season", y="brier", color="model", facet_col="league_shortcut", markers=True,
              title="Brier score per test season",
              color_discrete_map={"elo": PALETTE["green"], "baseline": PALETTE["grey"]})
show_chart(style_fig(fig, 360))

st.subheader("Calibration: does '40%' happen 40% of the time?")
cal = query("SELECT * FROM model_calibration")
c1, c2 = st.columns(2)
model = c1.selectbox("Model", list(NAMES), format_func=NAMES.get, index=1)
klass = c2.selectbox("Outcome", ["ALL", "H", "D", "A"], format_func={"ALL": "All outcomes", "H": "Home win",
                                                                      "D": "Draw", "A": "Away win"}.get)
part = cal[(cal["model_name"] == model) & (cal["outcome_class"] == klass)].copy()
for col in ("mean_predicted", "actual_frequency"):
    part[col] = part[col].astype(float)
fig2 = go.Figure()
fig2.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="perfect calibration",
                          line=dict(color=PALETTE["grey"], dash="dash")))
fig2.add_trace(go.Scatter(x=part["mean_predicted"], y=part["actual_frequency"], mode="lines+markers",
                          name=NAMES[model], marker=dict(size=(part["n"].astype(float) ** 0.5).clip(6, 30)),
                          line=dict(color=PALETTE["green"]), text=part["n"].astype(str) + " predictions"))
fig2.update_xaxes(title="predicted probability (bucket mean)", range=[0, 1])
fig2.update_yaxes(title="actual frequency", range=[0, 1])
show_chart(style_fig(fig2, 460))
show_df(part[["bucket_low", "bucket_high", "n", "mean_predicted", "actual_frequency"]])

st.subheader("Where it works and where it does not")
fav = query("""SELECT league_shortcut,
                      ROUND(100.0 * AVG(CASE WHEN outcome = CASE WHEN p_home >= p_away THEN 'H' ELSE 'A' END THEN 1.0 ELSE 0 END), 1)
                          AS favourite_won_pct,
                      ROUND(100.0 * AVG(CASE WHEN outcome = 'D' THEN 1.0 ELSE 0 END), 1) AS draws_pct
               FROM model_predictions WHERE is_test GROUP BY league_shortcut""")
fav["league"] = fav["league_shortcut"].map(LEAGUE_LABELS)
show_df(fav[["league", "favourite_won_pct", "draws_pct"]])
st.markdown("""
* Football is a low-scoring sport: even the right favourite wins well under two thirds of decisive matches, so no
  rating model can be very sharp. Judge the model against the baseline, not against 100%.
* Draws are the hardest outcome: the draw probability barely moves with the rating gap.
* Ratings are static inside a season simulation and ignore injuries, transfers and the summer break.
""")
