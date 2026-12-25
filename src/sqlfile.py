"""Read the named queries of sql/03_analysis_queries.sql ('-- @query id | title' blocks)."""
from __future__ import annotations

from pathlib import Path

from src import config

MARKER = "-- @query"


def load_queries(path: Path | None = None) -> list[dict]:
    """Return [{'id', 'title', 'sql'}] in file order."""
    path = path or (config.SQL_DIR / "03_analysis_queries.sql")
    queries, current = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(MARKER):
            if current:
                queries.append(current)
            head = line[len(MARKER):].strip()
            qid, _, title = head.partition("|")
            current = {"id": qid.strip(), "title": title.strip(), "lines": []}
        elif current is not None:
            current["lines"].append(line)
    if current:
        queries.append(current)
    for q in queries:
        body = "\n".join(q.pop("lines")).strip()
        q["sql"] = body.rstrip(";").strip()
    return queries
