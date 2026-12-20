"""
make_sample_survey.py - writes a SAMPLE survey file with SIMULATED rows (source = SIMULATED).
It shows the format that the real field survey will use. These are NOT real measurements.

Run:  python make_sample_survey.py            (uses naryn_osm.json, writes sample_survey_SIMULATED.csv)
"""
import csv, random, sys
import naryn_routing_prototype as P

def main(data_file="naryn_osm.json", out="sample_survey_SIMULATED.csv", n=12, seed=11):
    G = P.largest_component(P.build_graph(P.load_data(data_file)))
    rnd = random.Random(seed)
    edges = rnd.sample(list(G.edges()), n)
    kinds = [("steps", "yes")] * 3 + [("slope_pct", v) for v in (3.5, 6.2, 9.1, 11.0)] + \
            [("kerb_height_cm", v) for v in (0.5, 4, 6)] + [("surface", "gravel")] * 2
    rows = []
    for i, ((u, v), (t, val)) in enumerate(zip(edges, kinds), start=1):
        a, b = G.nodes[u]["pos"], G.nodes[v]["pos"]
        rows.append(dict(id=f"S{i:02d}", lat=round((a[0] + b[0]) / 2, 6), lon=round((a[1] + b[1]) / 2, 6),
                         type=t, value=val, source="SIMULATED", note="test data, not measured"))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "lat", "lon", "type", "value", "source", "note"])
        w.writeheader(); w.writerows(rows)
    print(f"Wrote {len(rows)} SIMULATED rows to {out}")

if __name__ == "__main__":
    main(*sys.argv[1:2]) if len(sys.argv) > 1 else main()
