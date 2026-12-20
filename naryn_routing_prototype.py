"""
Naryn Accessible - routing prototype v0.1  (COMP4811, FYP I)
Tattybubu Tashtanova

What this script does
  1. Downloads the real street network of the pilot area from OpenStreetMap (Overpass API).
  2. Builds a weighted graph (nodes = intersections/points, edges = street segments).
  3. Reports how much accessibility data OpenStreetMap really has (surface, slope, steps, curbs).
  4. Implements Dijkstra and A* (written by hand) and checks that they agree.
  5. Applies the v2 cost model for three profiles (wheelchair, walking aid, standard pedestrian):
       - hard barriers remove an edge (steps, raised kerb at a crossing, slope > 8.33% for wheelchair)
       - soft costs add "effective metres" (surface, slope 5-8.33%, unknown crossing)
  6. Runs 30 random origin-destination pairs x 3 profiles and compares with the shortest route.
  7. Saves results.csv, summary.txt and result_map.png.

Run:   pip install requests networkx matplotlib
       python naryn_routing_prototype.py
Options:
       python naryn_routing_prototype.py --file naryn_osm.json     (use a saved/offline data file)
       python naryn_routing_prototype.py --simulate 0.1            (stress test: 10% simulated barriers)
       python naryn_routing_prototype.py --survey survey.csv       (apply field-survey measurements, see survey.py)
       python naryn_routing_prototype.py --pilot                   (crop the graph to PILOT_BBOX)
Edit BBOX below if the map does not cover your pilot area.
NOTE: Slope/surface values missing from OpenStreetMap are NOT guessed: they are counted as
"unknown" and will be filled by my field survey (that is the point of the project).
"""
import sys, os, json, math, heapq, time, random, csv
import requests
import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---------------- settings ----------------
# south, west, north, east  (central Naryn; adjust if needed)
BBOX = (41.4240, 75.9830, 41.4340, 75.9990)
OVERPASS_URLS = ["https://overpass-api.de/api/interpreter",
                 "https://overpass.private.coffee/api/interpreter",
                 "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                 "https://overpass.kumi.systems/api/interpreter"]
HEADERS = {"User-Agent": "NarynAccessible-FYP/0.1 (UCA student final year project)",
           "Accept": "*/*"}
# Pilot area for the field survey: (south, west, north, east). None = use the whole downloaded map.
# Used with the --pilot option. Bounded by Orozbakova (N), Sovetskaya (S), Shuler (W), Chanacheva (E).
PILOT_BBOX = None
CACHE = "naryn_osm.json"
N_PAIRS = 30
SEED = 1
MIN_PAIR_DISTANCE_M = 250
SLOPE_LIMIT = 8.33      # % (ADA/PROWAG), hard limit for wheelchair
SLOPE_FLAT = 5.0        # % flat/moderate border

SKIP_HIGHWAY = {"motorway", "motorway_link", "trunk", "trunk_link", "raceway",
                "construction", "proposed", "bus_guideway", "busway"}
# surface -> (wheelchair multiplier, walking-aid multiplier); all >= 1 (keeps A* admissible)
SURFACE = {
    "asphalt": (1.0, 1.0), "concrete": (1.0, 1.0), "paved": (1.0, 1.0),
    "concrete:plates": (1.1, 1.05), "concrete:lanes": (1.1, 1.05),
    "paving_stones": (1.15, 1.1), "sett": (1.8, 1.5), "cobblestone": (1.8, 1.5),
    "compacted": (1.3, 1.15), "fine_gravel": (1.5, 1.2), "gravel": (1.8, 1.4),
    "ground": (2.5, 1.5), "dirt": (2.5, 1.5), "earth": (2.5, 1.5),
    "grass": (3.0, 1.6), "sand": (3.0, 1.8), "unpaved": (2.0, 1.4),
}
UNKNOWN_SURFACE = (1.2, 1.1)     # unknown surface: small conservative penalty
STEPS_PENALTY_WALKING_AID = 150  # effective metres
CROSSING_UNKNOWN = (40, 10)      # (wheelchair, walking aid) kerb status unknown
CROSSING_RAISED_WALKING_AID = 30
PROFILES = ["wheelchair", "walking_aid", "standard"]

# ---------------- geometry ----------------
def haversine(a, b):
    R = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))

# ---------------- data ----------------
def download():
    s, w, n, e = BBOX
    q = f'[out:json][timeout:90];(way["highway"]({s},{w},{n},{e});>;);out body;'
    last = None
    for attempt in range(2):
        for url in OVERPASS_URLS:
            try:
                print("Downloading from", url, "...")
                r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=120)
                r.raise_for_status()
                return r.json()
            except Exception as ex:
                last = ex; print("  failed:", ex)
        print("Waiting 20 s and trying again ...")
        time.sleep(20)
    raise SystemExit(f"Could not download OSM data ({last}). Check internet, then run again.")

