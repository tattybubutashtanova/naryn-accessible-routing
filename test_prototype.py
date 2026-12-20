"""
Automated tests for the routing prototype.  Run:   python -m unittest -v
They use a small SYNTHETIC grid (testdata.py), so they need no internet and no real data.
"""
import unittest, random, csv, os, tempfile
import networkx as nx
import naryn_routing_prototype as P
import survey
from testdata import make_osm_grid

def edge(length=100.0, **kw):
    """An edge attribute dict with the same keys that build_graph creates."""
    e = dict(length=length, highway="footway", surface="asphalt", incline=None, steps=False,
             crossing=False, kerb=None, wheelchair=None, name=None)
    e.update(kw); return e

class TestGeometry(unittest.TestCase):
    def test_haversine_one_degree_of_latitude(self):
        self.assertAlmostEqual(P.haversine((0, 0), (1, 0)) / 1000, 111.19, delta=0.2)   # km
    def test_haversine_zero(self):
        self.assertEqual(P.haversine((41.4, 76.0), (41.4, 76.0)), 0)

class TestParseIncline(unittest.TestCase):
    def test_percent(self):  self.assertEqual(P.parse_incline("7%"), 7.0)
    def test_negative_is_absolute(self): self.assertEqual(P.parse_incline("-5%"), 5.0)
    def test_missing(self):  self.assertIsNone(P.parse_incline(None))
    def test_garbage(self):  self.assertIsNone(P.parse_incline("steep"))
    def test_degrees(self):  self.assertAlmostEqual(P.parse_incline("5°"), 8.75, places=1)

class TestCostModel(unittest.TestCase):
    def test_standard_is_just_length(self):
        self.assertEqual(P.edge_cost(edge(120, steps=True), "standard"), 120)
    def test_wheelchair_blocked_by_steps(self):
        self.assertIsNone(P.edge_cost(edge(steps=True), "wheelchair"))
    def test_walking_aid_steps_cost_extra_not_blocked(self):
        self.assertEqual(P.edge_cost(edge(100, steps=True), "walking_aid"), 100 + P.STEPS_PENALTY_WALKING_AID)
    def test_wheelchair_blocked_by_raised_kerb(self):
        self.assertIsNone(P.edge_cost(edge(crossing=True, kerb="raised"), "wheelchair"))
    def test_wheelchair_blocked_by_steep_slope(self):
        self.assertIsNone(P.edge_cost(edge(incline=9.0), "wheelchair"))
    def test_slope_limit_is_inclusive(self):         # exactly 8.33% is still allowed (limit is "above 8.33%")
        self.assertIsNotNone(P.edge_cost(edge(incline=P.SLOPE_LIMIT), "wheelchair"))
    def test_moderate_slope_multiplier_wheelchair(self):
        self.assertAlmostEqual(P.edge_cost(edge(100, incline=6.0), "wheelchair"), 100 * 1.6)
    def test_moderate_slope_multiplier_walking_aid(self):
        self.assertAlmostEqual(P.edge_cost(edge(100, incline=6.0), "walking_aid"), 100 * 1.3)
    def test_rough_surface_costs_more(self):
        self.assertGreater(P.edge_cost(edge(100, surface="gravel"), "wheelchair"),
                           P.edge_cost(edge(100, surface="asphalt"), "wheelchair"))
    def test_unknown_crossing_penalty(self):
        self.assertEqual(P.edge_cost(edge(100, crossing=True, kerb="unknown"), "wheelchair"), 100 * 1.0 + 40)
    def test_wheelchair_no_tag_blocks(self):
        self.assertIsNone(P.edge_cost(edge(wheelchair="no"), "wheelchair"))

