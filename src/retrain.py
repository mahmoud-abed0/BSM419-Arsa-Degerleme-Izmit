"""Model update from the web application: add uploaded listings, re-train, re-map, new version.

Uses the same model type and tuned parameters as the current version (re-tuning every grid would take
minutes on a small server); the uploaded rows are stored in data/processed/uploaded_listings.csv.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import (C, Stack, build_X, fill_values, imar_group, load_bundle, load_registry, make_model,
                    metrics_tl, now_str, parse_coord, parse_date, parse_number, spatial_blocks, spatial_cv,
                    standard_parcel, tapu_group, to_proj)
from s4_dataset import FEATURE_COLS

UPLOADS = C.PROCESSED_DIR / "uploaded_listings.csv"
REQUIRED = ["latitude", "longitude", "imar_durumu", "m2", "fiyat_tl"]
OPTIONAL = ["ilan_tarihi", "ilce", "mahalle", "kaks_emsal", "gabari", "tapu_durumu"]
TEMPLATE_COLUMNS = REQUIRED + OPTIONAL


def template_frame() -> pd.DataFrame:
    return pd.DataFrame([{"latitude": 40.78012, "longitude": 29.95523, "imar_durumu": "Konut", "m2": 450,
                          "fiyat_tl": 4_500_000, "ilan_tarihi": "2026-12-15", "ilce": "İzmit", "mahalle": "Yenişehir Mh.", "kaks_emsal": 1.0,
                          "gabari": 12.5, "tapu_durumu": "Müstakil Parsel"}], columns=TEMPLATE_COLUMNS)


def read_upload(name: str, data: bytes) -> pd.DataFrame:
    import io
    if name.lower().endswith((".geojson", ".json")):
        gj = json.loads(data.decode("utf-8-sig"))
        rows = []
        for f in gj.get("features", []):
            g = f.get("geometry") or {}
            p = dict(f.get("properties") or {})
            if g.get("type") == "Point":
                p["longitude"], p["latitude"] = g["coordinates"][:2]
            rows.append(p)
        return pd.DataFrame(rows)
    return pd.read_csv(io.BytesIO(data), sep=None, engine="python", encoding="utf-8-sig", dtype=str)


def validate(df: pd.DataFrame, st: Stack):
    """→ (valid rows with features, list of error messages with row numbers)."""
    errors = []
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "koordinat" in df and ("latitude" not in df or "longitude" not in df):
        ll = df["koordinat"].map(parse_coord)
        df["latitude"], df["longitude"] = [a for a, _ in ll], [b for _, b in ll]
    missing = [c for c in REQUIRED if c not in df]
    if missing:
        return pd.DataFrame(), [f"Eksik sütun(lar): {', '.join(missing)}. Gerekli sütunlar: {', '.join(REQUIRED)}."]
    for c in OPTIONAL:
        if c not in df:
            df[c] = np.nan
    out = pd.DataFrame({
        "latitude": df["latitude"].map(parse_number), "longitude": df["longitude"].map(parse_number),
        "m2": df["m2"].map(lambda v: parse_number(v, big=True)),
        "fiyat_tl": df["fiyat_tl"].map(lambda v: parse_number(v, big=True)),
        "emsal": df["kaks_emsal"].map(parse_number), "gabari": df["gabari"].map(parse_number),
        "imar_durumu": df["imar_durumu"], "tapu_durumu": df["tapu_durumu"], "ilce": df["ilce"], "mahalle": df["mahalle"],
        "ilan_tarihi": df["ilan_tarihi"].map(parse_date)})
    ok = pd.Series(True, index=out.index)
    lon0, lat0, lon1, lat1 = C.BBOX

    def bad(mask, msg):
        nonlocal ok
        for i in out.index[mask & ok]:
            errors.append(f"Satır {i + 2}: {msg}")
        ok &= ~mask
    bad(out["latitude"].isna() | out["longitude"].isna(), "enlem/boylam sayı değil veya boş")
    bad(~out["latitude"].between(lat0, lat1) | ~out["longitude"].between(lon0, lon1),
        f"koordinat {C.STUDY_AREA} çevresi dışında (enlem {lat0}–{lat1}, boylam {lon0}–{lon1})")
    bad(out["m2"].isna() | (out["m2"] <= 0), "m2 boş, sayı değil veya 0")
    bad(out["fiyat_tl"].isna() | (out["fiyat_tl"] <= 0), "fiyat_tl boş, sayı değil veya 0")
    bad(out["imar_durumu"].isna() | (out["imar_durumu"].astype(str).str.strip() == ""), "imar_durumu boş")
    unit = out["fiyat_tl"] / out["m2"]
    bad(~unit.between(C.MIN_UNIT_TL_M2, C.MAX_UNIT_TL_M2), f"birim fiyat {C.MIN_UNIT_TL_M2}–{C.MAX_UNIT_TL_M2:,} TL/m² dışında")
    v = out[ok].copy()
    if len(v):
        x, y = to_proj(v["longitude"].values, v["latitude"].values)
        v["x"], v["y"] = x, y
        f = st.sample(x, y)
        f.index = v.index
        inside = (f["in_aoi"] == 1) & f[FEATURE_COLS].notna().all(axis=1) & (f["landcover"].round() != 80)
        for i in v.index[~inside]:
            errors.append(f"Satır {i + 2}: konum çalışma alanının dışında veya su üzerinde")
        v = pd.concat([v, f[FEATURE_COLS]], axis=1)[inside]
        # feature columns given in the file replace the computed ones (attribute updates)
        for c in FEATURE_COLS:
            if c in df:
                given = df.loc[v.index, c].map(parse_number)
                v[c] = given.where(given.notna(), v[c])
        v["unit_tl_m2"] = v["fiyat_tl"] / v["m2"]
        v["imar_grup"] = v["imar_durumu"].map(imar_group)
        v["tapu_grup"] = v["tapu_durumu"].map(tapu_group)
        v["ilan_tarihi"] = v["ilan_tarihi"].fillna(pd.Timestamp.today().normalize()).dt.strftime("%Y-%m-%d")
    errors.sort(key=lambda e: int(e.split()[1].rstrip(':')) if e.startswith('Satır') else 0)
    return v, errors


def training_table() -> pd.DataFrame:
    d = pd.read_csv(C.PROCESSED_DIR / "regression_dataset.csv", encoding="utf-8-sig")
    d["kaynak"] = "toplanan"
    if UPLOADS.exists():
        u = pd.read_csv(UPLOADS, encoding="utf-8-sig")
        u["kaynak"] = "yüklenen"
        d = pd.concat([d, u], ignore_index=True)
    return d


def add_uploads(valid: pd.DataFrame) -> int:
    old = pd.read_csv(UPLOADS, encoding="utf-8-sig") if UPLOADS.exists() else pd.DataFrame()
    start = len(old) + 1
    valid = valid.copy()
    valid.insert(0, "point_id", [f"U{i:04d}" for i in range(start, start + len(valid))])
    pd.concat([old, valid], ignore_index=True).to_csv(UPLOADS, index=False, encoding="utf-8-sig")
    return len(valid)


def retrain(note: str = "Yüklenen verilerle güncelleme") -> dict:
    from s6_train import save_bundle
    cur = load_bundle()
    d = training_table()
    y_log = np.log(d[C.TARGET].to_numpy())
    groups = spatial_blocks(d["x"], d["y"])
    fill = fill_values(d)
    X = build_X(d, fill)
    oof = spatial_cv(cur["name"], cur["params"], X, y_log, groups)
    m_after = metrics_tl(np.exp(y_log), oof)
    model = make_model(cur["name"], cur["params"]).fit(X, y_log)
    smear = float(np.mean(np.exp(y_log - model.predict(X))))
    reg = load_registry()
    n = max(int(e["version"].lstrip("v")) for e in reg["versions"]) + 1
    bundle = {"model": model, "name": cur["name"], "params": cur["params"], "fill": fill, "smear": smear,
              "columns": list(X.columns), "version": f"v{n}", "trained_at": now_str(), "n_train": int(len(d)),
              "metrics_cv": m_after, "standard_parcel": standard_parcel(d), "note": note}
    save_bundle(bundle)
    pd.DataFrame({"point_id": d["point_id"], "observed": np.exp(y_log), "predicted_cv": oof}).to_csv(
        C.TABLE_DIR / "cv_predictions.csv", index=False)
    remap(bundle)
    return {"before": {"version": cur["version"], "n": cur["n_train"], **cur["metrics_cv"]},
            "after": {"version": bundle["version"], "n": bundle["n_train"], **m_after}}


def remap(bundle: dict):
    from s7_value_map import distance_to_listings, export_app_layers, predict_grid, write_tif
    st = Stack()
    unit = predict_grid(bundle, st)
    median = float(np.nanmedian(unit))
    write_tif(C.MAP_DIR / "land_value_tl_m2.tif", unit, st, f"predicted TL/m2 ({bundle['version']})")
    write_tif(C.MAP_DIR / "land_value_index.tif", unit / median * 100, st, "price index, median = 100")
    d = training_table()
    dist = distance_to_listings(st, d[["x", "y"]].to_numpy())
    dist[~np.isfinite(unit)] = np.nan
    write_tif(C.MAP_DIR / "distance_to_listing.tif", dist, st, "distance to the nearest listing (m)")
    export_app_layers(unit, st, bundle, median)


def set_current(version: str):
    """Switch back to an earlier model version and rebuild its maps."""
    from common import save_registry
    reg = load_registry()
    reg["current"] = version
    save_registry(reg)
    remap(load_bundle(version))
