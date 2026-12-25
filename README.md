# Bundesliga Match Intelligence

https://bundesliga-match-intelligence-project-mh5ntt2xgxctxtu34ecqtk.streamlit.app/

Elo ratings, season simulations and the truth about home advantage - built on the free
[OpenLigaDB](https://api.openligadb.de/) API (1. and 2. Bundesliga, seasons 2010/11 to 2025/26).

**What you get:** raw JSON layer → PostgreSQL star schema → official-table validation → 21 data-quality rules →
Elo model with a leakage-proof backtest → 10,000-run Monte Carlo season simulator → 18 SQL analysis tasks →
8-page Streamlit dashboard → 36 pytest tests. One command runs the whole pipeline.

---

## 1. Run it - step by step

You need: **Python 3.10+** (3.11 or newer recommended), **Docker Desktop** (or a local PostgreSQL 14+), an internet connection.

```bash
# 1. open a terminal in this folder, create a virtual environment
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell:  .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. configuration (the database URL lives in .env, never in Git)
cp .env.example .env                 # Windows:  copy .env.example .env

# 3. start PostgreSQL
docker compose up -d                 # no Docker? install PostgreSQL, create the user/db from docker-compose.yml, same URL

# 4. (checkpoint days 1-3) look at the real API objects once
python -m src.extract.explore        # prints one full match + resultName / resultTypeID of three matches

# 5. THE ONE COMMAND: download -> raw files -> clean -> load -> validate -> Elo -> simulations -> checks
python -m src.pipeline --mode full

# 6. the dashboard
streamlit run app/Home.py            # opens http://localhost:8501

# 7. tests
pytest -q
```

Step 5 downloads 32 match files and 32 official tables (64 calls, 1 second pause each, about 2 minutes) into `data/raw/`,
then builds everything. Later runs reuse the raw files and need no internet.

### Other commands
| Goal | Command |
|---|---|
| Refresh only new / changed data (cheap, for daily use) | `python -m src.pipeline --mode incremental` |
| Rebuild the database from the raw files, no API calls | `python -m src.pipeline --mode full --offline` |
| Download every raw file again | `python -m src.pipeline --mode full --refetch` |
| Drop all tables first (destructive) | add `--reset` |
| Plain Python runner instead of Prefect | add `--runner simple` |
| Include the running season (e.g. 2026/27) | `python -m src.pipeline --last-season 2026` |
| Run all 18 SQL tasks, results as CSV in `docs/query_results/` | `python -m src.run_queries` |
| EXPLAIN ANALYZE before/after proof (task 18) → `docs/explain_analyze_report.md` | `python -m src.perf_proof` |
| Report numbers from your database → `docs/report_generated.md` | `python -m src.report` |
| Simulate another season / matchday | `python -m src.model.simulate --league bl1 --season 2023` (add `--matchday 20` for one matchday) |
| Try everything offline with **synthetic** data | `python tools/make_demo_data.py` then `python -m src.pipeline --mode full --offline --raw-dir data/demo_raw --reset` |

The demo data are random numbers in the API format - only for checking your setup. Run the real pipeline (step 5) for the project.

### Troubleshooting
* *Cannot connect to the database* - `docker compose ps`; port 5432 busy? stop the other PostgreSQL or change the port in `docker-compose.yml` **and** `.env`.
* *Prefect problems on your machine* - use `--runner simple` (same steps, same 3 retries, no Prefect server).
* *API timeouts* - rerun the command; files already downloaded are skipped. Failed files are listed in `etl_run_log.error_message` and on the Data Health page.
* *Pipeline stopped with `ERROR rules failed: ...`* - that is the design (bad data must not reach the marts). Look at `SELECT * FROM dq_results ORDER BY check_id DESC LIMIT 25;`, find the failing rows with the rule's SQL in `src/quality/rules.py`, fix the cause, or - if it is a genuine data-entry error in OpenLigaDB - document it and change that rule's severity to `WARN`.
* *A parser surprise* - run `python -m src.extract.explore` and compare with `src/transform/parse.py` (`FINAL_NAME_HINTS`, `FINAL_TYPE_ID`).

---

## 2. After the first real run: what *you* still have to do

The code cannot know the real-world reasons behind anomalies - explaining them is part of the grade.

1. **Points exceptions (task 11).** Open the Streamlit page *Data Health → Points exceptions* (or `python -m src.report`).
   For every row research the cause (typical: points deductions, missing results, a match entered wrongly) and write it into
   `docs/documented_exceptions.csv` (`league_shortcut,season_start_year,team_id,explanation`). Re-run the pipeline; the rule
   `points_diff_zero_except_documented` then passes.
2. **Goal-row mismatch (task 12).** Read query `q12a`: the category table shows the main cause in your data
   (no goal rows at all / fewer rows than goals / extra 0:0 placeholder rows). Quote the percentage in the report.
3. **Incomplete seasons.** `season_completeness` (Data Health page) lists every league-season that is not 306 matches, all finished. Mention them.
4. **Report.** Fill `docs/REPORT_TEMPLATE.md` from `docs/report_generated.md`, the ER diagram, `docs/explain_analyze_report.md`,
   and screenshots of the *Data Health* page (`etl_run_log`, `dq_results`).

---

## 3. Project layout

```
docker-compose.yml  .env.example  requirements.txt  README.md
src/
  config.py db.py orchestration.py pipeline.py            # one-command run (Prefect, retries = 3)
  extract/openligadb.py  extract/explore.py               # API calls, raw layer, incremental refresh
  transform/parse.py     transform/validate.py            # flatten JSON, pandera checks
  load/upsert.py         load/loaders.py                  # INSERT ... ON CONFLICT, goals replaced as a set
  quality/rules.py                                        # 21 data-quality rules -> dq_results
  model/elo.py predict.py build.py simulate.py            # Elo, backtest, Monte Carlo
  sqlfile.py run_queries.py perf_proof.py report.py
sql/  01_schema.sql  02_indexes.sql  03_analysis_queries.sql (all 18 tasks)
app/  Home.py  common.py  pages/1..8_*.py                 # Streamlit, reads SQL only, @st.cache_data
tests/                                                    # 36 tests (parsers, Elo + leakage proof, simulation, SQL, extraction)
tools/make_demo_data.py                                   # synthetic data for offline checks
docs/  ER_diagram.md  data_dictionary.md  REPORT_TEMPLATE.md  documented_exceptions.csv
data/raw/                                                 # git-ignored raw JSON (the pipeline can rebuild the DB from it)
```

## 4. How it works

**Pipeline (`python -m src.pipeline`)** - `init schema → extract → transform → load → validate table → DQ core → update Elo →
simulate → refresh marts → DQ marts`. Every step writes to `etl_run_log` (start, end, status, rows, watermark, error). A failed
**ERROR** rule in *DQ core* raises `DataQualityError` and nothing downstream (Elo, simulations, marts) runs.

**Brief's 10 engineering rules**
1 raw layer: every API answer is saved to `data/raw/` first, the DB is rebuilt from those files · 2 idempotent upserts
(`ON CONFLICT`, tested by running twice) · 3 `--mode full|incremental` · 4 `etl_run_log` · 5 21 rules in `dq_results` ·
6 one command with Prefect retries = 3 (plain-Python fallback) · 7 36 pytest tests · 8 `.env` / `.env.example` / `.gitignore` ·
9 EXPLAIN ANALYZE proof via `src.perf_proof` · 10 Streamlit reads SQL only.

**Incremental mode** skips finished historical seasons; for open seasons it re-fetches only unfinished matchdays plus the last 3
finished ones when `getlastchangedate` says they changed. Goals of a match are deleted and re-inserted in one transaction.

**Elo model.** One rating pool for both leagues, everyone starts at 1500 (a team without history starts at the current average of its league).
Updates in kickoff order, `K x goal-difference multiplier` (1, 1.5, (11+gd)/8). The home bonus, K and a draw-width parameter are fitted on
**2010-2018 only** by grid search on the multi-class Brier score (first season = burn-in); 2019-2025 are never used for tuning.
Rating difference → win/draw/loss with an ordered logit. A Poisson goal model (fitted on the same training seasons) gives scorelines,
a second set of probabilities and the means for the simulation. Baseline = historical home/draw/away rates of the training seasons per league.
**No leakage:** ratings of a match are computed before that match and matches with the same kickoff are processed as one batch;
`tests/test_elo.py::test_no_leakage_*` changes the result of a match and all later matches and proves `rating_before` does not move.

**Simulation.** For a league, season and matchday: current table + Elo as of that matchday, Poisson goals for every remaining fixture,
10,000 simulated seasons drawn at once with numpy (`n_sims × fixtures` arrays, no Python loop), ranking by points, goal difference, goals scored.
`p_title`, `p_top4`, `p_relegation` (bottom 3) go to `sim_results`.

**Data-quality rules** (ERROR stops the marts): all 32 league-seasons present · season has 306 matches · complete season fully finished ·
every team 34 matches in a complete season · home ≠ away · no negative scores · kickoff inside the season window · goal → match exists ·
team plays once per matchday · finished match has a final score · halftime ≤ final · attendance plausible · goal rows = final goals ·
goal running score positive · points_diff = 0 except documented · official table has 18 teams · Elo two rows per match ·
Elo between 1000 and 2200 · p_title sums to 1 · p_top4 / p_relegation sums · probabilities sum to 1.

## 5. Honest limitations
* Static ratings inside a simulation, no injuries, transfers or summer reset; Elo ignores squad value.
* Draws are hard to predict - judge the model against the baseline (Model Report Card page), not against 100 %.
* OpenLigaDB is volunteer-run: attendance and venue are often NULL, goal lists can be incomplete or contain 0:0 placeholder rows,
  so attendance-based findings (queries Q3, Q9) need the caveats printed next to them.
* The simulator treats goals as independent Poisson variables and does not model tie-breaks beyond goal difference and goals scored.
