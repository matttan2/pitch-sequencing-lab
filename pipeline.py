"""Run download, normalization, and modeling for a pitcher and inclusive season range."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from clean_data import clean_files
from common import ROOT, season_range, write_json
from pull_data import SourceError, fetch_season, resolve_player
from run_model import build_model


def run_pipeline(pitcher, start, end, minimum=10, *, data_dir=ROOT / "data", refresh=False):
    seasons = season_range(start, end)
    if not 1 <= minimum <= 1000:
        raise ValueError("Minimum samples must be from 1 to 1000.")
    player = resolve_player(pitcher)
    pitcher_id = player["id"]
    data_dir = Path(data_dir)

    def fetch(year):
        return fetch_season(pitcher_id, year, data_dir, refresh)

    with ThreadPoolExecutor(max_workers=3) as executor:
        files = dict(zip(seasons, executor.map(fetch, seasons)))
    cleaned = clean_files(files, pitcher_id, player["name"])
    model = build_model(cleaned, minimum)
    stem = str(start) if start == end else f"{start}-{end}"
    clean_path = data_dir / "clean" / str(pitcher_id) / f"{stem}.json"
    model_path = data_dir / "models" / str(pitcher_id) / f"{stem}-min{minimum}.json"
    write_json(clean_path, cleaned)
    write_json(model_path, model)
    return model, model_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pitcher", help="MLB player name or ID")
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int, nargs="?")
    parser.add_argument("--min-samples", type=int, default=10)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    try:
        model, path = run_pipeline(args.pitcher, args.start, args.end if args.end is not None else args.start,
                                   args.min_samples, data_dir=args.data_dir, refresh=args.refresh)
    except (ValueError, SourceError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    for season in model["audit"]:
        print(f"{season['season']}: {season['usable']:,} modeled pitches from {season['raw_rows']:,} source rows")
    print(path)


if __name__ == "__main__":
    main()
