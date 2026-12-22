"""DEMO DATA ONLY — builds synthetic inputs so the whole pipeline and the web app can be tested
before the real listings and GEE layers exist.

Nothing made here is real: the coastline, layers, OSM features, boundary and listings are invented.
It marks every file it writes as DEMO; the web app then shows a red DEMO banner and src/make_report.py
refuses to build the report. Remove the demo files before the real run (real files are kept):
    python tools/make_demo_data.py --clean
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import C, NODATA, RS_BANDS, to_geo, to_proj  # noqa: E402

rng = np.random.default_rng(7)
# (lon, lat, weight, spread m) — urban centres in and around İzmit
CENTERS = {"İzmit": (29.940, 40.766, 1.0, 3500), "Yenişehir": (29.965, 40.775, 0.7, 1800),
           "Derince": (29.831, 40.756, 0.5, 2500), "Kartepe": (30.025, 40.753, 0.45, 2500),
           "Başiskele": (29.927, 40.715, 0.45, 2500), "Köseköy": (30.010, 40.740, 0.3, 1500),
           "Kabaoğlu": (29.975, 40.830, 0.15, 1500), "Akmeşe": (30.08, 40.92, 0.08, 1500)}
BOUNDARY = [(29.86, 40.772), (29.88, 40.82), (29.90, 40.87), (29.95, 40.92), (30.02, 40.965), (30.09, 40.975),
            (30.16, 40.94), (30.18, 40.87), (30.13, 40.81), (30.06, 40.785), (30.00, 40.775), (29.95, 40.772),
            (29.90, 40.768), (29.86, 40.772)]
GULF_N = [(29.948, 40.766), (29.90, 40.763), (29.83, 40.752), (29.74, 40.762), (29.65, 40.77)]
GULF_S = [(29.65, 40.715), (29.75, 40.705), (29.82, 40.722), (29.90, 40.735), (29.948, 40.752)]
MEMBERS = ["Mahmoud M H Abed", "Ahmad Shadab Nazari", "Faizullah Faizy"]


def poly_contains(poly, lon, lat):
    from matplotlib.path import Path as MPath
    return MPath(poly).contains_points(np.c_[np.ravel(lon), np.ravel(lat)]).reshape(np.shape(lon))


def is_water(lon, lat):
    gulf = poly_contains(GULF_N + GULF_S, lon, lat)
    sapanca = ((lon - 30.24) / 0.085) ** 2 + ((lat - 40.715) / 0.022) ** 2 < 1
    return gulf | sapanca


def urban(lon, lat):
    x, y = to_proj(np.ravel(lon), np.ravel(lat))
    u = np.zeros(x.shape)
    for lo, la, w, s in CENTERS.values():
        cx, cy = to_proj([lo], [la])
        u += w * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * s ** 2))
    return np.clip(u, 0, 1.2).reshape(np.shape(lon))


def make_layers():
    G = C.GRID_M
    lon0, lat0, lon1, lat1 = C.BBOX
    xs, ys = to_proj([lon0, lon1, lon0, lon1], [lat0, lat0, lat1, lat1])
    xmin, xmax = np.floor(min(xs) / G) * G, np.ceil(max(xs) / G) * G
    ymin, ymax = np.floor(min(ys) / G) * G, np.ceil(max(ys) / G) * G
    w, h = int((xmax - xmin) / G), int((ymax - ymin) / G)
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    X, Y = xmin + (cols + 0.5) * G, ymax - (rows + 0.5) * G
    lon, lat = to_geo(X.ravel(), Y.ravel())
    lon, lat = lon.reshape(h, w), lat.reshape(h, w)
    water = is_water(lon, lat)
    U = urban(lon, lat)
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    dwater = distance_transform_edt(~water) * G
    kx, ky = to_proj([30.17], [40.62])
    mountain = 1200 * np.exp(-((X - kx[0]) ** 2 + (Y - ky[0]) ** 2) / (2 * 9000 ** 2))
    elev = 10 + 380 * (1 - np.exp(-dwater / 7000)) + mountain + gaussian_filter(rng.normal(0, 60, (h, w)), 8)
    elev = np.where(water, 0, np.clip(elev, 0, None))
    gy, gx = np.gradient(elev, G)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    noise = lambda s: gaussian_filter(rng.normal(0, s, (h, w)), 4)  # noqa: E731
    ndvi = np.clip(0.72 - 0.55 * U + noise(0.15), -0.1, 0.9)
    ndbi = np.clip(-0.25 + 0.45 * U + noise(0.08), -0.6, 0.5)
    mndwi = np.clip(-0.45 + 0.3 * np.exp(-dwater / 600) + noise(0.05), -0.8, 0.6)
    viirs = np.clip(65 * U ** 1.3 + noise(1.5), 0, None)
    lc = np.where(U > 0.45, 50, np.where(elev > 400, 10, np.where(slope < 6, 40, 30)))
    lc = np.where(water, 80, lc)
    built = np.clip(100 * U ** 1.2 + noise(4), 0, 100)
    change = np.clip(12 * U * (1.1 - U) * 3 + noise(1), -2, 30)
    in_aoi = np.ones((h, w), dtype="float32")       # like GEE: the rectangle; s3 uses the boundary
    stack = np.stack([elev, slope, ndvi, ndbi, mndwi, viirs, lc, built, change, dwater, in_aoi]).astype("float32")
    import rasterio
    from rasterio.transform import from_origin
    C.LAYERS_DIR.mkdir(parents=True, exist_ok=True)
    prof = {"driver": "GTiff", "height": h, "width": w, "count": len(RS_BANDS), "dtype": "float32",
            "crs": C.CRS_PROJ, "transform": from_origin(xmin, ymax, G, G), "nodata": NODATA, "compress": "deflate"}
    with rasterio.open(C.RS_STACK, "w", **prof) as dst:
        dst.write(stack)
        dst.update_tags(DEMO="synthetic data from tools/make_demo_data.py")
        for i, b in enumerate(RS_BANDS, 1):
            dst.set_band_description(i, b)
    print(f"  demo RS stack {w}×{h} cells of {G} m")


def geojson(feats):
    return {"type": "FeatureCollection", "features": feats}


def pt(lo, la, **p):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(lo), float(la)]}, "properties": p}


def line(coords, **p):
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [list(map(float, c)) for c in coords]},
            "properties": p}


def near_centers(n, spread=0.02, inside=False):
    names = list(CENTERS)
    wts = np.array([CENTERS[k][2] for k in names]); wts /= wts.sum()
    out = []
    while len(out) < n:
        lo, la = CENTERS[names[rng.choice(len(names), p=wts)]][:2]
        a, b = lo + rng.normal(0, spread * 1.3), la + rng.normal(0, spread)
        if is_water(np.array([a]), np.array([b]))[0]:
            continue
        if inside and not poly_contains(BOUNDARY, np.array([a]), np.array([b]))[0]:
            continue
        out.append((a, b))
    return out


def make_osm_and_boundary():
    from shapely.geometry import Polygon, mapping
    C.OSM_DIR.mkdir(parents=True, exist_ok=True)
    w = lambda name, fc: (C.OSM_DIR / f"{name}.geojson").write_text(json.dumps(fc), encoding="utf-8")  # noqa: E731
    w("centers", geojson([pt(29.940, 40.766, name="İzmit", place="city")] +
                         [pt(lo, la, name=n, place="town") for n, (lo, la, *_) in CENTERS.items()
                          if n in ("Derince", "Kartepe", "Başiskele", "Köseköy")]))
    roads = [[(29.70, 40.79), (29.83, 40.775), (29.94, 40.78), (30.05, 40.765), (30.30, 40.76)],     # D-100
             [(29.70, 40.81), (29.90, 40.80), (29.98, 40.795), (30.10, 40.78), (30.30, 40.775)],     # TEM
             [(29.95, 40.78), (29.98, 40.86), (30.05, 40.93), (30.12, 41.0)],                         # to Kandıra
             [(29.94, 40.76), (29.93, 40.72), (29.92, 40.68)]]
    w("roads", geojson([line(r, highway="primary") for r in roads]))
    rail = [(29.831, 40.757), (29.92, 40.765), (29.945, 40.768), (29.98, 40.765), (30.01, 40.742)]
    tram = [(29.925, 40.768), (29.935, 40.770), (29.945, 40.772), (29.955, 40.774), (29.965, 40.777), (29.975, 40.779)]
    w("transit", geojson([pt(lo, la, railway="station") for lo, la in rail] +
                         [pt(lo, la, railway="tram_stop") for lo, la in tram] + [pt(29.935, 40.764, amenity="ferry_terminal")]))
    w("schools", geojson([pt(lo, la, amenity="school") for lo, la in near_centers(120, 0.02)]))
    w("hospitals", geojson([pt(lo, la, amenity="hospital") for lo, la in near_centers(14, 0.01)]))
    w("parks", geojson([pt(lo, la, leisure="park") for lo, la in near_centers(70, 0.012)]))
    w("coast", geojson([line(GULF_N, natural="coastline"), line(GULF_S, natural="coastline")]))
    (C.OSM_DIR / "osm_meta.json").write_text(json.dumps({"downloaded": "DEMO", "source": "DEMO (synthetic)"}))
    C.BOUNDARY.write_text(json.dumps(geojson([{"type": "Feature", "geometry": mapping(Polygon(BOUNDARY)),
                                               "properties": {"name": "İzmit (DEMO)", "source": "DEMO"}}])),
                          encoding="utf-8")


def make_listings(n=360):
    from openpyxl import load_workbook
    pts = near_centers(int(n * 0.75), 0.025, inside=True) + near_centers(n - int(n * 0.75), 0.07, inside=True)
    lon = np.array([p[0] for p in pts]); lat = np.array([p[1] for p in pts])
    U = urban(lon, lat)
    x, y = to_proj(lon, lat)
    coast = np.array(GULF_N)
    cx, cy = to_proj(coast[:, 0], coast[:, 1])
    dcoast = np.min(np.hypot(x[:, None] - cx[None], y[:, None] - cy[None]), axis=1)
    rows = []
    for i in range(len(lon)):
        p_imar = {"Konut": 0.25 + 0.4 * U[i], "Ticari": 0.05 + 0.1 * U[i], "Konut + Ticari": 0.04,
                  "Sanayi": 0.04, "Tarla": max(0.05, 0.45 - 0.5 * U[i]), "Bağ & Bahçe": 0.05, "Villa": 0.05,
                  "Belirtilmemiş": 0.03}
        imar = rng.choice(list(p_imar), p=np.array(list(p_imar.values())) / sum(p_imar.values()))
        rural = imar in ("Tarla", "Bağ & Bahçe")
        m2 = float(np.round(np.exp(rng.normal(np.log(5000 if rural else 600), 0.7))))
        eff = {"Konut": 0, "Villa": 0.15, "Ticari": 0.45, "Konut + Ticari": 0.3, "Sanayi": 0.05,
               "Tarla": -1.4, "Bağ & Bahçe": -1.2, "Belirtilmemiş": -0.7}[imar]
        tapu = rng.choice(["Müstakil Parsel", "Hisseli Tapu", "Zilliyet"], p=[0.75, 0.2, 0.05])
        lu = (7.6 + 2.6 * U[i] + eff - 0.15 * np.log(m2 / 600) + 0.35 * np.exp(-dcoast[i] / 2000)
              - (0.35 if tapu == "Hisseli Tapu" else 0) + rng.normal(0, 0.33))
        unit = float(np.exp(lu))
        price = float(np.round(unit * m2, -3))
        emsal = "" if rural or rng.random() < 0.3 else f"{rng.choice([0.3, 0.5, 0.75, 1.0, 1.5, 2.0]):.2f}"
        gab = "" if rural or rng.random() < 0.35 else rng.choice(["6.50", "9.50", "12.50", "15.50", "Serbest"])
        ilan = pd.Timestamp("2026-10-25") + pd.Timedelta(days=int(rng.integers(0, 55)))
        mah = f"Demo {int((lat[i] - 40.70) / 0.025)}-{int((lon[i] - 29.85) / 0.03)} Mh."
        rows.append([None, ilan + pd.Timedelta(days=int(rng.integers(1, 10))), "sahibinden.com",
                     str(1_200_000_000 + i * 37), ilan, f"https://example.com/demo-ilan-{i}", "İzmit", mah, imar, m2,
                     price, None, emsal, gab, tapu, rng.choice(["Sahibinden", "Emlak Ofisinden"]),
                     f"{lat[i]:.5f}, {lon[i]:.5f}", "Kesin (ilan haritası)", "DEMO"])
    rows[3][16] = None                                            # missing coordinate
    rows[5][10] = rows[5][10] * 1000                              # typo in the price
    rows[8][16] = f"{lon[8]:.5f}, {lat[8]:.5f}"                   # lon, lat order
    rows[9][16] = rows[9][16].replace(".", ",")                   # Turkish decimal commas
    rows[11][10] = f"{rows[11][10]:,.0f}".replace(",", ".")       # price typed as text with dots
    rows.append(list(rows[20])); rows.append(list(rows[30]))      # duplicates
    C.LISTINGS_DIR.mkdir(parents=True, exist_ok=True)
    tpl = ROOT / "templates" / "Izmit_Arsa_Ilanlari_Sablon.xlsx"
    for k, member in enumerate(MEMBERS):
        wb = load_workbook(tpl)
        ws = wb["Ilanlar"]
        for r, row in enumerate(rows[k::3], start=3):
            row = list(row); row[0] = member
            for c, v in enumerate(row, start=1):
                if c != 12 and v is not None and v != "":
                    ws.cell(row=r, column=c, value=v)
        wb.save(C.LISTINGS_DIR / f"DEMO_ilanlar_{member.split()[0].lower()}.xlsx")
    print(f"  demo listings: {len(rows)} rows in 3 files")


def _is_demo_file(path: Path) -> bool:
    """Only files made by this script are deleted: a real GEE export or OSM boundary is kept."""
    if not path.exists():
        return False
    if path.suffix == ".tif":
        import rasterio
        with rasterio.open(path) as src:
            if "DEMO" in src.tags():
                return True
        return path == C.FEATURE_STACK          # rebuilt by src/s3_layers.py anyway
    return "DEMO" in path.read_text(encoding="utf-8", errors="ignore")


def clean():
    for p in (C.RS_STACK, C.BOUNDARY, C.FEATURE_STACK):
        if _is_demo_file(p):
            p.unlink()
        elif p.exists():
            print(f"  kept {p.relative_to(ROOT)} (not a demo file)")
    for f in C.LISTINGS_DIR.glob("DEMO_*.xlsx"):
        f.unlink()
    osm_demo = (C.OSM_DIR / "osm_meta.json").exists() and "DEMO" in (C.OSM_DIR / "osm_meta.json").read_text()
    dirs = [C.PROCESSED_DIR, C.PRIVATE_DIR, C.APP_DATA_DIR, C.MAP_DIR, C.TABLE_DIR, C.FIG_DIR] + ([C.OSM_DIR] if osm_demo else [])
    for d in dirs:
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").touch()
    for f in C.MODELS_DIR.glob("*"):
        if f.name != ".gitkeep":
            f.unlink()
    print("demo files removed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true", help="remove every demo / generated file")
    a = ap.parse_args()
    if a.clean:
        clean()
    else:
        print("DEMO data (synthetic, not real):")
        make_layers()
        make_osm_and_boundary()
        make_listings()
        C.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
