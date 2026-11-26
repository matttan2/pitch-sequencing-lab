"""Resolve an MLB player and download one Baseball Savant CSV per regular season."""

import argparse
import csv
import io
import json
import time
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from common import ROOT, SAVANT, atomic_write, current_season, season_range


MLB_PEOPLE = "https://statsapi.mlb.com/api/v1/people"
REQUIRED_COLUMNS = {
    "pitch_type", "pitcher", "game_year", "game_type", "game_date", "game_pk",
    "at_bat_number", "pitch_number", "balls", "strikes", "events", "description",
}


class SourceError(RuntimeError):
    """An upstream response could not be retrieved or verified."""


def download(url, accept):
    request = Request(url, headers={"User-Agent": "Pitch-Sequencing-Lab/1.0", "Accept": accept})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return response.read()
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise SourceError(f"{request.host} returned HTTP {error.code}.") from error
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == 2:
                raise SourceError(f"Could not connect to {request.host}: {error}") from error
        time.sleep(attempt + 1)


def player_search(query):
    query = query.strip()
    if not query or len(query) > 80:
        raise ValueError("Enter a player name or MLB player ID.")
    endpoint = f"{MLB_PEOPLE}/{int(query)}" if query.isdecimal() else (
        f"{MLB_PEOPLE}/search?{urlencode({'names': query, 'sportIds': 1})}"
    )
    try:
        payload = json.loads(download(endpoint, "application/json"))
    except SourceError as error:
        if query.isdecimal() and str(error).endswith("HTTP 404."):
            return []
        raise
    except ValueError as error:
        raise SourceError("MLB player lookup returned invalid JSON.") from error
    return [
        {"id": person["id"], "name": person["fullName"],
         "position": person.get("primaryPosition", {}).get("abbreviation", ""),
         "debut": person.get("mlbDebutDate", "")[:4]}
        for person in payload.get("people", []) if "id" in person and "fullName" in person
    ]


def resolve_player(query):
    people = player_search(str(query))
    exact = [person for person in people if person["name"].casefold() == str(query).strip().casefold()]
    matches = exact or people
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ValueError(f"No MLB player found for {query!r}.")
    options = ", ".join(f"{person['name']} ({person['id']})" for person in matches[:8])
    raise ValueError(f"Player name is ambiguous. Choose an MLB ID from {options}.")


def savant_url(pitcher_id, season):
    query = {
        "all": "true", "type": "details", "player_type": "pitcher",
        "pitchers_lookup[]": pitcher_id, "hfSea": f"{season}|", "hfGT": "R|",
        "game_date_gt": f"{season}-01-01", "game_date_lt": f"{season}-12-31",
        "group_by": "name", "min_pitches": 0, "min_results": 0, "min_pas": 0,
    }
    return f"{SAVANT}/statcast_search/csv?{urlencode(query)}"


def fetch_season(pitcher_id, season, data_dir=ROOT / "data", refresh=False):
    path = Path(data_dir) / "raw" / str(pitcher_id) / f"{season}.csv"
    try:
        age = time.time() - path.stat().st_mtime
        if not refresh and (season < current_season() or age < 6 * 60 * 60):
            return path
    except FileNotFoundError:
        pass

    content = download(savant_url(pitcher_id, season), "text/csv")
    try:
        rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
        if not REQUIRED_COLUMNS.issubset(rows.fieldnames or []):
            raise SourceError(f"Savant returned unexpected CSV columns for {season}.")
        expected = (str(pitcher_id), str(season), "R")
        for row in rows:
            if None in row or None in row.values():
                raise SourceError(f"Savant returned an incomplete or malformed row for {season}.")
            if (row["pitcher"], row["game_year"], row["game_type"]) != expected:
                raise SourceError(f"Savant returned a row outside the requested pitcher, year or game type ({season}).")
    except (UnicodeError, csv.Error) as error:
        raise SourceError(f"Savant returned invalid CSV for {season}.") from error
    atomic_write(path, content)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pitcher", help="MLB player name or ID")
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int, nargs="?")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    try:
        seasons = season_range(args.start, args.end if args.end is not None else args.start)
        player = resolve_player(args.pitcher)
        for season in seasons:
            print(fetch_season(player["id"], season, args.data_dir, args.refresh))
    except (ValueError, SourceError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
