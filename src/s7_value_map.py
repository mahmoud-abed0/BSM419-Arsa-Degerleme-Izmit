"""Step 7 — land-value map (TL/m²) and price index (study-area median = 100) on the GRID_M grid.

Every land cell of the study area is valued as the same "standard parcel" (config.STANDARD_PARCEL: konut imar,
median area, emsal and gabari of the konut listings, müstakil tapu), so the map shows how the location
alone changes the value.
Output: results/maps/land_value_tl_m2.tif, land_value_index.tif, distance_to_listing.tif
        results/figures/land_value_map.png, price_index_map.png, study_area_s2.png
        app/data/*  (overlay PNGs in EPSG:4326 + metadata for the web application)
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap, LogNorm  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from common import C, Stack, index_class, load_bundle, predict_unit  # noqa: E402

# One per INDEX_CLASSES. Green (rural, low) → yellow (median) → dark red (centre): no blue, so low-value
# land is never mistaken for the Gulf of İzmit or the Sea of Marmara on the OpenStreetMap background
INDEX_COLORS = ["#1a7a3c", "#8cc665", "#f7f4b0", "#fdbf6f", "#f46d43", "#d7301f", "#7f0000"]
VALUE_CMAP = "YlOrRd"


def predict_grid(bundle: dict, st: Stack, overrides: dict | None = None, mask=None, chunk=200_000):
    """Predicted TL/m² for every land cell; overrides = {column: value or array} (scenarios)."""
    df, mask = st.grid_frame(mask)
    sp = bundle["standard_parcel"]
    for k in ("imar_grup", "tapu_grup", "m2", "emsal", "gabari"):
        df[k] = sp.get(k)
    for k, v in (overrides or {}).items():
        df[k] = v
    out = np.empty(len(df), dtype="float32")
    for i in range(0, len(df), chunk):
        out[i:i + chunk] = predict_unit(bundle, df.iloc[i:i + chunk])
    grid = np.full(st.shape, np.nan, dtype="float32")
    grid[mask] = out
    return grid


def distance_to_listings(st: Stack, xy: np.ndarray) -> np.ndarray:
    x, y = st.cell_centers()
    d, _ = cKDTree(xy).query(np.c_[x.ravel(), y.ravel()], workers=-1)
    return d.reshape(st.shape).astype("float32")


def write_tif(path, arr, st: Stack, desc):
    prof = {"driver": "GTiff", "height": st.shape[0], "width": st.shape[1], "count": 1, "dtype": "float32",
            "crs": st.crs, "transform": st.transform, "nodata": np.nan, "compress": "deflate", "predictor": 3}
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(arr.astype("float32"), 1)
        dst.set_band_description(1, desc)


def to_wgs84(arr: np.ndarray, st: Stack):
    from rasterio.warp import Resampling, calculate_default_transform, reproject
    h, w = st.shape
    left, top = st.transform * (0, 0)
    right, bottom = st.transform * (w, h)
    tr, ww, hh = calculate_default_transform(st.crs, C.CRS_GEO, w, h, left, bottom, right, top)
    dst = np.full((hh, ww), np.nan, dtype="float32")
    reproject(arr.astype("float32"), dst, src_transform=st.transform, src_crs=st.crs, dst_transform=tr,
              dst_crs=C.CRS_GEO, resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    west, north = tr * (0, 0)
    east, south = tr * (ww, hh)
    return dst, [[south, west], [north, east]]


def value_scale(grid: np.ndarray):
    v = grid[np.isfinite(grid)]
    return float(np.percentile(v, 2)), float(np.percentile(v, 98))


def rgba_value(arr, vmin, vmax):
    norm = LogNorm(vmin=max(vmin, 1), vmax=vmax, clip=True)
    rgba = plt.get_cmap(VALUE_CMAP)(norm(np.where(np.isfinite(arr), arr, vmin)))
    rgba[..., 3] = np.where(np.isfinite(arr), 0.78, 0)
    return (rgba * 255).astype("uint8")


def rgba_index(arr):
    edges = [c[0] for c in C.INDEX_CLASSES] + [1e9]
    norm = BoundaryNorm(edges, len(INDEX_COLORS))
    assert len(edges) == len(INDEX_COLORS) + 1, "config.INDEX_CLASSES and INDEX_COLORS differ in length"
    rgba = ListedColormap(INDEX_COLORS)(norm(np.where(np.isfinite(arr), arr, 100)))
    rgba[..., 3] = np.where(np.isfinite(arr), 0.78, 0)
    return (rgba * 255).astype("uint8")


def export_app_layers(unit: np.ndarray, st: Stack, bundle: dict, median: float, out_dir=None):
    """Overlay PNGs (EPSG:4326) and their metadata for the web map."""
    from PIL import Image
    out_dir = out_dir or C.APP_DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = unit / median * 100
    vmin, vmax = value_scale(unit)
    u84, bounds = to_wgs84(unit, st)
    i84, _ = to_wgs84(idx, st)
    Image.fromarray(rgba_value(u84, vmin, vmax)).save(out_dir / "value_overlay.png")
    Image.fromarray(rgba_index(i84)).save(out_dir / "index_overlay.png")
    v = unit[np.isfinite(unit)]
    meta = {"bounds": bounds, "vmin": vmin, "vmax": vmax, "median_tl_m2": float(median),
            "cmap": VALUE_CMAP, "index_colors": INDEX_COLORS, "index_classes": C.INDEX_CLASSES,
            "version": bundle["version"], "model": bundle["name"], "trained_at": bundle["trained_at"],
            "standard_parcel": bundle["standard_parcel"], "cells": int(v.size),
            "percentiles": {p: float(np.percentile(v, p)) for p in (5, 25, 50, 75, 95)}}
    (out_dir / "overlay_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


def legend_html_colors(meta, n=6):
    """(value, hex colour) pairs for a log legend in the app."""
    import matplotlib.colors as mc
    vals = np.geomspace(meta["vmin"], meta["vmax"], n)
    norm = LogNorm(vmin=meta["vmin"], vmax=meta["vmax"])
    cm = plt.get_cmap(meta["cmap"])
    return [(float(v), mc.to_hex(cm(norm(v)))) for v in vals]


def figures(unit, idx, st: Stack, d: pd.DataFrame, bundle):
    import geopandas as gpd
    h, w = st.shape
    left, top = st.transform * (0, 0)
    right, bottom = st.transform * (w, h)
    ext = [left, right, bottom, top]
    bnd = gpd.read_file(C.BOUNDARY).to_crs(C.CRS_PROJ) if C.BOUNDARY.exists() else None
    vmin, vmax = value_scale(unit)

    def zoom(ax):                     # frame the study area, not the whole GEE rectangle
        if bnd is not None:
            x0, y0, x1, y1 = bnd.total_bounds
            ax.set_xlim(x0 - 1000, x1 + 1000); ax.set_ylim(y0 - 1000, y1 + 1000)

    fig, ax = plt.subplots(figsize=(10, 7), dpi=150)
    im = ax.imshow(unit, extent=ext, cmap=VALUE_CMAP, norm=LogNorm(vmin=vmin, vmax=vmax), interpolation="nearest")
    if bnd is not None:
        bnd.boundary.plot(ax=ax, color="#333", lw=0.8)
    ax.scatter(d["x"], d["y"], s=5, c="#1b4965", label=f"İlanlar ({len(d)})", zorder=3)
    cb = fig.colorbar(im, ax=ax, shrink=0.75); cb.set_label("Tahmini birim değer (TL/m², log ölçek)")
    ax.set_title(f"Arazi değeri haritası — {bundle['name']} {bundle['version']}, {C.GRID_M} m ızgara, standart konut parseli",
                 fontsize=10)
    ax.legend(loc="lower right", fontsize=8); ax.set_xticks([]); ax.set_yticks([]); ax.set_aspect("equal")
    ax.set_xlabel(""); ax.set_ylabel(""); zoom(ax)
    fig.tight_layout(); fig.savefig(C.FIG_DIR / "land_value_map.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 7), dpi=150)
    edges = [c[0] for c in C.INDEX_CLASSES] + [1e9]
    im = ax.imshow(idx, extent=ext, cmap=ListedColormap(INDEX_COLORS), norm=BoundaryNorm(edges, len(INDEX_COLORS)),
                   interpolation="nearest")
    if bnd is not None:
        bnd.boundary.plot(ax=ax, color="#333", lw=0.8)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=f"{n} ({lo:g}–{hi:g})" if hi < 1e8 else f"{n} (> {lo:g})")
                       for c, (lo, hi, n) in zip(INDEX_COLORS, C.INDEX_CLASSES)],
              title="Fiyat endeksi (medyan = 100)", loc="lower right", fontsize=8, title_fontsize=8)
    ax.set_title("Arazi fiyat endeksi haritası (çalışma alanı medyanı = 100)", fontsize=10)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_aspect("equal"); ax.set_xlabel(""); ax.set_ylabel(""); zoom(ax)
    fig.tight_layout(); fig.savefig(C.FIG_DIR / "price_index_map.png"); plt.close(fig)

    if C.S2_RGB.exists():
        with rasterio.open(C.S2_RGB) as src:
            rgb = np.moveaxis(src.read([1, 2, 3]), 0, -1)
            b = src.bounds
            fig, ax = plt.subplots(figsize=(10, 7), dpi=150)
            ax.imshow(rgb, extent=[b.left, b.right, b.bottom, b.top])
            if bnd is not None:
                bnd.to_crs(src.crs).boundary.plot(ax=ax, color="yellow", lw=1)
            ax.set_xlabel(""); ax.set_ylabel("")
            ax.set_title(f"Çalışma alanı — Sentinel-2 doğal renk ({C.S2_DATES or 'tarih: GEE Console'})", fontsize=10)
            ax.set_xticks([]); ax.set_yticks([])
            fig.tight_layout(); fig.savefig(C.FIG_DIR / "study_area_s2.png"); plt.close(fig)


def mahalle_table(idx, st: Stack, d: pd.DataFrame, median: float, min_listings=3):
    """Price index per mahalle: median of the grid index at the listings of that mahalle."""
    if "mahalle" not in d or d["mahalle"].isna().all():
        return None
    r, c = st.rowcol(d["x"].to_numpy(), d["y"].to_numpy())
    ok = (r >= 0) & (r < st.shape[0]) & (c >= 0) & (c < st.shape[1])
    v = np.full(len(d), np.nan)
    v[ok] = idx[r[ok], c[ok]]
    t = (pd.DataFrame({"mahalle": d["mahalle"], "endeks": v, "ilan_tl_m2": d[C.TARGET]})
         .dropna(subset=["mahalle", "endeks"]).groupby("mahalle")
         .agg(ilan=("endeks", "size"), medyan_endeks=("endeks", "median"), medyan_ilan_tl_m2=("ilan_tl_m2", "median")))
    t = t[t["ilan"] >= min_listings].reset_index()
    t["medyan_tahmin_tl_m2"] = t["medyan_endeks"] * median / 100
    t = t.sort_values("medyan_endeks", ascending=False)
    t.to_csv(C.TABLE_DIR / "mahalle_index.csv", index=False, encoding="utf-8-sig")
    return t


def main():
    print("Step 7 — land-value map")
    bundle = load_bundle()
    st = Stack()
    d = pd.read_csv(C.PROCESSED_DIR / "regression_dataset.csv", encoding="utf-8-sig")
    unit = predict_grid(bundle, st)
    median = float(np.nanmedian(unit))
    idx = unit / median * 100
    dist = distance_to_listings(st, d[["x", "y"]].to_numpy())
    dist[~np.isfinite(unit)] = np.nan
    C.MAP_DIR.mkdir(parents=True, exist_ok=True)
    write_tif(C.MAP_DIR / "land_value_tl_m2.tif", unit, st, "predicted TL/m2 (standard parcel)")
    write_tif(C.MAP_DIR / "land_value_index.tif", idx, st, "price index, median = 100")
    write_tif(C.MAP_DIR / "distance_to_listing.tif", dist, st, "distance to the nearest listing (m)")
    figures(unit, idx, st, d, bundle)
    meta = export_app_layers(unit, st, bundle, median)
    t = mahalle_table(idx, st, d, median)
    cls = pd.Series(index_class(idx[np.isfinite(idx)])).value_counts(normalize=True) * 100
    summary = {"median_tl_m2": median, "cells": meta["cells"], "percentiles": meta["percentiles"],
               "index_class_share_pct": cls.round(1).to_dict(),
               "share_far_from_listings_pct": float(np.mean(dist[np.isfinite(dist)] > C.FAR_FROM_LISTING_M) * 100),
               "far_m": C.FAR_FROM_LISTING_M}
    (C.TABLE_DIR / "value_map_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  {meta['cells']:,} cells, median {median:,.0f} TL/m²; "
          f"{summary['share_far_from_listings_pct']:.0f}% of cells are > {C.FAR_FROM_LISTING_M / 1000:g} km from a listing")
    if t is not None:
        print(f"  {len(t)} mahalle with ≥ 3 listings → results/tables/mahalle_index.csv")


if __name__ == "__main__":
    main()
