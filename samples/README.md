# Bundled default analysis

`verlander-2023-2024-min10.json` is the model generated from Justin Verlander's
2023 and 2024 regular-season Baseball Savant pitches, using a policy minimum of
10 observations per pitch type and count. It contains aggregate model results
and data-coverage information, with no raw pitch CSVs.

Regenerate it with:

```sh
python3 pipeline.py 434378 2023 2024
cp data/models/434378/2023-2024-min10.json samples/verlander-2023-2024-min10.json
```

The hosted dashboard loads this file without contacting MLB. Requests for other
pitchers, seasons, or policy minimums run the live pipeline.
