"""SYNTHETIC demo data in the OpenLigaDB JSON format - for testing the pipeline offline.

    python tools/make_demo_data.py                 # writes data/demo_raw/*.json
    python -m src.pipeline --mode full --offline --raw-dir data/demo_raw --reset

!!! These are NOT real Bundesliga results. Use them to check that your setup works.
    For the project itself download the real data:  python -m src.pipeline --mode full

The generator plants a few realistic problems on purpose so that validation has something to find:
  * bl2 2015 : one team has 6 points deducted in the "official" table
  * bl1 2013 : one finished match has no final result entry (volunteer forgot it)
  * bl2 2012 : 8% of the matches have no goal list
  * 2020     : stadiums closed (attendance 0), lower home advantage
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

CITIES = ["Munich", "Dortmund", "Leipzig", "Berlin", "Leverkusen", "Frankfurt", "Hamburg", "Cologne",
          "Stuttgart", "Bremen", "Mainz", "Freiburg", "Hannover", "Nuremberg", "Duesseldorf", "Augsburg"]


def round_robin(teams: list[int]) -> list[list[tuple[int, int]]]:
    """Circle method: 34 rounds of 9 (home, away) pairs for 18 teams."""
    n, arr, rounds = len(teams), teams[:], []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = arr[i], arr[n - 1 - i]
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        rounds.append(pairs)
        arr = [arr[0]] + [arr[-1]] + arr[1:-1]
    return rounds + [[(b, a) for a, b in rd] for rd in rounds]


def local_offset(dt: datetime) -> int:
    return 2 if 3 <= dt.month <= 10 else 1


def build(out_dir: Path, first: int, last: int, unfinished_last: int, seed: int) -> None:
    rng, pyrng = np.random.default_rng(seed), random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    n_pool = 60
    strength = rng.normal(0, 1, n_pool)
    order = list(np.argsort(-strength))
    league_teams = {"bl1": [int(t) + 1 for t in order[:18]], "bl2": [int(t) + 1 for t in order[18:36]]}
    fresh = [int(t) + 1 for t in order[36:]]
    match_id, goal_id = 100000, 1

    for season in range(first, last + 1):
        strength += rng.normal(0, 0.2, n_pool) - 0.05 * strength     # drift + mean reversion
        finals: dict[str, list[dict]] = {}
        for league, teams in league_teams.items():
            rounds = round_robin(teams[:])
            matches, results = [], {t: [0, 0, 0, 0, 0] for t in teams}   # pts, gf, ga, played, won
            for md, pairs in enumerate(rounds, start=1):
                base_day = datetime(season, 8, 15) + timedelta(days=7 * (md - 1) + (21 if md > 17 else 0))
                for slot, (home, away) in enumerate(pairs):
                    kickoff = base_day + (timedelta(hours=13, minutes=30) if slot > 1 else
                                          (timedelta(days=-1, hours=18, minutes=30) if slot == 0
                                           else timedelta(days=1, hours=14, minutes=30)))
                    closed = season == 2020
                    diff = strength[home - 1] - strength[away - 1]
                    lam_h = np.exp((0.22 if closed else 0.40) + 0.28 * diff)
                    lam_a = np.exp(0.15 - 0.28 * diff)
                    hg, ag = int(rng.poisson(lam_h)), int(rng.poisson(lam_a))
                    unfinished = season == last and md > 34 - unfinished_last
                    match_id += 1
                    off = local_offset(kickoff)
                    local = kickoff + timedelta(hours=off)
                    goals, ht = [], [0, 0]
                    if not unfinished:
                        events = ([(int(rng.integers(1, 91)), "h") for _ in range(hg)] +
                                  [(int(rng.integers(1, 91)), "a") for _ in range(ag)])
                        events.sort()
                        sh = sa = 0
                        for minute, side in events:
                            sh, sa = (sh + 1, sa) if side == "h" else (sh, sa + 1)
                            overtime = minute >= 88 and pyrng.random() < 0.15
                            goals.append({"goalID": goal_id, "scoreTeam1": sh, "scoreTeam2": sa,
                                          "matchMinute": 90 if overtime else minute,
                                          "goalGetterID": int(rng.integers(1, 400)) + (home if side == "h" else away) * 1000,
                                          "goalGetterName": f"Player {int(rng.integers(1, 400))}",
                                          "isPenalty": pyrng.random() < 0.1, "isOwnGoal": pyrng.random() < 0.03,
                                          "isOvertime": overtime, "comment": None})
                            goal_id += 1
                            if minute <= 45:
                                ht = [sh, sa]
                    attendance = int(rng.integers(15000, 75000))
                    if closed:
                        attendance = 0 if pyrng.random() < 0.9 else int(rng.integers(500, 9000))
                    if pyrng.random() < 0.03 or unfinished:
                        attendance = None
                    result_list = [] if unfinished else [
                        {"resultID": match_id * 10 + 1, "resultName": "Endergebnis", "pointsTeam1": hg,
                         "pointsTeam2": ag, "resultOrderID": 1, "resultTypeID": 2, "resultDescription": "Ergebnis nach Spielende"},
                        {"resultID": match_id * 10 + 2, "resultName": "Halbzeit", "pointsTeam1": ht[0],
                         "pointsTeam2": ht[1], "resultOrderID": 2, "resultTypeID": 1, "resultDescription": "Ergebnis zur Halbzeit"}]
                    if result_list and pyrng.random() < 0.015:
                        result_list = result_list[:1]                       # missing halftime score
                    if league == "bl1" and season == 2013 and md == 10 and slot == 3:
                        result_list = [r for r in result_list if r["resultTypeID"] != 2]   # planted problem
                    if league == "bl2" and season == 2012 and pyrng.random() < 0.08:
                        goals = []                                          # planted problem
                    matches.append({
                        "matchID": match_id, "matchDateTime": local.strftime("%Y-%m-%dT%H:%M:%S"),
                        "timeZoneID": "W. Europe Standard Time", "leagueId": 4000 + season,
                        "leagueName": f"{'1' if league == 'bl1' else '2'}. Fussball-Bundesliga {season}/{season + 1}",
                        "leagueSeason": season, "leagueShortcut": league,
                        "matchDateTimeUTC": kickoff.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "group": {"groupName": f"{md}. Spieltag", "groupOrderID": md, "groupID": season * 100 + md},
                        "team1": {"teamId": home, "teamName": f"Demo FC {home:02d}", "shortName": f"D{home:02d}",
                                  "teamIconUrl": None, "teamGroupName": None},
                        "team2": {"teamId": away, "teamName": f"Demo FC {away:02d}", "shortName": f"D{away:02d}",
                                  "teamIconUrl": None, "teamGroupName": None},
                        "lastUpdateDateTime": (local + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.000"),
                        "matchIsFinished": not unfinished, "matchResults": result_list, "goals": goals,
                        "location": {"locationID": home + 5000, "locationCity": CITIES[home % len(CITIES)],
                                     "locationStadium": f"Demo Arena {home:02d}"},
                        "numberOfViewers": attendance})
                    if not unfinished:
                        for team, gf, ga in ((home, hg, ag), (away, ag, hg)):
                            r = results[team]
                            r[0] += 3 if gf > ga else (1 if gf == ga else 0)
                            r[1] += gf; r[2] += ga; r[3] += 1; r[4] += int(gf > ga)
            (out_dir / f"{league}_{season}.json").write_text(json.dumps(matches), encoding="utf-8")
            table = []
            deduct_team = teams[5] if (league == "bl2" and season == 2015) else None
            for team, (pts, gf, ga, played, won) in results.items():
                table.append({"teamInfoId": team, "teamName": f"Demo FC {team:02d}", "shortName": f"D{team:02d}",
                              "teamIconUrl": None, "points": pts - (6 if team == deduct_team else 0),
                              "opponentGoals": ga, "goals": gf, "matches": played, "won": won,
                              "lost": 0, "draw": 0, "goalDiff": gf - ga})
            table.sort(key=lambda r: (-r["points"], -r["goalDiff"], -r["goals"]))
            (out_dir / f"table_{league}_{season}.json").write_text(json.dumps(table), encoding="utf-8")
            finals[league] = sorted(results, key=lambda t: (-results[t][0], -(results[t][1] - results[t][2]), -results[t][1]))
        # promotion and relegation (3 up, 3 down, 3 new teams enter the second league)
        down, up = finals["bl1"][-3:], finals["bl2"][:3]
        new_in = [fresh.pop(0) for _ in range(3)] if len(fresh) >= 3 else []
        out_bl2 = finals["bl2"][-3:]
        league_teams["bl1"] = [t for t in league_teams["bl1"] if t not in down] + up
        league_teams["bl2"] = [t for t in league_teams["bl2"] if t not in up and t not in out_bl2] + down + (new_in or out_bl2)
        fresh.extend(out_bl2 if new_in else [])
    print(f"Demo files written to {out_dir} ({first}..{last}). SYNTHETIC DATA - not real results.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/demo_raw"))
    ap.add_argument("--first", type=int, default=2010)
    ap.add_argument("--last", type=int, default=2025)
    ap.add_argument("--unfinished-last-matchdays", type=int, default=3,
                    help="leave the last N matchdays of the final season unplayed (to test simulations)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    build(a.out, a.first, a.last, a.unfinished_last_matchdays, a.seed)
