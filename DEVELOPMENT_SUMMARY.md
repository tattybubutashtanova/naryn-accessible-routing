# Development Summary: Naryn Accessible, prototype v0.2
Tattybubu Tashtanova, COMP4811 FYP I, Assignment 5. Demonstrated version: see the commit in the repository link submitted on Moodle.

## 1. What works (implemented and tested)
- **Data pipeline:** downloads Naryn street data from OpenStreetMap (Overpass), saves it, builds a graph of nodes and street segments with length, surface, incline, steps, crossing and kerb attributes. Real data: 545 nodes, 624 edges (about 34 km of streets).
- **Cost model v0.1** (three profiles). Wheelchair hard blocks: steps, raised kerbs, `wheelchair=no`, slope above 8.33%. Soft penalties: slope 5-8.33%, rough surfaces, unknown kerbs. Walking aid: lower penalties. Standard: length only.
- **Routing:** Dijkstra and A* implemented by hand with a binary heap. The haversine heuristic is admissible because every edge cost is at least its length. The code asserts that both algorithms return the same cost.
- **Evaluation:** 30 random trips x 3 profiles; reports routes found, shortest routes unusable for the profile, extra distance, nodes examined.
- **Survey import (`survey.py`):** reads a CSV, snaps points to the nearest street segment (25 m limit), updates attributes, reports unmatched rows, and records whether each row is FIELD or SIMULATED.
- **Pilot-area crop:** function exists and is tested; the bounding box is not set yet (needs the survey area).
- **Web demo:** route planning with comparison of shortest and accessible route, advisory when no barrier-free route exists, street inspection with per-profile costs, manual barrier editing (simulated), 30-trip benchmark in the browser.
- **Automated tests:** 49 unit tests (geometry, cost model, graph building, Dijkstra = A*, no-route cases, simulation, crop, survey import, web layer). All pass.

## 2. What is simulated or not real
- The "stress test" marks a random 10% of segments as steps. This is a test of the algorithm, not a description of Naryn.
- `sample_survey_SIMULATED.csv` contains 12 invented measurements; all rows have `source=SIMULATED`.
- Barriers added by clicking in the web demo are simulated.
- Earlier simulated result (10% steps): the shortest route was unusable for a wheelchair in 26 of 30 trips, a route was found in 14 of 30, and the extra distance was +19.1% on those; A* examined 3-5 times fewer nodes than Dijkstra. These numbers describe the random simulation only.
- The unit tests use a synthetic grid, not Naryn.

## 3. Not done yet (outstanding work)
- **Field survey (milestone M2, planned for 12 Dec) is not done.** No real slopes, kerb heights, steps or surfaces have been measured. It is the first task of FYP II (pilot of 10 elements, then about 70).
- Pilot-area bounding box not fixed; no independent ground truth for validation.
- Cost parameters come from ADA/PROWAG limits and literature, not yet checked against local evidence or the project owner's users.
- No comparison with existing accessible routing systems yet.
- No user validation with wheelchair users (planned M5).
- Final web application (Django + SQLite + Leaflet, M6) not started; the current demo is a local Python server.

## 4. Limitations
- OpenStreetMap coverage: about 2% of segments have a surface tag, none have slope, steps, crossings or kerb data. Without survey data, wheelchair and standard routes are almost the same.
- Weights are not validated. A short route that is "accessible" in the model is not guaranteed to be safe in reality.
- The graph covers about 34 km of streets, bigger than the intended pilot area (about 4 km).
- The demo runs locally only and needs internet for map tiles.

## 5. Testing undertaken
- 49 automated tests (`python -m unittest`), all passing.
- Dijkstra and A* cross-check: equal cost on 40 random pairs for each profile, and inside the benchmark.
- Manual testing of the web demo in a browser: route planning, errors (click far from a street, same start/end), editing and reload of saved edits, benchmark, and the survey import report.
- Run on real OpenStreetMap data of Naryn (earlier version, with the web demo on my laptop).
- No testing with real users yet.

## 6. Plan for FYP II (COMP4812)
1. Weeks 1-2: field survey pilot (10 elements) with a digital angle gauge and tape; check the measuring method with the project owner; then the full survey (about 70 elements). Replace SIMULATED data with FIELD data.
2. Calibrate and justify cost parameters against local evidence; keep the hard limits from ADA/PROWAG.
3. Evaluate with the survey as independent ground truth (milestone M4, 2 April 2027); compare with existing accessible routing tools.
4. User validation with wheelchair users through the project owner (M5, 23 April).
5. Build the web application (M6, 14 May) and final report (M7, 22 May).
Risks: survey delay (mitigation: start in the first week of FYP II); small sample size (mitigation: state it clearly).

## 7. Critical reflection
The most important lesson: an attractive map is not evidence. The routing code works, but its value depends on real accessibility data, which I do not have yet. The late survey is my main delay and I should have started it earlier. I also depended heavily on AI assistance for writing code; because of that I made the code small, added tests, and practised explaining every main function (`edge_cost`, `search`, `apply_survey`) myself.
