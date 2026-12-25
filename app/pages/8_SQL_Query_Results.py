"""All 18 SQL analysis tasks: the SQL text and its live result."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st  # noqa: E402

from common import query, require_data, show_df  # noqa: E402
from src.sqlfile import load_queries              # noqa: E402

st.set_page_config(page_title="SQL Query Results", page_icon="🧮", layout="wide")
st.title("SQL Query Results")
st.caption("Source: sql/03_analysis_queries.sql - every analysis task of the brief with its result.")
require_data()

queries = load_queries()
choice = st.sidebar.selectbox("Query", queries, format_func=lambda q: q["title"])
st.subheader(choice["title"])
with st.expander("SQL", expanded=False):
    st.code(choice["sql"], language="sql")
try:
    frame = query(choice["sql"])
except Exception as error:  # noqa: BLE001
    st.error(str(error).splitlines()[0])
    st.stop()
st.caption(f"{len(frame):,} rows" + (" (first 1,000 shown)" if len(frame) > 1000 else ""))
show_df(frame.head(1000))
st.download_button("Download CSV", frame.to_csv(index=False).encode("utf-8"), f"{choice['id']}.csv", "text/csv")