class TestBuildGraph(unittest.TestCase):
    def test_grid_size(self):
        G = P.build_graph(make_osm_grid(n=4))
        self.assertEqual(G.number_of_nodes(), 16); self.assertEqual(G.number_of_edges(), 24)
    def test_steps_way_is_marked(self):
        G = P.build_graph(make_osm_grid(n=3, special={(1, 2): {"highway": "steps"}}))
        self.assertTrue(G[1][2]["steps"]); self.assertFalse(G[2][3]["steps"])
    def test_crossing_kerb_attribute(self):
        G = P.build_graph(make_osm_grid(n=3, special={(1, 2): {"highway": "footway", "footway": "crossing"}},
                                        node_tags={1: {"kerb": "raised"}}))
        self.assertEqual(G[1][2]["kerb"], "raised")
    def test_unknown_kerb_when_no_tags(self):
        G = P.build_graph(make_osm_grid(n=3, special={(1, 2): {"highway": "footway", "footway": "crossing"}}))
        self.assertEqual(G[1][2]["kerb"], "unknown")
    def test_motorway_is_skipped(self):
        G = P.build_graph(make_osm_grid(n=3, special={(1, 2): {"highway": "motorway"}}))
        self.assertFalse(G.has_edge(1, 2))
    def test_edge_length_matches_haversine(self):
        G = P.build_graph(make_osm_grid(n=3))
        self.assertAlmostEqual(G[1][2]["length"], P.haversine(G.nodes[1]["pos"], G.nodes[2]["pos"]), places=3)

class TestSearch(unittest.TestCase):
    def setUp(self):
        self.G = P.build_graph(make_osm_grid(n=6))
    def test_dijkstra_and_astar_agree_on_all_profiles(self):
        rnd = random.Random(3); nodes = list(self.G.nodes)
        for _ in range(40):
            s, t = rnd.sample(nodes, 2)
            for prof in P.PROFILES:
                pd, cd, _ = P.search(self.G, s, t, prof, False); pa, ca, _ = P.search(self.G, s, t, prof, True)
                self.assertAlmostEqual(cd, ca, places=6)
    def test_astar_expands_no_more_than_dijkstra_on_average(self):
        rnd = random.Random(4); nodes = list(self.G.nodes); d = a = 0
        for _ in range(40):
            s, t = rnd.sample(nodes, 2)
            d += P.search(self.G, s, t, "standard", False)[2]; a += P.search(self.G, s, t, "standard", True)[2]
        self.assertLess(a, d)
    def test_straight_route_on_clear_grid(self):
        path, cost, _ = P.search(self.G, 1, 6, "wheelchair", True)       # along the first row
        self.assertEqual(len(path), 6)
    def test_wheelchair_avoids_steps(self):
        G = P.build_graph(make_osm_grid(n=4, special={(2, 3): {"highway": "steps"}}))
        wc, _, _ = P.search(G, 1, 4, "wheelchair", True); std, _, _ = P.search(G, 1, 4, "standard", True)
        self.assertNotIn((2, 3), list(zip(wc, wc[1:])) + list(zip(wc[1:], wc)))
        self.assertGreater(len(wc), len(std))                              # a detour exists
    def test_no_route_returns_none_when_barriers_cut_the_graph(self):
        # 2 x 2 grid: ids 1 2 / 3 4. Steps on both streets that leave point 1 cut it off for a wheelchair.
        G = P.build_graph(make_osm_grid(n=2, special={(1, 2): {"highway": "steps"}, (1, 3): {"highway": "steps"}}))
        path, cost, _ = P.search(G, 1, 4, "wheelchair", True)
        self.assertIsNone(path)
        self.assertIsNotNone(P.search(G, 1, 4, "walking_aid", True)[0])     # walking aid can still use steps
    def test_heuristic_never_overestimates(self):
        """A* is correct only if cost >= straight-line distance. Every edge cost is >= its length."""
        G = P.build_graph(make_osm_grid(n=4, special={(1, 2): {"highway": "footway", "surface": "gravel", "incline": "6%"}}))
        for u, v, e in G.edges(data=True):
            for prof in P.PROFILES:
                c = P.edge_cost(e, prof)
                if c is not None: self.assertGreaterEqual(c, e["length"] - 1e-9)
    def test_path_stats_flags_infeasible_shortest(self):
        G = P.build_graph(make_osm_grid(n=3, special={(1, 2): {"highway": "steps"}}))
        _, cost, steps, feasible = P.path_stats(G, [1, 2], "wheelchair")
        self.assertFalse(feasible); self.assertEqual(steps, 1); self.assertIsNone(cost)

