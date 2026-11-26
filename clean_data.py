"""Normalize Savant pitch rows, retaining their ordered plate-appearance keys."""

import argparse
import csv
from collections import Counter
from pathlib import Path

from common import write_json
from pull_data import REQUIRED_COLUMNS, savant_url


NON_PITCHES = {"automatic_ball", "automatic_strike", "no_pitch", "pitch_timer_violation"}
HITS = {"single", "double", "triple", "home_run"}
OUTS = {
    "field_out", "force_out", "grounded_into_double_play", "double_play", "triple_play",
    "fielders_choice_out", "sac_fly", "sac_bunt", "sac_fly_double_play", "sac_bunt_double_play",
    "other_out", "batter_interference",
}
OTHER_ENDINGS = {"field_error", "fielders_choice", "catcher_interf", "catcher_interference"}
BALLS = {"ball", "blocked_ball", "intent_ball", "pitchout"}
STRIKES = {
    "called_strike", "swinging_strike", "swinging_strike_blocked", "foul_tip", "missed_bunt",
    "bunt_foul_tip", "swinging_pitchout", "foul_tip_pitchout",
}
FOULS = {"foul", "foul_bunt", "foul_pitchout"}
RUNNER_EVENTS = ("caught_stealing", "pickoff", "stolen_base", "wild_pitch", "passed_ball", "runner_double_play")


def classify(event, description, balls, strikes):
    if event in {"strikeout", "strikeout_double_play"}:
        return "strikeout"
    if event in OUTS:
        return "in_play_out"
    if event in HITS:
        return "hit"
    if event in {"walk", "intent_walk"}:
        return "walk"
    if event == "hit_by_pitch" or description == "hit_by_pitch":
        return "hit_by_pitch"
    if event in OTHER_ENDINGS:
        return "other"
    if event and event != "truncated_pa" and not event.startswith(RUNNER_EVENTS):
        return None
    if description in BALLS:
        return "walk" if balls == 3 else "ball"
    if description in STRIKES or (description == "foul_bunt" and strikes == 2):
        return "strikeout" if strikes == 2 else "strike"
    if description in FOULS:
        return "foul"
    return None


def normalize(row, pitcher_id, season):
    description = row["description"] or ""
    event = row["events"] or ""
    pitch_type = (row["pitch_type"] or "").strip()
    if description in NON_PITCHES:
        return None, "automatic or non-pitch event"
    if not pitch_type or pitch_type == "UN":
        return None, "unknown pitch type"
    try:
        balls, strikes = int(row["balls"]), int(row["strikes"])
        key = [int(row[field]) for field in ("game_pk", "at_bat_number", "pitch_number")]
    except (ValueError, TypeError):
        return None, "invalid pitch or count fields"
    if balls not in range(4) or strikes not in range(3) or not row["game_date"]:
        return None, "invalid pitch or count fields"
    outcome = classify(event, description, balls, strikes)
    if not outcome:
        return None, f"unmapped: {event or description or 'empty outcome'}"
    return {
        "pitcher": pitcher_id, "season": season, "date": row["game_date"],
        "game": key[0], "pa": key[1], "pitch": key[2], "batter": row.get("batter", ""),
        "stand": row.get("stand", ""), "type": pitch_type,
        "name": row.get("pitch_name") or pitch_type, "balls": balls, "strikes": strikes,
        "outcome": outcome, "event": event, "description": description,
    }, None


def clean_files(files, pitcher_id, player_name):
    pitches = {}
    audits = []
    for season, path in sorted(files.items()):
        raw = 0
        skipped = Counter()
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.DictReader(stream)
            if not REQUIRED_COLUMNS.issubset(rows.fieldnames or []):
                raise ValueError(f"Missing required Savant CSV columns in {path}.")
            for row in rows:
                raw += 1
                if (row["pitcher"], row["game_year"], row["game_type"]) != (str(pitcher_id), str(season), "R"):
                    raise ValueError(f"Unexpected pitcher, season, or game type in {path}, row {rows.line_num}.")
                pitch, reason = normalize(row, pitcher_id, season)
                if reason:
                    skipped[reason] += 1
                    continue
                key = (pitch["game"], pitch["pa"], pitch["pitch"])
                if key in pitches:
                    if pitches[key] != pitch:
                        raise ValueError(f"Conflicting pitch rows for game/PA/pitch {key} in {path}.")
                    skipped["duplicate pitch"] += 1
                    continue
                pitches[key] = pitch
        audits.append({"season": season, "raw_rows": raw, "usable": raw - sum(skipped.values()),
                       "skipped": dict(skipped), "source": savant_url(pitcher_id, season)})
    ordered = sorted(pitches.values(), key=lambda p: (p["date"], p["game"], p["pa"], p["pitch"]))
    return {"pitcher": {"id": pitcher_id, "name": player_name}, "audit": audits, "pitches": ordered}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pitcher", type=int, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("csv", nargs="+", type=Path, help="Raw files named YEAR.csv")
    args = parser.parse_args()
    try:
        files = {int(path.stem): path for path in args.csv}
        if len(files) != len(args.csv):
            raise ValueError("Supply one raw CSV per season.")
        write_json(args.output, clean_files(files, args.pitcher, args.name))
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
