"""Vercel entrypoint for the website and its Python analysis API."""

import csv
import json
import logging
import time
from functools import lru_cache
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from common import MIN_SEASON, ROOT, current_season, season_range
from display import CSP
from pipeline import run_pipeline
from pull_data import SourceError, player_search


MAX_SEASONS = 5
CACHE_SECONDS = 6 * 60 * 60
ANALYSIS_SLOTS = BoundedSemaphore(2)
SAMPLE_PATH = ROOT / "samples" / "verlander-2023-2024-min10.json"
API_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def same_origin(request: Request):
    if request.headers.get("sec-fetch-site") not in {None, "none", "same-origin"}:
        raise HTTPException(403, "Open the analysis directly on this website.")


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(HTTPException)
async def http_error(request, error):
    return JSONResponse({"error": error.detail}, status_code=error.status_code, headers=API_HEADERS)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    return JSONResponse({"error": "Enter a pitcher, valid start and end seasons, and a minimum from 1 to 1000."},
                        status_code=400, headers=API_HEADERS)


@app.exception_handler(ValueError)
async def invalid_value(request, error):
    return JSONResponse({"error": str(error)}, status_code=400, headers=API_HEADERS)


@app.exception_handler(SourceError)
async def upstream_error(request, error):
    return JSONResponse({"error": str(error)}, status_code=502, headers=API_HEADERS)


async def storage_error(request, error):
    logging.exception("Could not process analysis data", exc_info=error)
    return JSONResponse({"error": "Could not process the analysis. Please try again."},
                        status_code=500, headers=API_HEADERS)


app.add_exception_handler(OSError, storage_error)
app.add_exception_handler(csv.Error, storage_error)


@lru_cache(maxsize=1)
def default_model():
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=32)
def hosted_analysis(pitcher, start, end, minimum, cache_window):
    # The cache is disposable and scoped to one warm function instance. Raw data
    # is removed after each run instead of accumulating in Vercel's /tmp space.
    if not ANALYSIS_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "The analysis service is busy. Please try again shortly.")
    try:
        with TemporaryDirectory(prefix="pitch-sequencing-") as directory:
            model, _ = run_pipeline(pitcher, start, end, minimum, data_dir=directory)
        return model
    finally:
        ANALYSIS_SLOTS.release()


@app.get("/api/config", dependencies=[Depends(same_origin)])
def config():
    return JSONResponse({"minSeason": MIN_SEASON, "maxSeason": current_season(),
                         "maxSeasons": MAX_SEASONS, "hasModel": True}, headers=API_HEADERS)


@app.get("/api/model", dependencies=[Depends(same_origin)])
def sample_model():
    return JSONResponse(default_model(), headers=API_HEADERS)


@app.get("/api/players", dependencies=[Depends(same_origin)])
def players(q: str = Query(min_length=1, max_length=80)):
    return JSONResponse(player_search(q)[:12], headers=API_HEADERS)


@app.get("/api/analysis", dependencies=[Depends(same_origin)])
def analysis(pitcher: str = Query(min_length=1, max_length=80),
             start: int = Query(), end: int = Query(),
             min_samples: int = Query(default=10, ge=1, le=1000)):
    seasons = season_range(start, end)
    if len(seasons) > MAX_SEASONS:
        raise ValueError(f"Choose up to {MAX_SEASONS} seasons per analysis.")
    pitcher = pitcher.strip()
    if not pitcher:
        raise ValueError("Enter a pitcher name or MLB player ID.")
    sample = default_model()
    if (pitcher.casefold() in {str(sample["pitcher"]["id"]), sample["pitcher"]["name"].casefold()}
            and start == sample["audit"][0]["season"] and end == sample["audit"][-1]["season"]
            and min_samples == sample["minimum"]):
        result = sample
    else:
        result = hosted_analysis(pitcher, start, end, min_samples, int(time.time() // CACHE_SECONDS))
    return JSONResponse(result, headers=API_HEADERS)


# Vercel promotes these static files to its CDN; uvicorn serves the same files
# locally. Declare this last so the API routes take priority.
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="website")