def load_data(path=None):
    path = path or CACHE
    if os.path.exists(path):
        print("Using saved data:", path)
        return json.load(open(path, encoding="utf-8"))
    data = download()
    json.dump(data, open(CACHE, "w", encoding="utf-8"))
    print("Saved", CACHE)
    return data

def parse_incline(v):
    """OSM incline -> absolute percent, or None if missing/unusable."""
    if not v: return None
    v = v.strip().lower()
    try:
        if v.endswith("%"): return abs(float(v[:-1]))
        if v.endswith("°"): return abs(math.tan(math.radians(float(v[:-1]))) * 100)
        return abs(float(v))
    except ValueError:
        return None

def build_graph(data):
    nodes = {}
    for el in data["elements"]:
        if el["type"] == "node":
            nodes[el["id"]] = (el["lat"], el["lon"], el.get("tags", {}))
    G = nx.Graph()
    for el in data["elements"]:
        if el["type"] != "way": continue
        t = el.get("tags", {})
        hw = t.get("highway")
        if hw is None or hw in SKIP_HIGHWAY: continue
        if t.get("foot") == "no" or t.get("access") in ("no", "private"): continue
        is_steps = hw == "steps"
        is_cross = (hw == "footway" and t.get("footway") == "crossing") or t.get("footway") == "crossing"
        for u, v in zip(el["nodes"], el["nodes"][1:]):
            if u not in nodes or v not in nodes: continue
            pu, pv = nodes[u], nodes[v]
            L = haversine(pu[:2], pv[:2])
            if L == 0: continue
            kerbs = {pu[2].get("kerb"), pv[2].get("kerb")} - {None}
            if not is_cross: kerb = None
            elif "raised" in kerbs: kerb = "raised"
            elif kerbs and kerbs <= {"lowered", "flush"}: kerb = "ok"
            else: kerb = "unknown"
            attrs = dict(length=L, highway=hw, surface=t.get("surface"),
                         incline=parse_incline(t.get("incline")), steps=is_steps,
                         crossing=is_cross, kerb=kerb, wheelchair=t.get("wheelchair"), name=t.get("name"))
            if G.has_edge(u, v) and G[u][v]["length"] <= L: continue
            G.add_edge(u, v, **attrs)
    for n in G.nodes: G.nodes[n]["pos"] = nodes[n][:2]
    return G

def simulate_barriers(G, frac, seed=7):
    """STRESS TEST (from my evaluation plan): mark a random share of edges as steps.
    These are SIMULATED barriers, not real survey data. Used to show how routes change."""
    rnd = random.Random(seed)
    for u, v, e in G.edges(data=True):
        if rnd.random() < frac:
            e["steps"] = True; e["highway"] = "steps"
    return G

def largest_component(G):
    comp = max(nx.connected_components(G), key=len)
    return G.subgraph(comp).copy()

def crop_to_bbox(G, bbox):
    """Keep only the nodes inside bbox = (south, west, north, east), then the largest connected part.
    Used to cut the 34 km downloaded map down to the pilot area (about 4 km) that I will survey."""
    south, west, north, east = bbox
    keep = [n for n, d in G.nodes(data=True)
            if south <= d["pos"][0] <= north and west <= d["pos"][1] <= east]
    return largest_component(G.subgraph(keep).copy())

def data_report(G):
    E = list(G.edges(data=True)); n = len(E)
    tot = sum(e["length"] for _, _, e in E)
    def cnt(f): return sum(1 for _, _, e in E if f(e))
    lines = [
        f"Nodes: {G.number_of_nodes()}   Edges: {n}   Total street length: {tot/1000:.2f} km",
        f"Edges with surface tag : {cnt(lambda e: e['surface'])} ({100*cnt(lambda e: e['surface'])/n:.0f}%)",
        f"Edges with incline tag : {cnt(lambda e: e['incline'] is not None)} ({100*cnt(lambda e: e['incline'] is not None)/n:.0f}%)",
        f"Steps edges            : {cnt(lambda e: e['steps'])}",
        f"Crossing edges         : {cnt(lambda e: e['crossing'])}",
        f"  with kerb info       : {cnt(lambda e: e['crossing'] and e['kerb'] in ('raised','ok'))}",
        f"Edges with wheelchair tag: {cnt(lambda e: e['wheelchair'])}",
    ]
    return "\n".join(lines)

