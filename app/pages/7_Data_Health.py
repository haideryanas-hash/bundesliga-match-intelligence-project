"""Pipeline run log, data-quality results, validation exceptions, season completeness."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st  # noqa: E402

from common import query, require_data, show_df  # noqa: E402

st.set_page_config(page_title="Data Health", page_icon="🩺", layout="wide")
st.title("Data Health")
require_data()

counts = query("""SELECT 'fact_match' AS table_name, COUNT(*) AS rows FROM fact_match
                  UNION ALL SELECT 'fact_goal', COUNT(*) FROM fact_goal
                  UNION ALL SELECT 'elo_rating', COUNT(*) FROM elo_rating
                  UNION ALL SELECT 'model_predictions', COUNT(*) FROM model_predictions
                  UNION ALL SELECT 'sim_results', COUNT(*) FROM sim_results
                  UNION ALL SELECT 'table_validation', COUNT(*) FROM table_validation""")
cols = st.columns(len(counts))
for col, row in zip(cols, counts.itertuples()):
    col.metric(row.table_name, f"{int(row.rows):,}")

tab1, tab2, tab3, tab4 = st.tabs(["Run log", "Data-quality rules", "Points exceptions", "Season completeness"])
with tab1:
    log = query("""SELECT run_id, pipeline_step, status, started_at, finished_at, rows_extracted, rows_loaded,
                          watermark, error_message FROM etl_run_log ORDER BY run_id DESC LIMIT 60""")
    show_df(log)
with tab2:
    dq = query("""SELECT d.rule_name, d.table_name, d.severity, d.passed, d.failed_rows, d.checked_at, d.run_id
                  FROM dq_results d
                  WHERE d.check_id IN (SELECT MAX(check_id) FROM dq_results GROUP BY rule_name)
                  ORDER BY d.passed, d.severity, d.rule_name""")
    if dq.empty:
        st.info("No data-quality results yet.")
    else:
        st.metric("Rules passing (latest run of each)", f"{int(dq['passed'].sum())} of {len(dq)}")
        show_df(dq)
        st.caption("ERROR rules stop the load of the mart tables; WARN rules are reported.")
with tab3:
    exc = query("""SELECT v.league_shortcut, v.season_start_year, t.team_name, v.official_points, v.computed_points,
                          v.points_diff, v.official_matches, v.computed_matches, v.diagnosis,
                          d.explanation
                   FROM table_validation v JOIN dim_team t USING (team_id)
                   LEFT JOIN documented_exception d USING (league_shortcut, season_start_year, team_id)
                   WHERE v.points_diff <> 0 OR v.diagnosis <> 'OK'
                   ORDER BY v.league_shortcut, v.season_start_year""")
    total = int(query("SELECT COUNT(*) AS n FROM table_validation")["n"].iloc[0])
    st.metric("Team-seasons validated against the official table", f"{total:,}", f"{len(exc)} exceptions", delta_color="off")
    show_df(exc)
with tab4:
    comp = query("""SELECT league_shortcut, season_start_year, n_matches, n_finished, n_teams, is_complete
                    FROM season_completeness ORDER BY league_shortcut, season_start_year""")
    show_df(comp)
    st.caption("A season is complete only with exactly 306 matches that are all finished. "
               "Incomplete seasons are listed here, never hidden.")
