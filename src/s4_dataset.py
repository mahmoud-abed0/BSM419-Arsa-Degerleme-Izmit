"""Step 4 — spatial regression dataset: every listing point gets all the features.

Output: data/processed/value_points.gpkg and value_points.shp (points + all attributes)
        data/processed/regression_dataset.csv (point_id, latitude, longitude, x, y, unit_tl_m2, features)
        data/processed/data_dictionary.md
        data/private/regression_dataset_private.csv (the same with ilan_no, for the private appendix)
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pandas as pd

from common import C, FEATURES, OSM_LAYERS, RS_BANDS, Stack, lc_group, to_proj

FEATURE_COLS = ["elevation", "slope", "ndvi", "ndbi", "mndwi", "viirs", "landcover", "built_share",
                "built_change", "dist_water"] + OSM_LAYERS


def main():
    print("Step 4 — regression dataset")
    vp = pd.read_csv(C.PROCESSED_DIR / "value_points.csv", encoding="utf-8-sig")
    x, y = to_proj(vp["longitude"].values, vp["latitude"].values)
    vp["x"], vp["y"] = np.round(x, 1), np.round(y, 1)
    st = Stack()
    f = st.sample(vp["x"].values, vp["y"].values)
    vp = pd.concat([vp, f[FEATURE_COLS + ["in_aoi"]]], axis=1)
    bad = vp[FEATURE_COLS].isna().any(axis=1) | (vp["in_aoi"] != 1)
    if bad.any():
        print(f"  ⚠ {int(bad.sum())} points fall outside {C.STUDY_AREA} or on no-data cells and are dropped:")
        print("    " + ", ".join(vp.loc[bad, "point_id"].astype(str)))
        vp.loc[bad, ["point_id"]].assign(neden="öznitelik yok / çalışma alanı dışında").to_csv(
            C.TABLE_DIR / "dropped_no_features.csv", index=False)
    vp = vp[~bad].drop(columns=["in_aoi"]).reset_index(drop=True)
    vp["landcover"] = vp["landcover"].round().astype(int)
    vp["landcover_grup"] = vp["landcover"].map(lc_group)

    order = (["point_id", "latitude", "longitude", "x", "y", "unit_tl_m2", "ilan_tarihi", "ilce", "mahalle", "fiyat_tl",
              "imar_durumu", "imar_grup", "emsal", "gabari", "m2", "tapu_durumu", "tapu_grup", "konum_dogrulugu"]
             + FEATURE_COLS + ["landcover_grup"])
    reg = vp[order]
    reg.to_csv(C.PROCESSED_DIR / "regression_dataset.csv", index=False, encoding="utf-8-sig")

    priv = pd.read_csv(C.PRIVATE_DIR / "listings_private.csv", encoding="utf-8-sig")[["point_id", "ilan_no", "url", "site"]]
    reg.merge(priv, on="point_id").pipe(lambda d: d[["ilan_no"] + [c for c in d.columns if c != "ilan_no"]]).to_csv(
        C.PRIVATE_DIR / "regression_dataset_private.csv", index=False, encoding="utf-8-sig")

    gdf = gpd.GeoDataFrame(reg, geometry=gpd.points_from_xy(reg["x"], reg["y"]), crs=C.CRS_PROJ)
    gdf.to_file(C.PROCESSED_DIR / "value_points.gpkg", layer="value_points", driver="GPKG")
    shp = gdf.rename(columns=SHP_NAMES)
    shp.to_file(C.PROCESSED_DIR / "value_points.shp", encoding="utf-8")
    write_dictionary(reg)
    print(f"  {len(reg)} listings × {len(FEATURE_COLS) + 5} features → regression_dataset.csv, value_points.gpkg/.shp")


# shapefile field names are limited to 10 characters
SHP_NAMES = {"unit_tl_m2": "unit_tlm2", "ilan_tarihi": "ilan_tar", "imar_durumu": "imar_dur", "imar_grup": "imar_grp",
             "tapu_durumu": "tapu_dur", "tapu_grup": "tapu_grp", "konum_dogrulugu": "konum_dog", "elevation": "elev",
             "built_share": "built_shr", "built_change": "built_chg", "dist_water": "d_water", "dist_center": "d_center",
             "dist_road": "d_road", "dist_transit": "d_transit", "dist_school": "d_school", "dist_hospital": "d_hosp",
             "dist_park": "d_park", "dist_coast": "d_coast", "landcover": "landcov", "landcover_grup": "lc_grup",
             "longitude": "lon", "latitude": "lat"}


def write_dictionary(reg: pd.DataFrame):
    s2 = C.S2_DATES or "(GEE Console'daki ilk–son görüntü tarihi)"
    osm = json.loads((C.OSM_DIR / "osm_meta.json").read_text()) if (C.OSM_DIR / "osm_meta.json").exists() else {}
    rows = [
        ("point_id", "-", "Proje", "Noktanın kimliği. Gerçek İlan No ve URL GitHub'da değil, raporun özel ekinde."),
        ("latitude, longitude", "derece (WGS84)", "Google Maps'ten elle", "Parsel merkezinin konumu"),
        ("x, y", "m (UTM 35N, EPSG:32635)", "latitude/longitude'dan", "Projeksiyonlu koordinat"),
        ("unit_tl_m2", "TL/m²", "fiyat_tl / m2", "**Hedef (etiket)**: birim fiyat"),
        ("ilan_tarihi", "tarih", "İlan", "İlanın yayın tarihi"),
        ("ilce, mahalle", "-", "İlan", "İlçe ve mahalle"),
        ("fiyat_tl", "TL", "İlan", "İstenen fiyat"),
        ("imar_durumu / imar_grup", "kategori", "İlan", "İlandaki imar durumu ve 5 grup: " + ", ".join(
            ["Konut", "Ticari", "Sanayi", "Tarım", "Diğer"])),
        ("emsal", "oran", "İlan (Kaks/Emsal)", "Boş = ilanda yok"),
        ("gabari", "m", "İlan", "Boş = ilanda yok veya 'Serbest'"),
        ("m2", "m²", "İlan", "Parsel alanı"),
        ("tapu_durumu / tapu_grup", "kategori", "İlan", "Müstakil / Hisseli / Diğer"),
        ("konum_dogrulugu", "-", "Toplayan", "Kesin (ilan haritası) veya Yaklaşık (mahalle/sokak)"),
    ]
    lines = ["# Data dictionary — regression_dataset.csv / value_points.gpkg", "",
             f"{len(reg)} rows, one per listing (parcel). Coordinate system of x, y: {C.CRS_PROJ}. "
             f"Sentinel-2 dates: {s2}. OSM download: {osm.get('downloaded', '-')}.", "",
             "| Column | Unit | Source | Description |", "|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    lines += ["", "## Features from the backend layers (data/layers/features.tif)", "",
              "| Column | Unit | Source | Date | Resolution | Description |", "|---|---|---|---|---|---|"]
    for k in FEATURE_COLS:
        unit, src, date, res, desc = FEATURES[k]
        date = s2 if date == "S2 tarihleri" else (osm.get("downloaded", date) if date == "indirme tarihi" else date)
        lines.append(f"| {k} | {unit} | {src} | {date} | {res} | {desc} |")
    lines += [f"| landcover_grup | kategori | ESA WorldCover | 2021 | {C.GRID_M} m | ağaç, çayır, tarım, yapı, diğer |", "",
              "Shapefile field names are shortened to 10 characters: " +
              ", ".join(f"{k} → {v}" for k, v in SHP_NAMES.items()) + ".", ""]
    (C.PROCESSED_DIR / "data_dictionary.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
