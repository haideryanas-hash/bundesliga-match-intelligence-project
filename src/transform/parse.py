"""Transform layer: flatten OpenLigaDB JSON into tidy DataFrames.

Pure functions (no database, no network) so they are easy to unit-test.
Volunteer-entered data is messy: every optional field is handled, no match is dropped for
a missing halftime score or attendance.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from src import config
from src.extract.openligadb import match_file, read_json, table_file

log = logging.getLogger(__name__)

BERLIN = ZoneInfo("Europe/Berlin")

# matchResults contains several result types. Identify them by name first, then by type id.
# Confirm these against your own data with:  python -m src.extract.explore
FINAL_NAME_HINTS = ("endergebnis", "final", "full")
HALFTIME_NAME_HINTS = ("halbzeit", "half")
FINAL_TYPE_ID = 2
HALFTIME_TYPE_ID = 1

MATCH_COLUMNS = [
    "match_id", "league_shortcut", "season_start_year", "matchday", "kickoff_utc",
    "home_team_id", "away_team_id", "home_goals_ht", "away_goals_ht", "home_goals_ft",
    "away_goals_ft", "is_finished", "attendance", "venue_id", "last_update_utc",
]
GOAL_COLUMNS = [
    "goal_id", "match_id", "minute", "scorer_id", "scorer_name", "score_home_after",
    "score_away_after", "is_penalty", "is_own_goal", "is_overtime",
]


# ----------------------------------------------------------------- cleaning helpers
def clean_league_name(raw_name: str | None, fallback: str) -> str:
    """'1. Fussball-Bundesliga 2024/2025' -> '1. Fussball-Bundesliga' (strip the season suffix)."""
    if not raw_name:
        return fallback
    return re.sub(r"\s*\d{4}\s*/\s*\d{2,4}\s*$", "", raw_name).strip() or fallback


def to_int(value) -> int | None:
    """Convert to int, return None for None / '' / NaN / non-numeric values."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def to_utc(match: dict) -> datetime | None:
    """Kickoff in UTC. Prefer matchDateTimeUTC; fall back to local time in Europe/Berlin."""
    utc_text = match.get("matchDateTimeUTC")
    if utc_text:
        try:
            return datetime.fromisoformat(utc_text.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            pass
    local_text = match.get("matchDateTime")
    if local_text:
        try:
            naive = datetime.fromisoformat(local_text)
            return naive.replace(tzinfo=BERLIN).astimezone(timezone.utc)
        except ValueError:
            return None
    return None


def parse_timestamp(value: str | None) -> datetime | None:
    """lastUpdateDateTime has no timezone in the API; it is Berlin local time."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:                      # Python < 3.11 dislikes e.g. ".1" fractional seconds
        try:
            parsed = pd.to_datetime(value).to_pydatetime()
        except (ValueError, TypeError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BERLIN)
    return parsed.astimezone(timezone.utc)


def pick_result(results: list[dict] | None, kind: str) -> tuple[int | None, int | None]:
    """Return (team1 points, team2 points) for 'final' or 'halftime'; (None, None) if absent."""
    hints, type_id = ((FINAL_NAME_HINTS, FINAL_TYPE_ID) if kind == "final"
                      else (HALFTIME_NAME_HINTS, HALFTIME_TYPE_ID))
    results = results or []
    for result in results:                       # 1) by name
        name = (result.get("resultName") or "").lower()
        if any(hint in name for hint in hints):
            return to_int(result.get("pointsTeam1")), to_int(result.get("pointsTeam2"))
    for result in results:                       # 2) by type id
        if result.get("resultTypeID") == type_id:
            return to_int(result.get("pointsTeam1")), to_int(result.get("pointsTeam2"))
    return None, None


# ----------------------------------------------------------------- match / goal parsing
def parse_match(match: dict, league: str, season: int) -> dict | None:
    """Flatten one match object into a fact_match row (dict). None if the match is unusable."""
    kickoff = to_utc(match)
    team1, team2 = match.get("team1") or {}, match.get("team2") or {}
    matchday = to_int((match.get("group") or {}).get("groupOrderID"))
    if kickoff is None or team1.get("teamId") is None or team2.get("teamId") is None or matchday is None:
        return None
    ft_home, ft_away = pick_result(match.get("matchResults"), "final")
    ht_home, ht_away = pick_result(match.get("matchResults"), "halftime")
    location = match.get("location") or {}
    return {
        "match_id": int(match["matchID"]),
        "league_shortcut": league,
        "season_start_year": season,
        "matchday": matchday,
        "kickoff_utc": kickoff,
        "home_team_id": int(team1["teamId"]),
        "away_team_id": int(team2["teamId"]),
        "home_goals_ht": ht_home, "away_goals_ht": ht_away,
        "home_goals_ft": ft_home, "away_goals_ft": ft_away,
        "is_finished": bool(match.get("matchIsFinished")),
        "attendance": to_int(match.get("numberOfViewers")),
        "venue_id": to_int(location.get("locationID")),
        "last_update_utc": parse_timestamp(match.get("lastUpdateDateTime")),
    }


def parse_goals(match: dict) -> list[dict]:
    """Flatten the goals list of one match. Goals without a running score are skipped."""
    rows = []
    for goal in match.get("goals") or []:
        score_home, score_away = to_int(goal.get("scoreTeam1")), to_int(goal.get("scoreTeam2"))
        goal_id = to_int(goal.get("goalID"))
        if goal_id is None or score_home is None or score_away is None:
            log.warning("Skipped malformed goal in match %s: %s", match.get("matchID"), goal)
            continue
        scorer_id = to_int(goal.get("goalGetterID")) or None      # 0 means unknown scorer
        rows.append({
            "goal_id": goal_id, "match_id": int(match["matchID"]),
            "minute": to_int(goal.get("matchMinute")),
            "scorer_id": scorer_id, "scorer_name": (goal.get("goalGetterName") or None),
            "score_home_after": score_home, "score_away_after": score_away,
            "is_penalty": bool(goal.get("isPenalty")),
            "is_own_goal": bool(goal.get("isOwnGoal")),
            "is_overtime": bool(goal.get("isOvertime")),
        })
    return rows


def _team_row(team: dict) -> dict:
    return {"team_id": int(team["teamId"]), "team_name": team.get("teamName"),
            "short_name": team.get("shortName") or None,
            "icon_url": (team.get("teamIconUrl") or None) and team["teamIconUrl"][:300]}


def parse_season(matches: list[dict], league: str, season: int) -> dict[str, list[dict]]:
    """Parse one raw season file into row lists for teams, venues, matches and goals."""
    out = {"team": [], "venue": [], "match": [], "goal": [], "skipped": []}
    for match in matches:
        row = parse_match(match, league, season)
        if row is None or not 1 <= row["matchday"] <= 34:
            out["skipped"].append(match.get("matchID"))
            continue
        out["match"].append(row)
        out["goal"].extend(parse_goals(match))
        for side in ("team1", "team2"):
            if match.get(side) and match[side].get("teamId") is not None:
                out["team"].append({**_team_row(match[side]), "_kickoff": row["kickoff_utc"]})
        loc = match.get("location") or {}
        if to_int(loc.get("locationID")) is not None:
            out["venue"].append({"venue_id": int(loc["locationID"]),
                                 "city": loc.get("locationCity") or None,
                                 "stadium": loc.get("locationStadium") or None})
    return out


def dedupe_fixtures(df: pd.DataFrame) -> pd.DataFrame:
    """Keep one row per (league, season, home, away); latest update wins. Logs what was dropped."""
    key = ["league_shortcut", "season_start_year", "home_team_id", "away_team_id"]
    ordered = df.sort_values("last_update_utc", na_position="first")
    kept = ordered.drop_duplicates(subset=key, keep="last")
    if len(kept) < len(df):
        log.warning("Dropped %s duplicate fixtures", len(df) - len(kept))
    return kept.sort_values("match_id").reset_index(drop=True)


# ----------------------------------------------------------------- official table
def parse_official_table(rows: list[dict], league: str, season: int) -> list[dict]:
    """getbltable rows -> official_table rows."""
    out = []
    for row in rows or []:
        team_id = to_int(row.get("teamInfoId", row.get("teamId")))
        if team_id is None:
            continue
        out.append({"league_shortcut": league, "season_start_year": season, "team_id": team_id,
                    "official_points": to_int(row.get("points")) or 0,
                    "official_matches": to_int(row.get("matches")),
                    "official_goals": to_int(row.get("goals")),
                    "official_goals_against": to_int(row.get("opponentGoals"))})
    return out


# ----------------------------------------------------------------- orchestration of parsing
def build_dimensions(raw_dir: Path, first: int, last: int) -> dict[str, pd.DataFrame]:
    """Build dim_league, dim_team, dim_venue from ALL raw files (latest team name wins)."""
    leagues, teams, venues = [], [], []
    for league, info in config.LEAGUES.items():
        name = info["default_name"]
        for season in range(first, last + 1):
            path = match_file(raw_dir, league, season)
            if not path.exists():
                continue
            raw = read_json(path)
            parsed = parse_season(raw, league, season)
            teams.extend(parsed["team"])
            venues.extend(parsed["venue"])
            if raw and season == last:
                name = clean_league_name(raw[0].get("leagueName"), name)
        leagues.append({"league_shortcut": league, "league_name": name, "tier": info["tier"]})
    team_df = pd.DataFrame(teams)
    if not team_df.empty:
        team_df = (team_df.sort_values("_kickoff").drop_duplicates("team_id", keep="last")
                   .drop(columns="_kickoff").sort_values("team_id").reset_index(drop=True))
    venue_df = pd.DataFrame(venues)
    if not venue_df.empty:
        venue_df = venue_df.drop_duplicates("venue_id", keep="last").sort_values("venue_id").reset_index(drop=True)
    return {"league": pd.DataFrame(leagues), "team": team_df, "venue": venue_df}


def transform_seasons(raw_dir: Path, league_seasons: list[tuple[str, int]]) -> dict[str, pd.DataFrame]:
    """Parse the given raw season files into match / goal / official-table DataFrames."""
    matches, goals, official, skipped = [], [], [], 0
    for league, season in league_seasons:
        path = match_file(raw_dir, league, season)
        if not path.exists():
            continue
        parsed = parse_season(read_json(path), league, season)
        matches.extend(parsed["match"])
        goals.extend(parsed["goal"])
        skipped += len(parsed["skipped"])
        t_path = table_file(raw_dir, league, season)
        if t_path.exists():
            official.extend(parse_official_table(read_json(t_path), league, season))
    match_df = pd.DataFrame(matches, columns=MATCH_COLUMNS)
    if not match_df.empty:
        match_df = dedupe_fixtures(match_df)
        for col in ("home_goals_ht", "away_goals_ht", "home_goals_ft", "away_goals_ft",
                    "attendance", "venue_id"):
            match_df[col] = match_df[col].astype("Int64")
    goal_df = pd.DataFrame(goals, columns=GOAL_COLUMNS)
    if not goal_df.empty:
        goal_df = goal_df[goal_df["match_id"].isin(match_df["match_id"])]
        goal_df = goal_df.drop_duplicates("goal_id", keep="last").reset_index(drop=True)
        for col in ("minute", "scorer_id"):
            goal_df[col] = goal_df[col].astype("Int64")
    official_df = pd.DataFrame(official)
    log.info("Transformed %s matches, %s goals, %s official rows, %s skipped matches",
             len(match_df), len(goal_df), len(official_df), skipped)
    return {"match": match_df, "goal": goal_df, "official": official_df, "skipped": skipped}
