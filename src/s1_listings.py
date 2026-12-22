"""Step 1 — merge the members' listing files, clean them and compute unit_tl_m2.

Input : data/raw/listings/*.xlsx (sheet 'Ilanlar' of the template) or *.csv with the same columns
Output: data/processed/value_points.csv, value_points.geojson   (public: no ilan_no, no URL)
        data/private/listings_private.csv                       (ilan_no, URL… for the private appendix)
        results/tables/cleaning_log.csv (no listing numbers), results/tables/collection_summary.json,
        data/private/cleaning_log_private.csv (with listing numbers)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import C, imar_group, parse_coord, parse_date, parse_number, tapu_group

COLS = ["toplayan", "toplama_tarihi", "site", "ilan_no", "ilan_tarihi", "url", "ilce", "mahalle",
        "imar_durumu", "m2", "fiyat_tl", "unit_tl_m2", "kaks_emsal", "gabari", "tapu_durumu", "kimden",
        "koordinat", "konum_dogrulugu", "not"]
PUBLIC = ["point_id", "ilan_tarihi", "ilce", "mahalle", "imar_durumu", "imar_grup", "m2", "fiyat_tl", "unit_tl_m2",
          "emsal", "gabari", "tapu_durumu", "tapu_grup", "konum_dogrulugu", "latitude", "longitude"]


def read_all() -> pd.DataFrame:
    C.LISTINGS_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(list(C.LISTINGS_DIR.glob("*.xlsx")) + list(C.LISTINGS_DIR.glob("*.csv")))
    files = [f for f in files if not f.name.startswith("~$")]
    if not files:
        raise SystemExit(f"No listing files in {C.LISTINGS_DIR}. Put the members' Excel files there.")
    frames = []
    for f in files:
        if f.suffix == ".xlsx":
            d = pd.read_excel(f, sheet_name="Ilanlar", dtype=object)
        else:
            d = pd.read_csv(f, dtype=object, sep=None, engine="python", encoding="utf-8-sig")
        d.columns = [str(c).strip() for c in d.columns]
        for c in COLS:
            if c not in d:
                d[c] = np.nan
        d = d[COLS].copy()
        d["kaynak_dosya"] = f.name
        d["satir"] = np.arange(len(d)) + 2          # Excel row number
        frames.append(d)
        print(f"  {f.name}: {len(d)} rows")
    return pd.concat(frames, ignore_index=True)


def clean(raw: pd.DataFrame):
    log = []

    def drop(mask, reason):
        for _, r in raw_view[mask].iterrows():
            log.append({"dosya": r["kaynak_dosya"], "satir": r["satir"], "ilan_no": r["ilan_no"], "neden": reason})
        return ~mask

    d = raw.copy()
    # example row and empty rows
    is_example = d["not"].astype(str).str.contains("ÖRNEK", case=False, na=False) | (d["ilan_no"].astype(str) == "1234567890")
    d = d[~is_example]
    empty = d[["fiyat_tl", "m2", "koordinat", "ilan_no", "url"]].isna().all(axis=1)
    d = d[~empty].reset_index(drop=True)
    raw_view = d

    d["m2"] = d["m2"].map(lambda v: parse_number(v, big=True))
    d["fiyat_tl"] = d["fiyat_tl"].map(lambda v: parse_number(v, big=True))
    d["emsal"] = d["kaks_emsal"].map(parse_number)
    d["gabari"] = d["gabari"].map(parse_number)
    d.loc[(d["emsal"] <= 0) | (d["emsal"] > 10), "emsal"] = np.nan       # 30 → probably 0.30 is ambiguous
    d.loc[(d["gabari"] <= 0) | (d["gabari"] > 200), "gabari"] = np.nan
    ll = d["koordinat"].map(parse_coord)
    d["latitude"] = [a for a, _ in ll]
    d["longitude"] = [b for _, b in ll]
    d["ilan_tarihi"] = d["ilan_tarihi"].map(parse_date)
    d["toplama_tarihi"] = d["toplama_tarihi"].map(parse_date)
    d["ilan_no"] = d["ilan_no"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).replace("nan", np.nan)
    d["url"] = d["url"].astype(str).str.strip().replace("nan", np.nan)
    d["imar_grup"] = d["imar_durumu"].map(imar_group)
    d["tapu_grup"] = d["tapu_durumu"].map(tapu_group)

    keep = pd.Series(True, index=d.index)
    keep &= drop(d["fiyat_tl"].isna() | (d["fiyat_tl"] <= 0), "fiyat eksik veya hatalı")
    keep &= drop(d["m2"].isna() | (d["m2"] <= 0), "m² eksik veya hatalı")
    lon0, lat0, lon1, lat1 = C.BBOX
    bad_xy = d["latitude"].isna() | ~d["latitude"].between(lat0, lat1) | ~d["longitude"].between(lon0, lon1)
    keep &= drop(bad_xy, f"koordinat eksik veya {C.STUDY_AREA} çevresi dışında")
    d = d[keep].copy()
    raw_view = d

    d["unit_tl_m2"] = d["fiyat_tl"] / d["m2"]
    keep = drop((d["unit_tl_m2"] < C.MIN_UNIT_TL_M2) | (d["unit_tl_m2"] > C.MAX_UNIT_TL_M2),
                f"birim fiyat {C.MIN_UNIT_TL_M2}–{C.MAX_UNIT_TL_M2:,} TL/m² dışında")
    d = d[keep].copy()
    raw_view = d

    # duplicates: same ilan_no, same URL, or same place + price + area on two sites
    dup = d["ilan_no"].notna() & d.duplicated("ilan_no")
    dup |= d["url"].notna() & d.duplicated("url")
    key = d["latitude"].round(4).astype(str) + d["longitude"].round(4).astype(str) + d["fiyat_tl"].astype(str) + d["m2"].astype(str)
    dup |= key.duplicated()
    keep = drop(dup, "tekrar eden ilan")
    d = d[keep].copy()
    raw_view = d

    # statistical outliers on log(unit price) within each imar group (IQR rule, k = 3)
    lu = np.log(d["unit_tl_m2"])
    out = pd.Series(False, index=d.index)
    for g, idx in d.groupby("imar_grup").groups.items():
        v = lu.loc[idx]
        if len(v) < 8:
            continue
        q1, q3 = v.quantile([0.25, 0.75])
        k = C.OUTLIER_IQR_K * (q3 - q1)
        out.loc[idx] = (v < q1 - k) | (v > q3 + k)
    keep = drop(out, "aykırı birim fiyat (imar grubunda log-IQR ×3)")
    d = d[keep].copy()

    d = d.sort_values(["ilan_tarihi", "ilce"]).reset_index(drop=True)
    d["point_id"] = [f"P{i:04d}" for i in range(1, len(d) + 1)]
    return d, pd.DataFrame(log)


def main():
    print("Step 1 — listings")
    raw = read_all()
    d, log = clean(raw)
    for p in (C.PROCESSED_DIR, C.PRIVATE_DIR, C.TABLE_DIR):
        p.mkdir(parents=True, exist_ok=True)

    private_cols = ["point_id", "toplayan", "toplama_tarihi", "site", "ilan_no", "ilan_tarihi", "url", "ilce",
                    "mahalle", "imar_durumu", "m2", "fiyat_tl", "unit_tl_m2", "kaks_emsal", "gabari",
                    "tapu_durumu", "kimden", "latitude", "longitude", "konum_dogrulugu", "kaynak_dosya", "satir"]
    d[private_cols].to_csv(C.PRIVATE_DIR / "listings_private.csv", index=False, encoding="utf-8-sig")
    pub = d[PUBLIC].copy()
    pub["ilan_tarihi"] = pub["ilan_tarihi"].dt.strftime("%Y-%m-%d")
    pub.to_csv(C.PROCESSED_DIR / "value_points.csv", index=False, encoding="utf-8-sig")
    feats = []
    for r in pub.to_dict("records"):
        props = {k: (None if pd.isna(v) else (float(v) if isinstance(v, (np.floating, np.integer)) else v))
                 for k, v in r.items() if k not in ("latitude", "longitude")}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
                      "properties": props})
    (C.PROCESSED_DIR / "value_points.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), encoding="utf-8")
    # full log (with listing numbers) stays private; the public log has the file, row and reason only
    log.to_csv(C.PRIVATE_DIR / "cleaning_log_private.csv", index=False, encoding="utf-8-sig")
    log.drop(columns=["ilan_no"], errors="ignore").to_csv(C.TABLE_DIR / "cleaning_log.csv", index=False,
                                                          encoding="utf-8-sig")
    demo = bool(raw["kaynak_dosya"].astype(str).str.startswith("DEMO_").any())
    C.DATA_SOURCE_FILE.write_text(json.dumps({"demo": demo, "files": sorted(raw["kaynak_dosya"].unique().tolist())},
                                             ensure_ascii=False), encoding="utf-8")

    summary = {
        "rows_read": int(len(raw)), "listings_clean": int(len(d)), "removed": int(len(log)),
        "removed_by_reason": log["neden"].value_counts().to_dict() if len(log) else {},
        "ilan_tarihi_min": str(d["ilan_tarihi"].min().date()) if d["ilan_tarihi"].notna().any() else "",
        "ilan_tarihi_max": str(d["ilan_tarihi"].max().date()) if d["ilan_tarihi"].notna().any() else "",
        "toplama_tarihi_min": str(d["toplama_tarihi"].min().date()) if d["toplama_tarihi"].notna().any() else "",
        "toplama_tarihi_max": str(d["toplama_tarihi"].max().date()) if d["toplama_tarihi"].notna().any() else "",
        "by_member": d["toplayan"].value_counts().to_dict(),
        "by_site": d["site"].value_counts().to_dict(),
        "by_ilce": d["ilce"].value_counts().to_dict(),
        "by_imar_grup": d["imar_grup"].value_counts().to_dict(),
        "exact_location_share": float((d["konum_dogrulugu"].astype(str).str.startswith("Kesin")).mean()),
        "unit_median": float(d["unit_tl_m2"].median()),
    }
    (C.TABLE_DIR / "collection_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  {len(raw)} rows read → {len(d)} clean listings ({len(log)} removed)")
    if len(d) < 300:
        print(f"  ⚠ only {len(d)} clean listings: the project asks for at least 300.")
    for k, v in summary["removed_by_reason"].items():
        print(f"    - {k}: {v}")


if __name__ == "__main__":
    main()
