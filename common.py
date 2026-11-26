import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MIN_SEASON = 2008
SAVANT = "https://baseballsavant.mlb.com"


def current_season():
    return datetime.now(timezone.utc).year


def season_range(start, end):
    if not MIN_SEASON <= start <= end <= current_season():
        raise ValueError(f"Enter seasons from {MIN_SEASON} to {current_season()} in chronological order.")
    return range(start, end + 1)


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8"))
