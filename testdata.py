"""
testdata.py - a tiny SYNTHETIC street grid in the same JSON format as OpenStreetMap (Overpass).
Used only by the automated tests (and for trying the code offline). It is NOT real Naryn data.
"""
import json

def make_osm_grid(n=6, lat0=41.427, lon0=75.985, dlat=0.001, dlon=0.0012, special=None, node_tags=None):
    """n x n grid of points. Every neighbouring pair is its own way (street piece).
    special   : {(node_id_a, node_id_b): tags_dict}  overrides the default tags of one piece
    node_tags : {node_id: tags_dict}                 e.g. {7: {"kerb": "raised"}}
    Node ids are 1..n*n, row by row: id = row * n + col + 1."""
    special, node_tags = special or {}, node_tags or {}
    elements = []
    for r in range(n):
        for c in range(n):
            nid = r * n + c + 1
            elements.append({"type": "node", "id": nid, "lat": lat0 + r * dlat, "lon": lon0 + c * dlon,
                             "tags": node_tags.get(nid, {})})
    wid = 1000
    for r in range(n):
        for c in range(n):
            a = r * n + c + 1
            for b in ([a + 1] if c < n - 1 else []) + ([a + n] if r < n - 1 else []):
                tags = special.get((a, b)) or special.get((b, a)) or {"highway": "footway", "surface": "asphalt"}
                elements.append({"type": "way", "id": wid, "nodes": [a, b], "tags": tags}); wid += 1
    return {"elements": elements}

def write_grid(path, **kw):
    json.dump(make_osm_grid(**kw), open(path, "w", encoding="utf-8"))
    return path
