"""
Naryn Accessible - web demo v0.2 (COMP4811, FYP I)  |  Tattybubu Tashtanova
A map in the browser on top of the routing prototype (naryn_routing_prototype.py).

  - Plan a route: click two points on the map, choose a mobility profile, compare shortest vs accessible route.
  - Inspect street pieces: click a piece to see its attributes and the cost for each profile.
  - Edit barriers (custom graph only): click a piece to cycle  none -> steps -> steep slope -> moderate slope
    -> rough surface -> raised kerb.  Edits are SIMULATED test data and are saved to custom_barriers_SIMULATED.csv.
  - Benchmark: runs the 30-trip test (3 profiles, Dijkstra and A*) on the selected graph.

Three graphs:   real   = OpenStreetMap data only (almost no accessibility data)
                sim    = random 10% of segments marked as steps (stress test, SIMULATED)
                custom = real data + optional survey CSV (--survey) + your manual edits (SIMULATED)

Run:   python web_demo.py                                  then open http://localhost:8000
       python web_demo.py --survey sample_survey_SIMULATED.csv
       python web_demo.py --pilot                          (crop to PILOT_BBOX of the prototype)
Needs only the packages of the prototype (requests, networkx, matplotlib).
"""
import os, sys, csv, json, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import naryn_routing_prototype as P
import survey

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8000
SNAP_LIMIT_M = 150                 # a click further than this from any street is rejected
EDITS_FILE = os.path.join(HERE, "custom_barriers_SIMULATED.csv")
CYCLE = ["none", "steps", "steep", "slope", "rough", "kerb"]
RESET_KEYS = ["steps", "incline", "surface", "crossing", "kerb"]   # attributes an edit may change
MODES = ("real", "sim", "custom")
S = {}                              # server state, filled by init()

# ---------------- graph state ----------------
def edge_kind(e):
    """Short label of the most important barrier on an edge (used to colour the map)."""
    if e["steps"]: return "steps"
    if e["kerb"] == "raised": return "kerb"
    if e["incline"] is not None and e["incline"] > P.SLOPE_LIMIT: return "steep"
    if e["incline"] is not None and e["incline"] > P.SLOPE_FLAT: return "slope"
    if P.SURFACE.get(e["surface"], P.UNKNOWN_SURFACE)[0] >= 1.5: return "rough"
    return "ok"

def init(data_path, survey_path=None, pilot=False):
    """Build the three graphs. All three share the same streets (same edge order), only attributes differ."""
    data = P.load_data(data_path)
    real = P.largest_component(P.build_graph(data))
    if pilot:
        if P.PILOT_BBOX is None: raise SystemExit("PILOT_BBOX is not set in naryn_routing_prototype.py yet.")
        real = P.crop_to_bbox(real, P.PILOT_BBOX)
    sim = P.simulate_barriers(real.copy(), 0.10)
    custom = real.copy()
    report = None
    if survey_path:
        report = survey.apply_survey(custom, survey.load_survey(survey_path))
    S.clear()
    S.update(graphs={"real": real, "sim": sim, "custom": custom}, edges=list(real.edges()), edits={},
             survey_report=report, survey_path=survey_path)
    S["base"] = {i: {k: custom[u][v][k] for k in RESET_KEYS} for i, (u, v) in enumerate(S["edges"])}
    load_edits()
    return S