# ---------------- cost model v0.1 ----------------
def edge_cost(e, profile):
    """Effective metres, or None if the edge is a HARD barrier for this profile."""
    L = e["length"]
    if profile == "standard":
        return L
    wc = profile == "wheelchair"
    # hard constraints
    if wc:
        if e["steps"]: return None
        if e["kerb"] == "raised": return None
        if e["wheelchair"] == "no": return None
        if e["incline"] is not None and e["incline"] > SLOPE_LIMIT: return None
    # soft multipliers
    sm = SURFACE.get(e["surface"], UNKNOWN_SURFACE)[0 if wc else 1]
    slope_m = 1.0
    if e["incline"] is not None:
        if e["incline"] > SLOPE_LIMIT: slope_m = 1.8
        elif e["incline"] > SLOPE_FLAT: slope_m = 1.6 if wc else 1.3
    cost = L * sm * slope_m
    # additive penalties
    if e["steps"]: cost += STEPS_PENALTY_WALKING_AID
    if e["kerb"] == "raised": cost += CROSSING_RAISED_WALKING_AID
    elif e["kerb"] == "unknown": cost += CROSSING_UNKNOWN[0 if wc else 1]
    if wc and e["wheelchair"] == "limited": cost += 60
    return cost

# ---------------- algorithms (hand-written) ----------------
def search(G, s, t, profile, use_astar):
    """Dijkstra (use_astar=False) or A* (True). Returns (path, cost, expanded_nodes)."""
    pos = G.nodes
    goal = pos[t]["pos"]
    h = (lambda n: haversine(pos[n]["pos"], goal)) if use_astar else (lambda n: 0.0)
    best = {s: 0.0}; prev = {}; done = set(); expanded = 0
    pq = [(h(s), 0.0, s)]
    while pq:
        f, g, u = heapq.heappop(pq)
        if u in done: continue
        done.add(u); expanded += 1
        if u == t:
            path = [t]
            while path[-1] != s: path.append(prev[path[-1]])
            return path[::-1], g, expanded
        for v, e in G[u].items():
            c = edge_cost(e, profile)
            if c is None or v in done: continue
            ng = g + c
            if ng < best.get(v, float("inf")):
                best[v] = ng; prev[v] = u
                heapq.heappush(pq, (ng + h(v), ng, v))
    return None, None, expanded

def path_stats(G, path, profile):
    length = 0.0; cost = 0.0; steps = 0; feasible = True
    for u, v in zip(path, path[1:]):
        e = G[u][v]; length += e["length"]; steps += e["steps"]
        c = edge_cost(e, profile)
        if c is None: feasible = False
        else: cost += c
    return length, (cost if feasible else None), steps, feasible

# ---------------- experiment ----------------
def pick_pairs(G, k, seed):
    rnd = random.Random(seed); nodes = list(G.nodes); pairs = []
    while len(pairs) < k:
        a, b = rnd.sample(nodes, 2)
        if haversine(G.nodes[a]["pos"], G.nodes[b]["pos"]) >= MIN_PAIR_DISTANCE_M: pairs.append((a, b))
    return pairs

TAG = ""   # file-name suffix, e.g. "_simulated"
TITLE = "Naryn pilot area (OpenStreetMap): shortest vs accessible route; red = steps"

