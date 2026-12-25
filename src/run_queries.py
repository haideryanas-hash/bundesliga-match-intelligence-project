"""Run every query of sql/03_analysis_queries.sql and save the results as CSV.

    python -m src.run_queries            -> docs/query_results/<id>.csv  + a console summary
"""
import pandas as pd
from sqlalchemy import text

from src import config
from src.db import get_engine
from src.sqlfile import load_queries


def main() -> None:
    engine = get_engine()
    out_dir = config.DOCS_DIR / "query_results"
    out_dir.mkdir(parents=True, exist_ok=True)
    for query in load_queries():
        try:
            frame = pd.read_sql(text(query["sql"]), engine)
            frame.to_csv(out_dir / f"{query['id']}.csv", index=False)
            print(f"OK    {query['id']:<28} {len(frame):>6} rows   {query['title'][:60]}")
        except Exception as error:  # noqa: BLE001
            print(f"ERROR {query['id']:<28} {str(error).splitlines()[0][:100]}")


if __name__ == "__main__":
    main()
