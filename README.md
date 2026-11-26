# Pitch Sequencing Lab

Analyze an MLB pitcher's choices by ball-strike count. Select one season or an inclusive range to see a pooled model alongside each season's model and pitch mix.

## Run the dashboard

From this folder, run the following with Python 3.9 or newer. The app uses the Python standard library and works in a current browser.

```sh
python3 display.py
```

Open [Pitch Sequencing Lab](http://127.0.0.1:8765) for the project overview, then choose **Open analytics**. Enter a name or MLB player ID, choose the first and last seasons, and select **Run analysis**. The default analysis uses Justin Verlander's 2023–2024 seasons. Pick a count, then a pitch to see its observed outcomes and next counts. Expand **Projected plate-appearance outcomes** to compare the three policies and the selected pitch. Use **Model view** to switch between the pooled range and individual seasons.

- **Analytics** shows pitch choices, next-pitch outcomes, plate-appearance projections, and the season comparison. Its **Markov chain** subsection shows the model as a directed graph. Choose the observed mix, greedy policy, full-PA policy, or one pitch type. Select a count for its outgoing probabilities and sample sizes. Turn on **Show all ending paths** to reveal every observed or modeled path to a plate-appearance ending for the chosen transition rule.
- **How It Works** combines the methodology and mathematics. It documents data collection, cleaning, model assumptions, and policy eligibility, then explains the estimates and Bellman recurrence and works through Verlander's 1–2 changeup.

The landing-page photograph is by [Iban Lopez Luna on Pexels](https://www.pexels.com/photo/dynamic-baseball-pitcher-in-action-at-tokyo-game-36780539/) and is used under the [Pexels License](https://www.pexels.com/license/).

The local server stays open until you stop it with `Ctrl+C`. The first download for a pitcher and season requires internet access. Previously generated model JSON can open without fetching new data.

The dashboard listens on the loopback interface for local use. It uses public MLB endpoints and requires no API key.

```sh
python3 display.py --model data/models/434378/2023-2024-min10.json
```

## Deploy on Vercel

The repository includes a FastAPI entrypoint in `app.py` and Vercel configuration.
Import `matttan2/pitch-sequencing-lab` into Vercel, select the **Hobby** plan, use
the repository root, and keep the detected **FastAPI** framework. No environment
variables, API keys, or database are required. The build command is already
configured in `vercel.json`; `build.py` copies `web/` into `public/` for the CDN. Set `main`
as the production branch so future pushes deploy automatically.

Vercel serves the existing frontend as static assets and runs `/api` routes in a
Python function. The default Verlander 2023–2024 analysis is bundled in `samples/`.
Other analyses fetch MLB data on demand, support up to five seasons per request,
and use temporary storage that is removed after processing. Completed results
are cached in memory for up to six hours on a warm instance; they are not saved
permanently. Accounts and saved analyses can later use an external database.

To run the hosted entrypoint locally, use Python 3.12:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8765
```

Run all checks with `.venv/bin/python -m unittest discover -s tests`.
The original `python3 display.py` and command-line pipeline still work with the
Python standard library. Their season ranges are not limited by the hosted API.

## Run the pipeline from the command line

```sh
python3 pipeline.py 'Justin Verlander' 2023 2024
python3 pipeline.py 660271 2022 2024
```

Pass one year for a single-season run. Use `--min-samples 5` to change policy eligibility or `--refresh` to fetch fresh CSVs. Use `--data-dir PATH` to keep generated files in another location.

| Stage | Script | Output |
| --- | --- | --- |
| Pull | `pull_data.py` | Validated CSV per pitcher and season in `data/raw/` |
| Clean | `clean_data.py` | Ordered pitches and per-season exclusion counts in `data/clean/` |
| Model | `run_model.py` | Pooled and individual-season results in `data/models/` |
| Display | `display.py` | Local browser dashboard with a JSON download |

Each stage can also run independently.

```sh
python3 pull_data.py 434378 2023 2024
python3 clean_data.py --pitcher 434378 --name 'Justin Verlander' \
  --output data/clean/434378/2023-2024.json data/raw/434378/{2023,2024}.csv
python3 run_model.py data/clean/434378/2023-2024.json \
  --output data/models/434378/2023-2024-min10.json
python3 display.py --model data/models/434378/2023-2024-min10.json
```

## Data coverage and model

- Baseball Savant provides MLB regular-season pitch rows beginning in 2008. Year-by-year data availability and pitch classification coverage vary. A season with zero modeled pitches is shown explicitly. The MLB player lookup supports names and IDs, including two-way players.
- Cleaning uses the pre-pitch count, pitch type, description, and plate-appearance event. The game, plate-appearance, and pitch keys preserve pitch order. Automatic calls, unclassified pitches, duplicates, and unmapped results are recorded in the exclusions. A two-strike ordinary foul stays at the same count. A caught foul tip or foul bunt can end the plate appearance on a third strike.
- Each count-and-pitch probability is the observed frequency among usable rows. The pooled model combines pitches before calculating frequencies. Policies compare the observed pitch mix, the highest immediate expected reward, and the maximum expected reward through the end of the plate appearance. The last two default to a minimum of ten observed pitches for an action at a count. The full-appearance model sums foul self-loops analytically and ends at terminal outcomes. Sparse counts can make some projections unavailable.
- Default rewards are −1 for a ball, +1 for a strike, +5 for an out or strikeout, −5 for a hit, and −3 for a walk or hit by pitch. An ordinary foul gets +1 before two strikes and 0 with two strikes. Reaching on error, fielder's choice without a recorded out in the event code, and interference are grouped as other endings with zero reward. This keeps the report's main reward weights while giving those events an explicit ending.
- Policy results describe the fitted historical model. A new pitch choice in a real game can have different outcomes because the model conditions on count and pitch type and uses observed decisions to estimate transitions.

See the [Baseball Savant search](https://baseballsavant.mlb.com/statcast_search), [CSV fields](https://baseballsavant.mlb.com/csv-docs), and [MLB explanation of the foul-tip rule](https://www.mlb.com/glossary/rules/foul-tip).

## Reproduction checks

The current regular-season export for Verlander's 2023 season yields 2,602 modeled pitches after excluding three automatic calls. At 1–2, nine of 23 changeups produced a strikeout or an out in play, matching the original 39.13% rate. At 3–2, two changeups produced one out and one foul, for an immediate reward of 2.50 with the documented weights. The result is marked low sample at the default policy threshold.

Run the model, cleaning, local-server, and hosted-API checks with `.venv/bin/python -m unittest discover -s tests` after installing the development requirements above.
