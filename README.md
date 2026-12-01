# Naryn Accessible: routing prototype

Final year project (COMP4811, UCA Naryn): accessibility-aware pedestrian route planning for people with limited mobility.
Author: Tattybubu Tashtanova. Academic supervisor: Dr Gulshat Mukhametzhanova.

## What this prototype does (v0.1)
1. Downloads the street network of central Naryn from OpenStreetMap.
2. Builds a weighted graph (nodes = points, edges = street segments).
3. Reports how much accessibility data OpenStreetMap contains (surface, slope, steps, crossings, kerbs).
4. Implements Dijkstra and A* by hand and checks that they give the same route cost.
5. Applies a first cost model for three profiles: wheelchair, walking aid, standard pedestrian.
   - Hard barriers remove a segment (stairs, raised kerb at a crossing, slope above 8.33% for wheelchair).
   - Soft costs add effective metres (surface, slope 5% to 8.33%, unknown crossing).
6. Runs 30 random origin-destination pairs for each profile and saves `results.csv`, `summary.txt` and `result_map.png`.
7. Optional stress test with SIMULATED barriers: `python naryn_routing_prototype.py --simulate 0.1`

## Run
    pip install requests networkx matplotlib
    python naryn_routing_prototype.py
    python naryn_routing_prototype.py --simulate 0.1

## Current findings
- OpenStreetMap has surface tags for only 2% of segments in the area, and no slope, stairs, crossing or kerb data.
  Real accessibility data must be collected by a field survey (next step).
- A* examines about 3 to 5 times fewer nodes than Dijkstra with the same route cost.
- Simulated barriers (random 10% of segments as stairs) are a stress test, not real data.

## Status
Work in progress. Cost-model values are starting points, to be calibrated and checked against ADA/PROWAG limits and the Project Owner's feedback.

## Data licence
Map data: (c) OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
