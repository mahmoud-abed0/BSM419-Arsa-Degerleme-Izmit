"""Step 2 — download the OpenStreetMap layers once (Overpass API) into data/osm/*.geojson.

This is the only step that needs the internet, and it runs once while preparing the data.
The web application never calls it: it reads the distance layers already stored in the backend.
OSM data © OpenStreetMap contributors, ODbL 1.0.
"""
from __future__ import annotations

import json
import time
from datetime import date

import requests

from common import C

URLS = ["https://overpass-api.de/api/interpreter",          # public Overpass servers, tried in turn
        "https://overpass.private.coffee/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
LON0, LAT0, LON1, LAT1 = C.BBOX
BB = f"({LAT0},{LON0},{LAT1},{LON1})"

QUERIES = {
    "centers": f'node["place"~"^(city|town)$"]{BB};',
    "roads": f'way["highway"~"^(motorway|trunk|primary|motorway_link|trunk_link)$"]{BB};',
    "transit": (f'node["railway"~"^(station|halt|tram_stop)$"]{BB};'
                f'node["public_transport"="station"]{BB};'
                f'nwr["amenity"~"^(bus_station|ferry_terminal)$"]{BB};'),
    "schools": f'nwr["amenity"="school"]{BB};',
    "hospitals": f'nwr["amenity"="hospital"]{BB};',
    "parks": f'nwr["leisure"="park"]{BB};',
    "coast": f'way["natural"="coastline"]{BB};',
}


def overpass(q: str, lines: bool) -> dict:
    """POST a query; a busy server answers with an HTML page or a 'runtime error' remark, so try others and wait."""
    from urllib.parse import urlparse
    body = f"[out:json][timeout:180];({q});out {'geom' if lines else 'center'};"
    errors = []
    for attempt in range(4):
        for url in URLS:
            host = urlparse(url).netloc
            try:
                r = requests.post(url, data={"data": body}, timeout=300,
                                  headers={"User-Agent": "BSM419-student-project (Karabuk University)"})
            except requests.RequestException as e:
                errors.append(f"{host}: {e.__class__.__name__}")
                continue
            if r.status_code != 200:
                errors.append(f"{host}: HTTP {r.status_code}")
                continue
            try:
                js = r.json()
            except ValueError:
                errors.append(f"{host}: busy ({r.text.strip()[:80]!r})")
                continue
            remark = str(js.get("remark", ""))
            if "elements" in js and "runtime error" not in remark:
                return js
            errors.append(f"{host}: {remark[:80] or 'no elements'}")
        wait = 30 * (attempt + 1)
        print(f"(servers busy, waiting {wait} s) ", end="", flush=True)
        time.sleep(wait)
    raise RuntimeError("Overpass failed: " + " | ".join(errors[-4:]))


def to_geojson(js: dict, as_lines: bool) -> dict:
    feats = []
    for el in js.get("elements", []):
        tags = {k: v for k, v in el.get("tags", {}).items() if k in ("name", "place", "highway", "railway",
                                                                     "amenity", "leisure", "natural", "public_transport")}
        if el["type"] == "node":
            geom = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        elif as_lines and "geometry" in el:
            geom = {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in el["geometry"]]}
        elif "center" in el:
            geom = {"type": "Point", "coordinates": [el["center"]["lon"], el["center"]["lat"]]}
        elif "geometry" in el and el["geometry"]:
            g = el["geometry"]
            geom = {"type": "Point", "coordinates": [sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g)]}
        else:
            continue
        feats.append({"type": "Feature", "geometry": geom, "properties": {"osm_id": f'{el["type"]}/{el["id"]}', **tags}})
    return {"type": "FeatureCollection", "features": feats}


def boundary():
    """İzmit district boundary (admin_level 6) from OSM → data/layers/study_area_boundary.geojson."""
    from shapely.geometry import LineString, Point, mapping
    from shapely.ops import polygonize, unary_union
    q = f'relation["boundary"="administrative"]["admin_level"="6"]["name"~"zmit"]{BB};'
    js = overpass(q, lines=True)
    inland = Point(29.95, 40.80)                      # a point inside İzmit district
    best = None
    for rel in js.get("elements", []):
        ways = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in rel.get("members", [])
                if m.get("type") == "way" and m.get("role", "outer") in ("outer", "") and len(m.get("geometry", [])) > 1]
        if not ways:
            continue
        u = unary_union(ways)                        # nodes the member ways where they meet
        parts = list(u.geoms) if hasattr(u, "geoms") else [u]
        poly = unary_union(list(polygonize(parts)))
        if poly.is_empty:
            continue
        if poly.contains(inland) or best is None:
            best = (rel.get("tags", {}).get("name", "İzmit"), poly)
            if poly.contains(inland):
                break
    if best is None:
        raise RuntimeError("İzmit boundary not found in OpenStreetMap")
    name, poly = best
    C.LAYERS_DIR.mkdir(parents=True, exist_ok=True)
    gj = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(poly),
          "properties": {"name": name, "admin_level": 6, "source": "OpenStreetMap (ODbL 1.0)"}}]}
    C.BOUNDARY.write_text(json.dumps(gj, ensure_ascii=False), encoding="utf-8")
    print(f"  boundary: {name}, {poly.area * 111 * 84:.0f} km² (approx.) → {C.BOUNDARY.name}")


def main():
    """Downloads each layer once; run it again after an error and it continues where it stopped."""
    C.OSM_DIR.mkdir(parents=True, exist_ok=True)
    meta = {"downloaded": str(date.today()), "bbox": C.BBOX, "source": "OpenStreetMap via Overpass API (ODbL 1.0)", "counts": {}}
    failed = []
    for name, q in QUERIES.items():
        f = C.OSM_DIR / f"{name}.geojson"
        if f.exists():
            meta["counts"][name] = len(json.loads(f.read_text(encoding="utf-8"))["features"])
            print(f"  {name} … already downloaded ({meta['counts'][name]})")
            continue
        print(f"  {name} …", end=" ", flush=True)
        try:
            lines = name in ("roads", "coast")
            gj = to_geojson(overpass(q, lines), as_lines=lines)
        except RuntimeError as e:
            print(f"FAILED ({e})")
            failed.append(name)
            continue
        f.write_text(json.dumps(gj), encoding="utf-8")
        meta["counts"][name] = len(gj["features"])
        print(len(gj["features"]))
        time.sleep(5)
    if not C.BOUNDARY.exists():
        try:
            boundary()
        except Exception as e:  # noqa: BLE001
            print(f"  ⚠ İzmit boundary not downloaded ({e})")
            failed.append("boundary")
    (C.OSM_DIR / "osm_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if failed:
        raise SystemExit(f"Not downloaded: {', '.join(failed)}. The OpenStreetMap servers are busy: "
                         f"wait a few minutes and run `python run_all.py` again; finished layers are kept.")

if __name__ == "__main__":
    print("Step 2 — OpenStreetMap layers")
    main()