class TestSimulation(unittest.TestCase):
    def test_same_seed_gives_same_barriers(self):
        a = P.simulate_barriers(P.build_graph(make_osm_grid(n=8)), 0.1, seed=5)
        b = P.simulate_barriers(P.build_graph(make_osm_grid(n=8)), 0.1, seed=5)
        self.assertEqual([e["steps"] for *_, e in a.edges(data=True)], [e["steps"] for *_, e in b.edges(data=True)])
    def test_fraction_is_roughly_right(self):
        G = P.simulate_barriers(P.build_graph(make_osm_grid(n=20)), 0.1, seed=1)
        share = sum(e["steps"] for *_, e in G.edges(data=True)) / G.number_of_edges()
        self.assertTrue(0.05 < share < 0.15)
    def test_zero_fraction_changes_nothing(self):
        G = P.simulate_barriers(P.build_graph(make_osm_grid(n=5)), 0.0)
        self.assertFalse(any(e["steps"] for *_, e in G.edges(data=True)))

class TestCrop(unittest.TestCase):
    def test_crop_keeps_only_inside(self):
        G = P.build_graph(make_osm_grid(n=6))
        lat0, lon0 = 41.427, 75.985
        C = P.crop_to_bbox(G, (lat0 - 0.0001, lon0 - 0.0001, lat0 + 0.0021, lon0 + 0.0025))   # 3 rows x 3 cols
        self.assertEqual(C.number_of_nodes(), 9)

class TestSurvey(unittest.TestCase):
    def setUp(self):
        self.G = P.build_graph(make_osm_grid(n=4))
    def mid(self, u, v):
        a, b = self.G.nodes[u]["pos"], self.G.nodes[v]["pos"]
        return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    def test_point_to_segment_distance(self):
        a, b = (41.0, 76.0), (41.0, 76.001)
        self.assertAlmostEqual(survey.point_to_segment_m((41.0, 76.0005), a, b), 0, places=3)
        self.assertAlmostEqual(survey.point_to_segment_m((41.0001, 76.0005), a, b), 11.05, delta=0.2)
    def test_steps_row_blocks_wheelchair(self):
        lat, lon = self.mid(1, 2)
        rep = survey.apply_survey(self.G, [dict(id="t1", lat=lat, lon=lon, type="steps", value="yes", source="SIMULATED")])
        self.assertEqual(rep["applied"], 1); self.assertTrue(self.G[1][2]["steps"])
        self.assertIsNone(P.edge_cost(self.G[1][2], "wheelchair"))
    def test_slope_row_sets_incline(self):
        lat, lon = self.mid(2, 3)
        survey.apply_survey(self.G, [dict(id="t2", lat=lat, lon=lon, type="slope_pct", value=6.5, source="FIELD")])
        self.assertEqual(self.G[2][3]["incline"], 6.5)
    def test_kerb_height_threshold(self):
        lat, lon = self.mid(1, 5)
        survey.apply_survey(self.G, [dict(id="k", lat=lat, lon=lon, type="kerb_height_cm", value=4.0, source="FIELD")])
        self.assertEqual(self.G[1][5]["kerb"], "raised"); self.assertTrue(self.G[1][5]["crossing"])
    def test_far_point_is_unmatched(self):
        rep = survey.apply_survey(self.G, [dict(id="far", lat=41.5, lon=76.5, type="steps", value="yes", source="FIELD")])
        self.assertEqual(rep["applied"], 0); self.assertEqual(rep["unmatched"], ["far"])
    def test_report_counts_simulated_and_field(self):
        l1, o1 = self.mid(1, 2); l2, o2 = self.mid(2, 3)
        rep = survey.apply_survey(self.G, [dict(id="a", lat=l1, lon=o1, type="steps", value="yes", source="SIMULATED"),
                                           dict(id="b", lat=l2, lon=o2, type="surface", value="gravel", source="FIELD")])
        self.assertEqual((rep["simulated_rows"], rep["field_rows"]), (1, 1))
    def test_load_survey_rejects_unknown_type(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as f:
            f.write("id,lat,lon,type,value,source,note\n1,41.4,76.0,banana,1,FIELD,\n"); name = f.name
        try:
            with self.assertRaises(ValueError): survey.load_survey(name)
        finally: os.remove(name)
    def test_load_survey_reads_numbers(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as f:
            f.write("id,lat,lon,type,value,source,note\n1,41.4,76.0,slope_pct,7.5,FIELD,x\n"); name = f.name
        try: self.assertEqual(survey.load_survey(name)[0]["value"], 7.5)
        finally: os.remove(name)

if __name__ == "__main__":
    unittest.main(verbosity=2)