def load_edits():
    """Re-apply manual edits saved in an earlier session."""
    if not os.path.exists(EDITS_FILE): return
    with open(EDITS_FILE, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            idx = int(r["idx"])
            if idx < len(S["edges"]) and r["type"] in CYCLE: set_barrier(idx, r["type"], save=False)

def set_barrier(idx, kind, save=True):
    """Put barrier type `kind` on edge number idx of the custom graph (starting again from the base attributes)."""
    u, v = S["edges"][idx]; e = S["graphs"]["custom"][u][v]
    e.update(S["base"][idx])
    if kind == "steps": e["steps"] = True
    elif kind == "steep": e["incline"] = 10.0
    elif kind == "slope": e["incline"] = 6.5
    elif kind == "rough": e["surface"] = "gravel"
    elif kind == "kerb": e["crossing"] = True; e["kerb"] = "raised"
    if kind == "none": S["edits"].pop(idx, None)
    else: S["edits"][idx] = kind
    if save: save_edits()
    return edge_kind(e)

def next_barrier(idx):
    cur = S["edits"].get(idx, "none")
    return set_barrier(idx, CYCLE[(CYCLE.index(cur) + 1) % len(CYCLE)]), S["edits"].get(idx, "none")

def save_edits():
    G = S["graphs"]["custom"]
    with open(EDITS_FILE, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["idx", "lat", "lon", "type", "source"])
        for idx, kind in sorted(S["edits"].items()):
            u, v = S["edges"][idx]; a, b = G.nodes[u]["pos"], G.nodes[v]["pos"]
            w.writerow([idx, round((a[0] + b[0]) / 2, 6), round((a[1] + b[1]) / 2, 6), kind, "SIMULATED"])

# ---------------- queries ----------------
def graph_json():
    G = S["graphs"]["real"]
    geom = [[*G.nodes[u]["pos"], *G.nodes[v]["pos"]] for u, v in S["edges"]]
    kinds = {m: [edge_kind(S["graphs"][m][u][v]) for u, v in S["edges"]] for m in MODES}
    lats = sorted(d["pos"][0] for _, d in G.nodes(data=True)); lons = sorted(d["pos"][1] for _, d in G.nodes(data=True))
    lo, hi = int(len(lats) * 0.04), int(len(lats) * 0.96) - 1       # open on the dense centre, not on far roads
    return {"geom": geom, "kinds": kinds, "bounds": [[lats[lo], lons[lo]], [lats[hi], lons[hi]]],
            "stats": {"nodes": G.number_of_nodes(), "edges": G.number_of_edges()},
            "survey": S["survey_report"], "edits": len(S["edits"])}

def edge_info(mode, idx):
    u, v = S["edges"][idx]; e = S["graphs"][mode][u][v]
    costs = {}
    for prof in P.PROFILES:
        c = P.edge_cost(e, prof)
        costs[prof] = None if c is None else round(c, 1)
    return {"idx": idx, "name": e.get("name"), "length_m": round(e["length"], 1), "highway": e["highway"],
            "surface": e["surface"], "incline": e["incline"], "steps": e["steps"], "crossing": e["crossing"],
            "kerb": e["kerb"], "wheelchair": e["wheelchair"], "survey": e.get("survey", []),
            "kind": edge_kind(e), "costs": costs, "edit": S["edits"].get(idx, "none") if mode == "custom" else None}

def nearest(G, lat, lon):
    best, bd = None, 1e18
    for n, d in G.nodes(data=True):
        dist = P.haversine((lat, lon), d["pos"])
        if dist < bd: best, bd = n, dist
    return best, bd

def coords(G, path): return [list(G.nodes[n]["pos"]) for n in path]

def plan(G, a, b, profile):
    """Shortest route (standard profile) and accessible route for `profile` between points a and b."""
    s, ds = nearest(G, *a); t, dt = nearest(G, *b)
    if ds > SNAP_LIMIT_M or dt > SNAP_LIMIT_M:
        return {"error": f"Please click closer to a street (more than {SNAP_LIMIT_M} m away)."}
    if s == t: return {"error": "Start and end are the same place. Pick two different points."}
    sp, _, _ = P.search(G, s, t, "standard", True)
    if sp is None: return {"error": "No connection between these points in the map."}
    s_len, _, s_steps, s_feas = P.path_stats(G, sp, profile)
    out = {"shortest": {"coords": coords(G, sp), "length_m": round(s_len), "steps": s_steps, "usable": s_feas}}
    if profile == "standard":
        out["route"] = out["shortest"]; out["kind"] = "same"; return out
    rp, cost, expanded = P.search(G, s, t, profile, True)
    if rp is not None:
        r_len, _, r_steps, _ = P.path_stats(G, rp, profile)
        out["route"] = {"coords": coords(G, rp), "length_m": round(r_len), "steps": r_steps, "usable": True,
                        "extra_pct": round(100 * (r_len - s_len) / s_len, 1), "cost": round(cost), "expanded": expanded}
        out["kind"] = "accessible"
    else:
        blocked = sum(1 for u, v in zip(sp, sp[1:]) if P.edge_cost(G[u][v], profile) is None)
        out["route"] = None
        out["advisory"] = {"coords": coords(G, sp), "length_m": round(s_len), "blocked_segments": blocked}
        out["kind"] = "advisory"
    return out

def benchmark(G, n=P.N_PAIRS, seed=P.SEED):
    """The evaluation from my proposal: n random trips x 3 profiles, shortest vs accessible, Dijkstra vs A*."""
    pairs = P.pick_pairs(G, n, seed); rows = []
    for prof in P.PROFILES:
        found = unusable = 0; extra = []; de = ae = 0; td = ta = 0.0
        for s, t in pairs:
            sp, _, _ = P.search(G, s, t, "standard", True)
            sl, _, _, feas = P.path_stats(G, sp, prof); unusable += (not feas)
            t0 = time.perf_counter(); pd_, cd, ed = P.search(G, s, t, prof, False); td += time.perf_counter() - t0
            t0 = time.perf_counter(); pa, ca, ea = P.search(G, s, t, prof, True); ta += time.perf_counter() - t0
            if pd_ is not None:
                assert abs(cd - ca) < 1e-6, "Dijkstra and A* disagree!"
                found += 1; de += ed; ae += ea
                extra.append(100 * (P.path_stats(G, pd_, prof)[0] - sl) / sl)
        k = max(found, 1)
        rows.append({"profile": prof, "trips": len(pairs), "found": found, "shortest_unusable": unusable,
                     "mean_extra_pct": round(sum(extra) / max(len(extra), 1), 1),
                     "dijkstra_expanded": round(de / k), "astar_expanded": round(ae / k),
                     "dijkstra_ms": round(1000 * td / len(pairs), 2), "astar_ms": round(1000 * ta / len(pairs), 2)})
    return rows

# ---------------- web server ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, ctype="application/json", code=200):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def mode(self, q):
        m = q.get("mode", ["real"])[0]
        if m not in MODES: raise ValueError("bad mode")
        return m
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        try:
            if u.path == "/": self.send(open(os.path.join(HERE, "web_demo.html"), encoding="utf-8").read(), "text/html")
            elif u.path == "/graph": self.send(json.dumps(graph_json()))
            elif u.path == "/edge": self.send(json.dumps(edge_info(self.mode(q), int(q["idx"][0]))))
            elif u.path == "/benchmark": self.send(json.dumps(benchmark(S["graphs"][self.mode(q)])))
            elif u.path == "/route":
                prof = q.get("profile", ["wheelchair"])[0]
                if prof not in P.PROFILES: raise ValueError("bad profile")
                a = (float(q["lat1"][0]), float(q["lon1"][0])); b = (float(q["lat2"][0]), float(q["lon2"][0]))
                self.send(json.dumps(plan(S["graphs"][self.mode(q)], a, b, prof)))
            else: self.send("not found", "text/plain", 404)
        except Exception as ex:
            self.send(json.dumps({"error": f"Server error: {ex}"}), code=400)
    def do_POST(self):
        try:
            if urlparse(self.path).path != "/edit": return self.send("not found", "text/plain", 404)
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            idx = int(body["idx"]); kind, edit = next_barrier(idx)
            self.send(json.dumps({"kind": kind, "edit": edit, "info": edge_info("custom", idx)}))
        except Exception as ex:
            self.send(json.dumps({"error": f"Server error: {ex}"}), code=400)

def main():
    survey_path = sys.argv[sys.argv.index("--survey") + 1] if "--survey" in sys.argv else None
    init(os.path.join(HERE, "naryn_osm.json"), survey_path, pilot="--pilot" in sys.argv)
    if S["survey_report"]: print("Survey import:", S["survey_report"])
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H); url = f"http://localhost:{PORT}"
    print("Naryn Accessible web demo running at", url, "  (press Ctrl+C to stop)")
    try: webbrowser.open(url)
    except Exception: pass
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nStopped.")

if __name__ == "__main__":
    main()
