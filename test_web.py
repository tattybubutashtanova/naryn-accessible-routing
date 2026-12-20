"""Tests of the web layer (web_demo.py) on a small SYNTHETIC grid. Run: python -m unittest"""
import os, tempfile, unittest
import web_demo as W
import testdata

class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(); cls.path = os.path.join(cls.tmp, "grid.json")
        testdata.write_grid(cls.path, n=6)
        W.EDITS_FILE = os.path.join(cls.tmp, "edits.csv")
    def setUp(self):
        if os.path.exists(W.EDITS_FILE): os.remove(W.EDITS_FILE)
        W.init(self.path)
    def test_three_graphs_same_edges(self):
        n = len(W.S["edges"])
        self.assertEqual(len(W.graph_json()["kinds"]["sim"]), n)
        self.assertEqual(len(W.graph_json()["kinds"]["custom"]), n)
    def test_edit_cycle_and_reset(self):
        seen = [W.next_barrier(0)[0] for _ in range(6)]
        self.assertEqual(seen, ["steps", "steep", "slope", "rough", "kerb", "ok"])
        self.assertEqual(W.S["edits"], {})
    def test_steps_edit_blocks_wheelchair(self):
        W.set_barrier(0, "steps")
        self.assertIsNone(W.edge_info("custom", 0)["costs"]["wheelchair"])
        self.assertIsNotNone(W.edge_info("custom", 0)["costs"]["walking_aid"])
        self.assertIsNotNone(W.edge_info("real", 0)["costs"]["wheelchair"])   # real graph untouched
    def test_edits_saved_and_reloaded(self):
        W.set_barrier(2, "steep"); self.assertTrue(os.path.exists(W.EDITS_FILE))
        W.init(self.path); self.assertEqual(W.S["edits"].get(2), "steep")
    def test_plan_ok_and_errors(self):
        G = W.S["graphs"]["real"]
        r = W.plan(G, (41.427, 75.985), (41.431, 75.991), "wheelchair")
        self.assertEqual(r["kind"], "accessible")
        self.assertIn("error", W.plan(G, (10, 10), (41.431, 75.991), "wheelchair"))   # far from streets
        self.assertIn("error", W.plan(G, (41.427, 75.985), (41.427, 75.985), "wheelchair"))
    def test_benchmark_rows(self):
        rows = W.benchmark(W.S["graphs"]["sim"], n=10)
        self.assertEqual([r["profile"] for r in rows], ["wheelchair", "walking_aid", "standard"])
        for r in rows: self.assertLessEqual(r["astar_expanded"], r["dijkstra_expanded"])
if __name__ == "__main__": unittest.main()
