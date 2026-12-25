"""Explore the API by hand (project checkpoint days 1-3).

    python -m src.extract.explore            # downloads bl1/2024 if needed and prints evidence

Prints one full match object, then resultName / resultTypeID of three matches so that the
final score and the halftime score are identified from the data, not guessed.
"""
import json

from src import config
from src.extract import openligadb as api


def main(league: str = "bl1", season: int = 2024) -> None:
    path = api.match_file(config.RAW_DIR, league, season)
    if not path.exists():
        data = api.get_data(f"getmatchdata/{league}/{season}")
        if not data:
            raise SystemExit("API call failed - check your internet connection")
        api.write_json_atomic(path, data)
    matches = api.read_json(path)
    finished = [m for m in matches if m.get("matchIsFinished")]
    print(f"{len(matches)} matches, {len(finished)} finished\n")
    print("=== ONE FULL MATCH OBJECT ===")
    print(json.dumps(finished[0], indent=2, ensure_ascii=False))
    print("\n=== RESULT TYPES OF THREE MATCHES ===")
    for match in finished[:3]:
        print(match["team1"]["teamName"], "-", match["team2"]["teamName"])
        for result in match.get("matchResults", []):
            print("   ", result.get("resultName"), "| resultTypeID =", result.get("resultTypeID"),
                  "| orderID =", result.get("resultOrderID"),
                  "|", result.get("pointsTeam1"), ":", result.get("pointsTeam2"))


if __name__ == "__main__":
    main()
