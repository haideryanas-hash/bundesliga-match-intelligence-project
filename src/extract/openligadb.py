"""Extract layer: call OpenLigaDB, cache every response as a raw JSON file.

Rules followed (see project brief): 1 second pause between calls, cache everything,
never hide a failure. The rest of the pipeline reads only the raw files.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path

import requests

from src import config

log = logging.getLogger(__name__)


def get_data(path: str, retries: int = config.API_RETRIES):
    """Call one OpenLigaDB endpoint. Returns parsed JSON, or None after all retries failed."""
    url = f"{config.BASE_URL}/{path}"
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            return response.json()
        except (requests.exceptions.RequestException, ValueError) as error:
            log.warning("Failed (%s/%s): %s -> %s", attempt, retries, path, error)
            time.sleep(config.API_PAUSE_SECONDS * attempt)   # back off, also covers rate limits
        finally:
            time.sleep(config.API_PAUSE_SECONDS)
    return None


def match_file(raw_dir: Path, league: str, season: int) -> Path:
    return raw_dir / f"{league}_{season}.json"


def table_file(raw_dir: Path, league: str, season: int) -> Path:
    return raw_dir / f"table_{league}_{season}.json"


def write_json_atomic(target: Path, payload) -> None:
    """Write via a temp file so a crash never leaves a half-written raw file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _is_finished_complete(matches: list[dict]) -> bool:
    return len(matches) == config.MATCHES_PER_SEASON and all(m.get("matchIsFinished") for m in matches)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _matchday_of(match: dict):
    return (match.get("group") or {}).get("groupOrderID")


def refresh_season_incrementally(raw_dir: Path, league: str, season: int) -> bool:
    """Re-fetch only matchdays that are unfinished or changed. Returns True if the raw file changed."""
    path = match_file(raw_dir, league, season)
    matches = read_json(path)
    by_md: dict[int, list[dict]] = {}
    for match in matches:
        by_md.setdefault(_matchday_of(match), []).append(match)

    unfinished = sorted(md for md, ms in by_md.items() if not all(x.get("matchIsFinished") for x in ms))
    finished = sorted(md for md, ms in by_md.items() if all(x.get("matchIsFinished") for x in ms))
    to_check = set(unfinished) | set(finished[-3:])   # volunteers mostly edit recent matchdays
    changed = False
    for md in sorted(m for m in to_check if m is not None):
        stored_last = max((_parse_dt(x.get("lastUpdateDateTime")) for x in by_md[md]
                           if x.get("lastUpdateDateTime")), default=None)
        refetch = md in unfinished
        if not refetch:
            api_last = _parse_dt(get_data(f"getlastchangedate/{league}/{season}/{md}"))
            refetch = api_last is None or stored_last is None or api_last.replace(tzinfo=None) > stored_last.replace(tzinfo=None)
        if refetch:
            fresh = get_data(f"getmatchdata/{league}/{season}/{md}")
            if fresh:
                ids = {m["matchID"] for m in fresh}
                matches = [m for m in matches if m["matchID"] not in ids and _matchday_of(m) != md] + fresh
                changed = True
    if changed:
        write_json_atomic(path, matches)
    return changed


def extract_all(raw_dir: Path, mode: str, first: int, last: int, refetch: bool = False,
                offline: bool = False) -> dict:
    """Fill data/raw. Returns {'changed': [(league, season)], 'failed': [...], 'files': n}.

    full         : download missing files (or everything with refetch=True)
    incremental  : skip finished historical seasons, refresh unfinished/changed matchdays
    offline      : never call the API (rebuild from raw files only)
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    changed: list[tuple[str, int]] = []
    failed: list[str] = []
    for league in config.LEAGUES:
        for season in range(first, last + 1):
            m_path, t_path = match_file(raw_dir, league, season), table_file(raw_dir, league, season)
            if offline:
                if m_path.exists():
                    changed.append((league, season))
                else:
                    failed.append(f"{league}_{season} (no raw file, offline)")
                continue
            if mode == "full":
                need_matches = refetch or not m_path.exists()
                need_table = refetch or not t_path.exists()
                if need_matches:
                    data = get_data(f"getmatchdata/{league}/{season}")
                    if data:
                        write_json_atomic(m_path, data)
                        log.info("%s %s: %s matches", league, season, len(data))
                    else:
                        failed.append(f"getmatchdata/{league}/{season}")
                if need_table:
                    table = get_data(f"getbltable/{league}/{season}")
                    if table:
                        write_json_atomic(t_path, table)
                    else:
                        failed.append(f"getbltable/{league}/{season}")
                if m_path.exists():
                    changed.append((league, season))
            else:  # incremental
                if not m_path.exists():
                    data = get_data(f"getmatchdata/{league}/{season}")
                    if data:
                        write_json_atomic(m_path, data)
                        changed.append((league, season))
                    else:
                        failed.append(f"getmatchdata/{league}/{season}")
                elif _is_finished_complete(read_json(m_path)):
                    pass                                     # finished historical season: skip
                elif refresh_season_incrementally(raw_dir, league, season):
                    changed.append((league, season))
                if not t_path.exists() or (league, season) in changed:
                    table = get_data(f"getbltable/{league}/{season}")
                    if table:
                        write_json_atomic(t_path, table)
                        if (league, season) not in changed:
                            changed.append((league, season))
    return {"changed": changed, "failed": failed}
