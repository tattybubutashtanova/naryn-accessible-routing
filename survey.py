"""
survey.py - import field-survey measurements into the accessibility graph.     COMP4811 FYP I
Tattybubu Tashtanova

Idea: the field survey produces a table (CSV). Every row is one measured element on the street:
a GPS point, what was measured, and the value. This module finds the nearest street segment (edge)
for each row and writes the measurement into that edge, so that the cost model can use it.

CSV columns:  id, lat, lon, type, value, source, note
  type  = steps          value: yes / no
          slope_pct      value: a number, e.g. 7.5            (percent, from the angle gauge)
          kerb_height_cm value: a number, e.g. 4              (at a crossing; > KERB_RAISED_CM = raised kerb)
          surface        value: an OpenStreetMap surface word, e.g. asphalt, gravel, paving_stones
          wheelchair     value: yes / limited / no
  source = FIELD for real measurements, SIMULATED for test data (the sample file is SIMULATED).
"""
import csv, math

KERB_RAISED_CM = 1.3   # starting value (about 1/2 inch, the largest level change allowed by ADA); to be confirmed
MAX_SNAP_M = 25        # a measurement further than this from any street is reported as unmatched
TYPES = {"steps", "slope_pct", "kerb_height_cm", "surface", "wheelchair"}

def point_to_segment_m(p, a, b):
    """Distance in metres from point p to the segment a-b (each is (lat, lon)); flat-earth approximation,
    good enough over a few hundred metres."""
    ky = 110540.0
    kx = 111320.0 * math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * kx, (a[0] - p[0]) * ky      # p is the origin (0, 0)
    bx, by = (b[1] - p[1]) * kx, (b[0] - p[0]) * ky
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
    return math.hypot(ax + t * dx, ay + t * dy)

def nearest_edge(G, p, max_m=MAX_SNAP_M):
    """Return (u, v, distance_m) of the closest edge to point p, or None if none is within max_m."""
    best = None
    for u, v in G.edges():
        d = point_to_segment_m(p, G.nodes[u]["pos"], G.nodes[v]["pos"])
        if best is None or d < best[2]:
            best = (u, v, d)
    return best if best and best[2] <= max_m else None

def load_survey(path):
    """Read and validate the CSV. Returns a list of dicts. Raises ValueError with the line number if a row is bad."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            try:
                r["lat"], r["lon"] = float(r["lat"]), float(r["lon"])
            except (KeyError, ValueError):
                raise ValueError(f"line {n}: lat/lon missing or not a number")
            if r.get("type") not in TYPES:
                raise ValueError(f"line {n}: unknown type {r.get('type')!r} (allowed: {sorted(TYPES)})")
            if r["type"] in ("slope_pct", "kerb_height_cm"):
                try: r["value"] = float(r["value"])
                except (KeyError, ValueError): raise ValueError(f"line {n}: value must be a number")
            rows.append(r)
    return rows

def apply_one(e, r):
    """Write one measurement into the edge attribute dict e (the keys the cost model reads)."""
    t, v = r["type"], r["value"]
    if t == "steps":
        e["steps"] = str(v).strip().lower() in ("yes", "true", "1")
    elif t == "slope_pct":
        e["incline"] = abs(v)
    elif t == "kerb_height_cm":
        e["crossing"] = True
        e["kerb"] = "raised" if v > KERB_RAISED_CM else "ok"
    elif t == "surface":
        e["surface"] = str(v).strip().lower()
    elif t == "wheelchair":
        e["wheelchair"] = str(v).strip().lower()
    e.setdefault("survey", []).append(f"{r.get('source', '?')}:{t}={v}")

def apply_survey(G, rows, max_m=MAX_SNAP_M):
    """Apply all rows to graph G (in place). Returns a small report dict."""
    applied, unmatched, simulated = 0, [], 0
    for r in rows:
        hit = nearest_edge(G, (r["lat"], r["lon"]), max_m)
        if hit is None:
            unmatched.append(r.get("id", "?")); continue
        apply_one(G[hit[0]][hit[1]], r)
        applied += 1
        simulated += str(r.get("source", "")).upper() == "SIMULATED"
    return {"rows": len(rows), "applied": applied, "unmatched": unmatched,
            "simulated_rows": simulated, "field_rows": applied - simulated}
