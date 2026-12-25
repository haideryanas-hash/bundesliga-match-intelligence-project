"""One-command pipeline:  python -m src.pipeline --mode full   (or --mode incremental)

Order: init schema -> extract -> transform -> load -> validate table -> DQ (core) -> update Elo
       -> simulations -> refresh marts -> DQ (marts).
A failed ERROR rule in the core DQ stage stops the load of every mart table.
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src import config
from src.db import get_engine, init_schema, logged_step, reset_db
from src.extract import openligadb as api
from src.load import loaders
from src.model import build, simulate
from src.orchestration import make_runner
from src.quality.rules import run_checks
from src.transform import parse, validate

log = logging.getLogger("pipeline")


@dataclass
class Context:
    engine: Engine
    mode: str = "full"
    raw_dir: Path = config.RAW_DIR
    first: int = config.FIRST_SEASON
    last: int = config.LAST_SEASON
    refetch: bool = False
    offline: bool = False
    n_sims: int = config.N_SIMS
    sim_all_matchdays: bool = True
    state: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- steps
def step_extract(ctx: Context) -> dict:
    with logged_step(ctx.engine, "extract") as info:
        result = api.extract_all(ctx.raw_dir, ctx.mode, ctx.first, ctx.last, ctx.refetch, ctx.offline)
        count, newest = 0, None
        for league, season in result["changed"]:
            matches = api.read_json(api.match_file(ctx.raw_dir, league, season))
            count += len(matches)
            stamps = [m.get("lastUpdateDateTime") for m in matches if m.get("lastUpdateDateTime")]
            if stamps:
                newest = max(stamps + ([newest] if newest else []))
        info.rows_extracted, info.watermark = count, newest
        if result["failed"]:
            info.note = "Missing: " + "; ".join(result["failed"])
            log.warning(info.note)
        if not result["changed"] and not any(ctx.raw_dir.glob("bl*_*.json")):
            raise RuntimeError("No raw data available. " + (info.note or ""))
        ctx.state["changed"] = result["changed"]
    return result


def step_transform(ctx: Context) -> None:
    with logged_step(ctx.engine, "transform") as info:
        wanted = set(ctx.state["changed"])
        if ctx.mode == "incremental":        # also load raw files the database has never seen
            loaded = set(map(tuple, pd.read_sql(text(
                "SELECT DISTINCT league_shortcut, season_start_year FROM fact_match"), ctx.engine).to_numpy()))
            for league in config.LEAGUES:
                for season in range(ctx.first, ctx.last + 1):
                    if api.match_file(ctx.raw_dir, league, season).exists() and (league, season) not in loaded:
                        wanted.add((league, season))
        ctx.state["dims"] = parse.build_dimensions(ctx.raw_dir, ctx.first, ctx.last)
        data = parse.transform_seasons(ctx.raw_dir, sorted(wanted))
        data["match"] = validate.validate_matches(data["match"])
        ctx.state["data"] = data
        info.rows_extracted = len(data["match"])
        info.rows_loaded = len(data["goal"])
        if data["skipped"]:
            info.note = f"{data['skipped']} matches skipped (unusable kickoff/teams/matchday)"


def step_load(ctx: Context) -> None:
    with logged_step(ctx.engine, "load_core") as info:
        data = ctx.state["data"]
        rows = loaders.load_dimensions(ctx.engine, ctx.state["dims"])
        rows += loaders.load_matches_and_goals(ctx.engine, data["match"], data["goal"])
        rows += loaders.load_documented_exceptions(ctx.engine)
        info.rows_loaded = rows


def step_validate_table(ctx: Context) -> None:
    with logged_step(ctx.engine, "validate_table") as info:
        info.rows_loaded = loaders.load_official_and_validate(ctx.engine, ctx.state["data"]["official"])


def step_dq_core(ctx: Context) -> None:
    with logged_step(ctx.engine, "dq_core") as info:
        results = run_checks(ctx.engine, "core", info.run_id, ctx.first, ctx.last)
        info.rows_loaded = len(results)
        failed_warn = [r["rule"] for r in results if not r["passed"]]
        if failed_warn:
            info.note = "WARN rules failing: " + ", ".join(failed_warn)


def _table_empty(engine: Engine, table: str) -> bool:
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT NOT EXISTS (SELECT 1 FROM {table})")).scalar_one()


def step_update_elo(ctx: Context) -> None:
    with logged_step(ctx.engine, "update_elo") as info:
        nothing_changed = ctx.mode == "incremental" and not ctx.state["data"]["match"].shape[0]
        if nothing_changed and not _table_empty(ctx.engine, "elo_rating"):
            info.note = "no changed matches - Elo left as is"
            return
        refit = ctx.mode == "full" or build.load_params(ctx.engine) is None
        summary = build.rebuild_models(ctx.engine, refit=refit)
        info.rows_loaded = summary.get("elo_rows", 0)
        if "params" in summary:
            p = summary["params"]
            info.note = f"K={p.k}, home_bonus={p.home_bonus}, theta={p.theta}, refit={refit}"


def step_simulate(ctx: Context) -> None:
    with logged_step(ctx.engine, "simulate") as info:
        changed = ctx.mode == "full" or bool(ctx.state["data"]["match"].shape[0])
        if not changed and not _table_empty(ctx.engine, "sim_results"):
            info.note = "no changed matches - simulations left as is"
            return
        rows = 0
        for league in config.LEAGUES:
            with ctx.engine.connect() as conn:
                season = conn.execute(
                    text("SELECT MAX(season_start_year) FROM fact_match WHERE league_shortcut = :l"),
                    {"l": league}).scalar()
            if season is None:
                continue
            if ctx.sim_all_matchdays:
                rows += simulate.simulate_all_matchdays(ctx.engine, league, season, ctx.n_sims)
            else:
                md = simulate.latest_matchday(ctx.engine, league, season)
                if md:
                    rows += len(simulate.simulate_season(ctx.engine, league, season, md, ctx.n_sims))
        info.rows_loaded = rows


def step_refresh_marts(ctx: Context) -> None:
    with logged_step(ctx.engine, "refresh_marts") as info:
        with ctx.engine.begin() as conn:
            conn.exec_driver_sql("REFRESH MATERIALIZED VIEW mv_team_match")
            info.rows_loaded = conn.execute(text("SELECT COUNT(*) FROM mv_team_match")).scalar_one()


def step_dq_marts(ctx: Context) -> None:
    with logged_step(ctx.engine, "dq_marts") as info:
        info.rows_loaded = len(run_checks(ctx.engine, "mart", info.run_id, ctx.first, ctx.last))


# --------------------------------------------------------------------------- flow
def run_pipeline(ctx: Context, runner: str = "prefect") -> str:
    """Run all steps in order. Returns the runner that was used."""
    task, flow, runner_name = make_runner(runner)
    t_extract = task(retries=3, name="extract")(step_extract)
    t_transform = task(retries=3, name="transform")(step_transform)
    t_load = task(retries=3, name="load")(step_load)
    t_validate = task(retries=3, name="validate_table")(step_validate_table)
    t_dq_core = task(retries=0, name="dq_core")(step_dq_core)          # DQ failures are not transient
    t_elo = task(retries=3, name="update_elo")(step_update_elo)
    t_sim = task(retries=3, name="simulate")(step_simulate)
    t_refresh = task(retries=3, name="refresh_marts")(step_refresh_marts)
    t_dq_marts = task(retries=0, name="dq_marts")(step_dq_marts)

    @flow(name="bundesliga-match-intelligence")
    def bundesliga_flow(context: Context):
        t_extract(context)
        t_transform(context)
        t_load(context)
        t_validate(context)
        t_dq_core(context)        # raises on a failed ERROR rule -> nothing below runs
        t_elo(context)
        t_sim(context)
        t_refresh(context)
        t_dq_marts(context)

    bundesliga_flow(ctx)
    return runner_name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bundesliga Match Intelligence pipeline")
    parser.add_argument("--mode", choices=["full", "incremental"], default="full",
                        help="full = rebuild everything; incremental = only new/changed data")
    parser.add_argument("--runner", choices=["prefect", "simple"], default="prefect")
    parser.add_argument("--offline", action="store_true", help="never call the API (use data/raw only)")
    parser.add_argument("--refetch", action="store_true", help="full mode: download all raw files again")
    parser.add_argument("--raw-dir", type=Path, default=config.RAW_DIR)
    parser.add_argument("--first-season", type=int, default=config.FIRST_SEASON)
    parser.add_argument("--last-season", type=int, default=config.LAST_SEASON)
    parser.add_argument("--n-sims", type=int, default=config.N_SIMS)
    parser.add_argument("--sim-all-matchdays", dest="sim_all", action="store_true", default=None)
    parser.add_argument("--latest-matchday-only", dest="sim_all", action="store_false")
    parser.add_argument("--reset", action="store_true", help="DROP all project tables first (destructive)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    engine = get_engine()
    if args.reset:
        reset_db(engine)
    init_schema(engine)
    sim_all = args.sim_all if args.sim_all is not None else args.mode == "full"
    ctx = Context(engine=engine, mode=args.mode, raw_dir=args.raw_dir, first=args.first_season,
                  last=args.last_season, refetch=args.refetch, offline=args.offline,
                  n_sims=args.n_sims, sim_all_matchdays=sim_all)
    try:
        used = run_pipeline(ctx, args.runner)
    except Exception as error:                                   # noqa: BLE001
        log.error("PIPELINE FAILED: %s", error)
        return 1
    log.info("PIPELINE FINISHED (%s mode, %s runner)", args.mode, used)
    return 0


if __name__ == "__main__":
    sys.exit(main())
