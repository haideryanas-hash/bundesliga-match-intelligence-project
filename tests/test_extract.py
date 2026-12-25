"""Extraction logic with a mocked API (no network)."""
import json

from src import config
from src.extract import openligadb as api


def _match(match_id, md, finished, updated):
    return {"matchID": match_id, "group": {"groupOrderID": md}, "matchIsFinished": finished,
            "lastUpdateDateTime": updated}


def test_incremental_refresh_only_refetches_unfinished_or_changed_matchdays(tmp_path, monkeypatch):
    raw = [_match(1, 1, True, "2024-08-24T10:00:00"), _match(2, 2, False, "2024-08-31T10:00:00")]
    api.write_json_atomic(api.match_file(tmp_path, "bl1", 2024), raw)
    calls = []

    def fake_get(path, retries=3):
        calls.append(path)
        if path.startswith("getlastchangedate"):
            return "2024-08-24T10:00:00"                       # matchday 1 did not change
        return [_match(2, 2, True, "2024-09-01T10:00:00")]      # matchday 2 is finished now
    monkeypatch.setattr(api, "get_data", fake_get)
    assert api.refresh_season_incrementally(tmp_path, "bl1", 2024) is True
    assert "getmatchdata/bl1/2024/2" in calls and "getmatchdata/bl1/2024/1" not in calls
    stored = json.loads(api.match_file(tmp_path, "bl1", 2024).read_text())
    assert all(m["matchIsFinished"] for m in stored) and len(stored) == 2


def test_incremental_mode_skips_finished_historical_seasons(tmp_path, monkeypatch):
    season = [_match(i, 1 + i // 9, True, "2011-05-01T10:00:00") for i in range(config.MATCHES_PER_SEASON)]
    api.write_json_atomic(api.match_file(tmp_path, "bl1", 2010), season)
    api.write_json_atomic(api.table_file(tmp_path, "bl1", 2010), [{"teamInfoId": 1}])
    seen = []
    monkeypatch.setattr(api, "get_data", lambda path, retries=3: seen.append(path))
    result = api.extract_all(tmp_path, "incremental", 2010, 2010)
    assert not any("bl1" in p for p in seen)                   # nothing requested for the finished bl1 season
    assert ("bl1", 2010) not in result["changed"]


def test_full_mode_uses_cached_raw_files_and_reports_failures(tmp_path, monkeypatch):
    api.write_json_atomic(api.match_file(tmp_path, "bl1", 2010), [_match(1, 1, True, None)])
    api.write_json_atomic(api.table_file(tmp_path, "bl1", 2010), [{"teamInfoId": 1}])
    monkeypatch.setattr(api, "get_data", lambda path, retries=3: None)   # API down
    result = api.extract_all(tmp_path, "full", 2010, 2010)
    assert ("bl1", 2010) in result["changed"]                  # cached file still used
    assert any("bl2" in f for f in result["failed"])           # missing league-season is reported, not hidden