def run(G, out_dir="."):
    pairs = pick_pairs(G, N_PAIRS, SEED); rows = []
    for i, (s, t) in enumerate(pairs, 1):
        sp, sc, _ = search(G, s, t, "standard", True)     # shortest-path baseline
        for prof in PROFILES:
            t0 = time.perf_counter(); pd_, cd, ed = search(G, s, t, prof, False); td = time.perf_counter() - t0
            t0 = time.perf_counter(); pa, ca, ea = search(G, s, t, prof, True);  ta = time.perf_counter() - t0
            if pd_ is not None: assert abs(cd - ca) < 1e-6, "Dijkstra and A* disagree!"
            r = dict(pair=i, profile=prof, found=pd_ is not None, dij_expanded=ed, astar_expanded=ea,
                     dij_ms=round(td*1000, 2), astar_ms=round(ta*1000, 2))
            sl, scost, ssteps, sfeas = path_stats(G, sp, prof)
            r.update(shortest_m=round(sl), shortest_feasible=sfeas, shortest_steps=ssteps)
            if pd_ is not None:
                l, c, st, _ = path_stats(G, pd_, prof)
                r.update(route_m=round(l), route_cost=round(c), route_steps=st,
                         extra_pct=round(100*(l - sl)/sl, 1))
            rows.append(r)
    keys = ["pair","profile","found","shortest_m","shortest_feasible","shortest_steps","route_m","route_cost",
            "route_steps","extra_pct","dij_expanded","astar_expanded","dij_ms","astar_ms"]
    with open(os.path.join(out_dir, f"results{TAG}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
        for r in rows: w.writerow({k: r.get(k, "") for k in keys})
    return pairs, rows

def summarize(rows):
    L = []
    for prof in PROFILES:
        R = [r for r in rows if r["profile"] == prof]; F = [r for r in R if r["found"]]
        inf = sum(1 for r in R if not r["shortest_feasible"])
        extra = [r["extra_pct"] for r in F if r["extra_pct"] != ""]
        de = sum(r["dij_expanded"] for r in F) / max(len(F), 1)
        ae = sum(r["astar_expanded"] for r in F) / max(len(F), 1)
        L.append(f"[{prof}] route found: {len(F)}/{len(R)} | shortest route NOT usable: {inf}/{len(R)} | "
                 f"mean extra distance: {sum(extra)/max(len(extra),1):.1f}% | "
                 f"nodes expanded Dijkstra {de:.0f} vs A* {ae:.0f}")
    return "\n".join(L)

def draw(G, pairs, out_dir="."):
    pos = {n: (G.nodes[n]["pos"][1], G.nodes[n]["pos"][0]) for n in G}
    fig, ax = plt.subplots(figsize=(10, 7))
    for u, v, e in G.edges(data=True):
        col = "red" if e["steps"] else "#bbbbbb"
        ax.plot([pos[u][0], pos[v][0]], [pos[u][1], pos[v][1]], color=col, lw=1.2 if e["steps"] else 0.8)
    chosen = None
    for s, t in pairs:                                   # first pair where profiles differ
        a, _, _ = search(G, s, t, "standard", True); b, _, _ = search(G, s, t, "wheelchair", True)
        if a and b and a != b: chosen = (s, t, a, b); break
    if chosen is None:
        s, t = pairs[0]; a, _, _ = search(G, s, t, "standard", True); b, _, _ = search(G, s, t, "wheelchair", True)
        chosen = (s, t, a, b)
    s, t, a, b = chosen
    ax.plot([pos[n][0] for n in a], [pos[n][1] for n in a], color="tab:blue", lw=3, label="shortest route")
    if b: ax.plot([pos[n][0] for n in b], [pos[n][1] for n in b], color="tab:green", lw=3, ls="--", label="wheelchair route")
    ax.scatter(*pos[s], c="black", s=60, zorder=5, label="start"); ax.scatter(*pos[t], c="gold", s=80, edgecolors="black", zorder=5, label="end")
    ax.set_title(TITLE)
    ax.set_aspect(1 / math.cos(math.radians(BBOX[0]))); ax.legend(loc="best"); ax.set_xlabel("longitude"); ax.set_ylabel("latitude")
    fig.tight_layout(); fig.savefig(os.path.join(out_dir, f"result_map{TAG}.png"), dpi=150)

def main():
    path = sys.argv[sys.argv.index("--file") + 1] if "--file" in sys.argv else None
    data = load_data(path)
    global TAG, TITLE
    G = build_graph(data)
    if "--survey" in sys.argv:                      # field-survey measurements from a CSV file
        import survey
        rows = survey.load_survey(sys.argv[sys.argv.index("--survey") + 1])
        print("SURVEY IMPORT:", survey.apply_survey(G, rows))
        TAG += "_survey"
    if "--simulate" in sys.argv:
        frac = float(sys.argv[sys.argv.index("--simulate") + 1])
        G = simulate_barriers(G, frac)
        TAG += f"_simulated_{int(frac*100)}pct"
        TITLE = f"SIMULATED barriers on {int(frac*100)}% of edges (stress test, not real data); red = steps"
    G = largest_component(G)
    if "--pilot" in sys.argv:
        if PILOT_BBOX is None: raise SystemExit("PILOT_BBOX is not set in the script yet.")
        G = crop_to_bbox(G, PILOT_BBOX); TAG += "_pilot"; TITLE = "PILOT AREA: " + TITLE
    rep = data_report(G); print("\nDATA REPORT\n" + rep)
    pairs, rows = run(G); summ = summarize(rows); print("\nRESULTS (30 pairs x 3 profiles)\n" + summ)
    open(f"summary{TAG}.txt", "w", encoding="utf-8").write(("SIMULATED BARRIERS - STRESS TEST\n" if "--simulate" in sys.argv else "") + "DATA REPORT\n" + rep + "\n\nRESULTS\n" + summ + "\n")
    draw(G, pairs)
    print(f"\nSaved: results{TAG}.csv, summary{TAG}.txt, result_map{TAG}.png")

if __name__ == "__main__":
    main()
