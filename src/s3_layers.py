"""Step 3 — distance layers from OpenStreetMap on the GEE grid, and the combined feature stack.

Input : data/layers/Izmit_RS_Stack.tif (GEE), data/osm/*.geojson and study_area_boundary.geojson (step 2)
Output: data/layers/features.tif — 18 bands (11 remote-sensing + 7 OSM distances, metres); band in_aoi = 1
        inside the İzmit boundary. The web application reads this file to compute every feature at any
        location, offline.
"""
from __future__ import annotations

import json

import numpy as np
import rasterio
from scipy.spatial import cKDTree

from common import C, NODATA, OSM_LAYERS, RS_BANDS, STACK_BANDS, to_proj

OSM_FILES = {"dist_center": "centers", "dist_road": "roads", "dist_transit": "transit",
             "dist_school": "schools", "dist_hospital": "hospitals", "dist_park": "parks", "dist_coast": "coast"}
STEP = 25.0     # metres between points along a line


def layer_points(name: str) -> np.ndarray:
    gj = json.loads((C.OSM_DIR / f"{name}.geojson").read_text(encoding="utf-8"))
    pts = []
    for f in gj["features"]:
        g = f["geometry"]
        if g["type"] == "Point":
            x, y = to_proj([g["coordinates"][0]], [g["coordinates"][1]])
            pts.append(np.c_[x, y])
        elif g["type"] == "LineString" and len(g["coordinates"]) > 1:
            lon, lat = np.array(g["coordinates"]).T
            x, y = to_proj(lon, lat)
            seg = np.hypot(np.diff(x), np.diff(y))
            d = np.r_[0, np.cumsum(seg)]
            t = np.arange(0, d[-1] + STEP, STEP)
            pts.append(np.c_[np.interp(t, d, x), np.interp(t, d, y)])
    if not pts:
        raise SystemExit(f"data/osm/{name}.geojson has no features: run src/s2_osm_download.py again.")
    return np.vstack(pts)


def distance_to(points: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    d, _ = cKDTree(points).query(np.c_[x.ravel(), y.ravel()], workers=-1)
    return d.reshape(x.shape).astype("float32")


def main():
    print("Step 3 — feature stack")
    if not C.RS_STACK.exists():
        raise SystemExit(f"Missing {C.RS_STACK}: export it with gee/izmit_arsa_features_gee.js")
    with rasterio.open(C.RS_STACK) as src:
        rs = src.read().astype("float32")
        prof = src.profile
        transform, h, w = src.transform, src.height, src.width
    if rs.shape[0] == len(RS_BANDS) - 1:          # GEE export without dist_water: compute it here
        from scipy.ndimage import distance_transform_edt
        lc = rs[RS_BANDS.index("landcover")]
        water = np.round(lc) == 80                   # ESA WorldCover: permanent water (sea, lakes, reservoirs)
        dw = (distance_transform_edt(~water) * abs(transform.a)).astype("float32")
        rs = np.insert(rs, RS_BANDS.index("dist_water"), dw, axis=0)
        print(f"  dist_water computed from the landcover band ({int(water.sum()):,} water cells)")
    if rs.shape[0] != len(RS_BANDS):
        raise SystemExit(f"{C.RS_STACK.name} has {rs.shape[0]} bands, expected {len(RS_BANDS) - 1} or {len(RS_BANDS)}: {RS_BANDS}")
    if C.BOUNDARY.exists():                      # in_aoi from the district boundary (OSM)
        import geopandas as gpd
        from rasterio.features import rasterize
        b = gpd.read_file(C.BOUNDARY).to_crs(prof["crs"])
        rs[RS_BANDS.index("in_aoi")] = rasterize([(g, 1) for g in b.geometry], out_shape=(h, w),
                                                 transform=transform, fill=0).astype("float32")
        print(f"  study area mask from {C.BOUNDARY.name}: {int(rs[RS_BANDS.index('in_aoi')].sum()):,} cells")
    rows, cols = np.indices((h, w))
    x, y = transform * (cols + 0.5, rows + 0.5)
    layers = []
    for band in OSM_LAYERS:
        pts = layer_points(OSM_FILES[band])
        layers.append(distance_to(pts, x, y))
        print(f"  {band:14s} {len(pts):7d} points  median {np.median(layers[-1]):8.0f} m")
    stack = np.concatenate([rs, np.stack(layers)])
    stack[~np.isfinite(stack)] = NODATA
    prof.update(count=len(STACK_BANDS), dtype="float32", nodata=NODATA, compress="deflate", predictor=3,
                tiled=True, blockxsize=256, blockysize=256, BIGTIFF="IF_SAFER")
    with rasterio.open(C.FEATURE_STACK, "w", **prof) as dst:
        dst.write(stack.astype("float32"))
        for i, b in enumerate(STACK_BANDS, start=1):
            dst.set_band_description(i, b)
    mb = C.FEATURE_STACK.stat().st_size / 1e6
    print(f"  → {C.FEATURE_STACK.relative_to(C.ROOT)} ({w}×{h} cells, {mb:.1f} MB)")


if __name__ == "__main__":
    main()
