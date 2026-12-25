# Report template - Bundesliga Match Intelligence

Fill each section with your own words. Take every number from `docs/report_generated.md` (run `python -m src.report`).

1. **Workflow** - extract (raw layer, 64 calls, 1 s pause) → transform → load (upserts) → validate → Elo → simulate → checks. Include the pipeline diagram and a screenshot of `etl_run_log`.
2. **Schema design** - ER diagram (`docs/ER_diagram.md`), why dimensions + two facts, constraints (CHECK, UNIQUE, FK), indexes, views.
3. **Data dictionary** - link `docs/data_dictionary.md`.
4. **Challenges** - volunteer data (NULL attendance / venue, 0:0 placeholder goal rows, missing results), result types in `matchResults`, stoppage-time minutes, incomplete seasons. Describe how each was handled.
5. **Validation against the official table** - table of every `points_diff <> 0` with the documented reason (from `documented_exceptions.csv`); goal-row mismatch % and main cause.
6. **Key insights** - champions, home advantage per season and 2020/21 (with the attendance-NULL caveat), halftime leader win probability, late drama, penalties share, best/worst Elo clubs, promoted teams vs Elo.
7. **Model verdict** - Brier of Elo vs baseline on 2019-2025, calibration chart, favourite win rate. **State where the model works and where it does not.**
8. **Simulation** - example title race chart, how to read `p_title`, limitations.
9. **Performance** - paste both EXPLAIN ANALYZE timings (`docs/explain_analyze_report.md`).
10. **Data quality & tests** - screenshot of `dq_results`, pytest output, what a failed ERROR rule does.
11. **What a decision-maker could do with this** - three concrete findings and actions.
