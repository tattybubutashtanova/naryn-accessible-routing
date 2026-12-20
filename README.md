# Naryn Accessible: prototype v0.2 (COMP4811 FYP I, Assignment 5)

Accessibility-aware pedestrian route planning for people with limited mobility in Naryn, Kyrgyzstan.
Author: Tattybubu Tashtanova (UCA student no. 1000002643). Supervisor: Dr Gulshat Mukhametzhanova. Project owner: Kaken Egimbaeva.

**What it is:** a command-line routing engine plus a small web demo. It downloads the street network from OpenStreetMap,
builds a weighted graph, and finds routes with Dijkstra and A* (both written by hand, no routing library) using a cost
model for three profiles: wheelchair, walking aid, standard pedestrian.

**Important honesty note.** OpenStreetMap has almost no accessibility data for Naryn (about 2% surface tags, no slopes, no
steps, no kerbs). The field survey is **not done yet** (it is the first task of FYP II). Every barrier shown in the
"stress test" and "custom" modes is **SIMULATED test data**, not a measurement. See `DEVELOPMENT_SUMMARY.md`.

## Files
| File | Purpose |
|---|---|
| `naryn_routing_prototype.py` | Data download, graph, cost model, Dijkstra/A*, evaluation, maps (command line) |
| `survey.py` | Imports a field-survey CSV and attaches the measurements to the nearest street segment |
| `web_demo.py`, `web_demo.html` | Web demo: plan route, inspect/edit streets, 30-trip benchmark |
| `make_sample_survey.py` | Creates `sample_survey_SIMULATED.csv` (12 invented measurements, for testing only) |
| `testdata.py` | Builds a small synthetic OSM-like grid for the tests |
| `test_prototype.py`, `test_web.py` | 49 automated tests |
| `naryn_osm.json` | Saved OpenStreetMap data (created on first run) |

## Install
Python 3.9+ is needed.
```
pip install -r requirements.txt
```

## Run
```
python naryn_routing_prototype.py                       # real OSM data, 30 random trips x 3 profiles
python naryn_routing_prototype.py --simulate 0.1        # SIMULATED stress test: 10% of segments become steps
python make_sample_survey.py                            # makes sample_survey_SIMULATED.csv
python naryn_routing_prototype.py --survey sample_survey_SIMULATED.csv
python naryn_routing_prototype.py --pilot               # crop to the pilot area (needs PILOT_BBOX set in the script)
python web_demo.py                                      # web demo at http://localhost:8000
python web_demo.py --survey sample_survey_SIMULATED.csv
```
The first run downloads data from the Overpass API (internet needed); after that `naryn_osm.json` is reused.
The web demo draws map tiles from OpenStreetMap, so it also needs internet.

## Tests
```
python -m unittest
```
Expected: `Ran 49 tests ... OK`. The tests use a synthetic grid, so no internet is needed.

## Survey CSV format
Columns: `id, lat, lon, type, value, source, note`. `type` is one of `steps` (yes/no), `slope_pct` (number),
`kerb_height_cm` (number, above 1.3 cm counts as a raised kerb), `surface` (text), `wheelchair` (yes/no/limited).
`source` must be `FIELD` (really measured) or `SIMULATED`. Points further than 25 m from a street are reported as unmatched.

## Web demo
1. Pick a graph: Real, Stress test (simulated), or Custom (survey file + your edits, simulated).
2. "Plan a route": click start and end. Blue = shortest route, green dashed = accessible route. If no barrier-free route exists, an orange advisory is shown and labelled as such.
3. "Inspect / edit streets": click a street piece to see its attributes and its cost for each profile. In Custom mode each click cycles the barrier (none, steps, steep, slope, rough, kerb). Edits are saved to `custom_barriers_SIMULATED.csv`.
4. "Run 30-trip benchmark": shortest-route failures, extra distance, and Dijkstra vs A* node counts and time.

## Configuration
Constants at the top of `naryn_routing_prototype.py`: `SLOPE_LIMIT` (8.33%), `SLOPE_FLAT` (5%), `SURFACE` multipliers, `N_PAIRS`, `SEED`, `PILOT_BBOX`.
No passwords or API keys are used anywhere.

## Data
Map data: (c) OpenStreetMap contributors, ODbL.
