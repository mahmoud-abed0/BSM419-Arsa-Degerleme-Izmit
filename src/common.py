"""Shared code for the pipeline (src/s*.py) and the web application (app/streamlit_app.py).

Everything here runs locally: no Earth Engine, Google Maps or other online service is called.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

# ─────────────────────────────── layers ───────────────────────────────
RS_BANDS = ["elevation", "slope", "ndvi", "ndbi", "mndwi", "viirs", "landcover",
            "built_share", "built_change", "dist_water", "in_aoi"]
OSM_LAYERS = ["dist_center", "dist_road", "dist_transit", "dist_school",
              "dist_hospital", "dist_park", "dist_coast"]
STACK_BANDS = RS_BANDS + OSM_LAYERS          # band order of data/layers/features.tif
G = C.GRID_M
NODATA = -9999.0

# The ≥15 features of the project (the model sees some of them one-hot encoded)
FEATURES = {
    # name: (unit, source, date, resolution, description)
    "imar_durumu": ("kategori", "İlan (elle toplandı)", "ilan tarihi", "parsel", "İmar durumu, 5 gruba toplandı"),
    "kaks_emsal": ("oran", "İlan", "ilan tarihi", "parsel", "Kaks (emsal); yoksa medyan + 'emsal_yok' bayrağı"),
    "gabari": ("m", "İlan", "ilan tarihi", "parsel", "Gabari (yükseklik sınırı); yoksa medyan + bayrak"),
    "m2": ("m²", "İlan", "ilan tarihi", "parsel", "Parsel alanı (modelde log)"),
    "tapu_durumu": ("kategori", "İlan", "ilan tarihi", "parsel", "Tapu durumu: Müstakil / Hisseli / Diğer"),
    "elevation": ("m", "SRTM GL1 (USGS/SRTMGL1_003)", "2000", f"30 m → {G} m", "Yükseklik"),
    "slope": ("°", "SRTM GL1", "2000", f"30 m → {G} m", "Eğim"),
    "ndvi": ("-", "Sentinel-2 L2A", "S2 tarihleri", f"10 m → {G} m, 500 m ort.", "Bitki örtüsü indeksi"),
    "ndbi": ("-", "Sentinel-2 L2A", "S2 tarihleri", f"20 m → {G} m, 500 m ort.", "Yapılaşma indeksi"),
    "mndwi": ("-", "Sentinel-2 L2A", "S2 tarihleri", f"20 m → {G} m, 500 m ort.", "Su indeksi"),
    "viirs": ("nW/cm²/sr", "VIIRS DNB aylık (VCMSLCFG)", "2025", f"~460 m → {G} m", "Gece ışıkları"),
    "landcover": ("sınıf", "ESA WorldCover v200", "2021", f"10 m → {G} m (mod)", "Arazi örtüsü, 5 gruba toplandı"),
    "built_share": ("%", "ESA WorldCover v200", "2021", f"10 m → {G} m, 500 m ort.", "Yapılaşmış alan payı"),
    "built_change": ("% puan", "GHSL GHS-BUILT-S R2023A", "2010→2020", f"100 m → {G} m, 500 m ort.", "Yapılaşma değişimi"),
    "dist_water": ("m", "ESA WorldCover (su sınıfı)", "2021", f"{G} m", "Su yüzeyine uzaklık (deniz, göl)"),
    "dist_center": ("m", "OpenStreetMap (place=city|town)", "indirme tarihi", f"{G} m", "Şehir / ilçe merkezine uzaklık"),
    "dist_road": ("m", "OpenStreetMap (motorway|trunk|primary)", "indirme tarihi", f"{G} m", "Ana yola uzaklık"),
    "dist_transit": ("m", "OpenStreetMap (tren, tramvay, otogar, iskele)", "indirme tarihi", f"{G} m",
                     "Toplu taşıma durağına uzaklık"),
    "dist_school": ("m", "OpenStreetMap (amenity=school)", "indirme tarihi", f"{G} m", "Okula uzaklık"),
    "dist_hospital": ("m", "OpenStreetMap (amenity=hospital)", "indirme tarihi", f"{G} m", "Hastaneye uzaklık"),
    "dist_park": ("m", "OpenStreetMap (leisure=park)", "indirme tarihi", f"{G} m", "Parka uzaklık"),
    "dist_coast": ("m", "OpenStreetMap (natural=coastline)", "indirme tarihi", f"{G} m", "Deniz kıyısına uzaklık"),
}

# ─────────────────────────────── categories ───────────────────────────────
IMAR_GROUPS = ["Konut", "Ticari", "Sanayi", "Tarım", "Diğer"]
TAPU_GROUPS = ["Müstakil", "Hisseli", "Diğer"]
LC_GROUPS = {"agac": [10], "cayir": [20, 30], "tarim": [40], "yapi": [50]}   # others → diger


def _norm(s) -> str:
    s = "" if s is None or (isinstance(s, float) and np.isnan(s)) else str(s)
    tr = str.maketrans("İIıŞşĞğÜüÖöÇç", "iiissgguuoocc")
    return s.translate(tr).lower().strip()


def imar_group(v) -> str:
    s = _norm(v)
    if not s or "belirtil" in s:
        return "Diğer"
    if "sanayi" in s or "depo" in s or "antrepo" in s:
        return "Sanayi"
    if "ticari" in s or "turizm" in s:
        return "Ticari"
    if "konut" in s or "villa" in s:
        return "Konut"
    if any(k in s for k in ("tarla", "bag", "bahce", "zeytin", "sera", "tarim")):
        return "Tarım"
    return "Diğer"


def tapu_group(v) -> str:
    s = _norm(v)
    if "hisse" in s:
        return "Hisseli"
    if "mustakil" in s:
        return "Müstakil"
    return "Diğer"


def lc_group(code) -> str:
    try:
        c = int(round(float(code)))
    except (TypeError, ValueError):
        return "diger"
    for g, codes in LC_GROUPS.items():
        if c in codes:
            return g
    return "diger"


# ─────────────────────────────── parsing ───────────────────────────────
def parse_number(v, big: bool = False) -> float:
    """Turkish or English number text → float. big=True: prices / areas (3.500 means 3500)."""
    if v is None:
        return np.nan
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v) if np.isfinite(v) else np.nan
    s = re.sub(r"[^0-9.,\-]", "", str(v))
    if not re.search(r"\d", s):
        return np.nan
    if "." in s and "," in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif s.count(",") > 1 or s.count(".") > 1:
        s = s.replace(",", "").replace(".", "")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        tail = s.split(sep)[1]
        s = s.replace(sep, "") if (big and len(tail) == 3) else s.replace(sep, ".")
    try:
        return float(s)
    except ValueError:
        return np.nan


def parse_coord(v):
    """'40.69012, 30.13456' (also with commas, no space or DMS) → (lat, lon) or (nan, nan)."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan, np.nan
    s = str(v).strip()
    dms = re.findall(r"(\d+)°\s*(\d+)['′]\s*([\d.]+)[\"″]?\s*([NSEW])", s)
    if len(dms) == 2:
        vals = []
        for d, m, sec, h in dms:
            x = int(d) + int(m) / 60 + float(sec) / 3600
            vals.append(-x if h in "SW" else x)
        nums = vals
    else:
        nums = [float(t.replace(",", ".")) for t in re.findall(r"-?\d+[.,]\d+", s)]
    if len(nums) != 2:
        return np.nan, np.nan
    a, b = nums
    if 28 <= a <= 31.5 and 40 <= b <= 42:   # written as lon, lat
        a, b = b, a
    return a, b


def parse_date(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return pd.NaT
    if isinstance(v, (pd.Timestamp, datetime)):
        return pd.Timestamp(v)
    return pd.to_datetime(str(v).strip(), dayfirst=True, errors="coerce")


# ─────────────────────────────── projection & sampling ───────────────────────────────
def to_proj(lon, lat):
    from pyproj import Transformer
    t = Transformer.from_crs(C.CRS_GEO, C.CRS_PROJ, always_xy=True)
    return t.transform(np.asarray(lon, float), np.asarray(lat, float))


def to_geo(x, y):
    from pyproj import Transformer
    t = Transformer.from_crs(C.CRS_PROJ, C.CRS_GEO, always_xy=True)
    return t.transform(np.asarray(x, float), np.asarray(y, float))


class Stack:
    """The feature stack (GRID_M cells) held in memory: sample any location without online services."""

    def __init__(self, path=None):
        import rasterio
        path = Path(path or C.FEATURE_STACK)
        with rasterio.open(path) as src:
            self.data = src.read().astype("float32")
            self.transform = src.transform
            self.crs = src.crs
            self.shape = (src.height, src.width)
            names = list(src.descriptions)
        self.bands = names if all(names) else STACK_BANDS[: self.data.shape[0]]
        self.data[self.data <= NODATA + 1] = np.nan
        self.idx = {b: i for i, b in enumerate(self.bands)}

    def rowcol(self, x, y):
        inv = ~self.transform
        col, row = inv * (np.asarray(x, float), np.asarray(y, float))
        return np.floor(row).astype(int), np.floor(col).astype(int)

    def sample(self, x, y) -> pd.DataFrame:
        r, c = self.rowcol(x, y)
        ok = (r >= 0) & (r < self.shape[0]) & (c >= 0) & (c < self.shape[1])
        out = np.full((len(r), len(self.bands)), np.nan, dtype="float32")
        out[ok] = self.data[:, r[ok], c[ok]].T
        return pd.DataFrame(out, columns=self.bands)

    def sample_lonlat(self, lon, lat) -> pd.DataFrame:
        x, y = to_proj(lon, lat)
        return self.sample(np.atleast_1d(x), np.atleast_1d(y))

    def cell_centers(self):
        rows, cols = np.indices(self.shape)
        x, y = self.transform * (cols + 0.5, rows + 0.5)
        return x, y

    def grid_frame(self, mask=None) -> tuple[pd.DataFrame, np.ndarray]:
        """All cells (or the masked ones) as a table of features."""
        if mask is None:
            mask = self.valid_land()
        flat = {b: self.data[i][mask] for i, b in enumerate(self.bands)}
        return pd.DataFrame(flat), mask

    def valid_land(self) -> np.ndarray:
        d = self.data
        m = np.isfinite(d).all(axis=0)
        if "in_aoi" in self.idx:
            m &= d[self.idx["in_aoi"]] == 1
        if "landcover" in self.idx:
            m &= np.round(d[self.idx["landcover"]]) != 80     # open water
        return m


# ─────────────────────────────── model matrix ───────────────────────────────
RS_NUM = ["elevation", "slope", "ndvi", "ndbi", "mndwi", "viirs", "built_share", "built_change", "dist_water"]
DIST_COLS = ["dist_water"] + OSM_LAYERS


def model_columns() -> list[str]:
    return (["log_m2", "emsal", "emsal_yok", "gabari", "gabari_yok"]
            + [f"imar_{g}" for g in IMAR_GROUPS] + [f"tapu_{g}" for g in TAPU_GROUPS]
            + RS_NUM + [f"lc_{g}" for g in list(LC_GROUPS) + ["diger"]] + OSM_LAYERS)


def fill_values(df: pd.DataFrame) -> dict:
    """Medians used for missing values, learnt on the training data and stored with the model."""
    out = {}
    for c in ["emsal", "gabari", "m2"] + RS_NUM + OSM_LAYERS:
        if c in df:
            v = pd.to_numeric(df[c], errors="coerce").median()
            out[c] = float(v) if np.isfinite(v) else 0.0
    return out


def build_X(df: pd.DataFrame, fill: dict) -> pd.DataFrame:
    """Raw columns (imar_grup, tapu_grup, m2, emsal, gabari, stack bands) → model matrix."""
    n = len(df)
    X = pd.DataFrame(index=df.index)
    m2 = pd.to_numeric(df.get("m2", pd.Series(np.nan, index=df.index)), errors="coerce").fillna(fill.get("m2", 500))
    X["log_m2"] = np.log(m2.clip(lower=1))
    for c in ("emsal", "gabari"):
        v = pd.to_numeric(df.get(c, pd.Series(np.nan, index=df.index)), errors="coerce")
        X[f"{c}_yok"] = v.isna().astype(float)
        X[c] = v.fillna(fill.get(c, 0.0))
    imar = df.get("imar_grup", pd.Series(["Diğer"] * n, index=df.index)).fillna("Diğer")
    tapu = df.get("tapu_grup", pd.Series(["Diğer"] * n, index=df.index)).fillna("Diğer")
    for g in IMAR_GROUPS:
        X[f"imar_{g}"] = (imar == g).astype(float)
    for g in TAPU_GROUPS:
        X[f"tapu_{g}"] = (tapu == g).astype(float)
    for c in RS_NUM + OSM_LAYERS:
        X[c] = pd.to_numeric(df.get(c, pd.Series(np.nan, index=df.index)), errors="coerce").fillna(fill.get(c, 0.0))
    lc = df.get("landcover", pd.Series(np.nan, index=df.index)).map(lc_group)
    for g in list(LC_GROUPS) + ["diger"]:
        X[f"lc_{g}"] = (lc == g).astype(float)
    return X[model_columns()].astype("float32")


# ─────────────────────────────── models ───────────────────────────────
MODEL_NAMES = ["Ridge (doğrusal taban)", "Random Forest", "XGBoost", "LightGBM"]


def log_distances(X):
    """Ridge only: log(1 + distance) for the distance columns (a module-level function, so it can be saved)."""
    cols = model_columns()
    di = [cols.index(c) for c in DIST_COLS]
    X = np.array(X, dtype=float, copy=True)
    X[:, di] = np.log1p(np.clip(X[:, di], 0, None))
    return X


def make_model(name: str, params: dict | None = None):
    params = dict(params or {})
    if name.startswith("Ridge"):
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import FunctionTransformer, StandardScaler
        return make_pipeline(FunctionTransformer(log_distances), StandardScaler(), Ridge(**params))
    if name == "Random Forest":
        from sklearn.ensemble import RandomForestRegressor
        return RandomForestRegressor(random_state=C.RANDOM_STATE, n_jobs=-1, **params)
    if name == "XGBoost":
        from xgboost import XGBRegressor
        return XGBRegressor(random_state=C.RANDOM_STATE, n_jobs=2, tree_method="hist", verbosity=0, **params)
    if name == "LightGBM":
        from lightgbm import LGBMRegressor
        return LGBMRegressor(random_state=C.RANDOM_STATE, n_jobs=2, verbose=-1, **params)
    raise ValueError(name)


def spatial_blocks(x, y, size=None) -> np.ndarray:
    size = size or C.BLOCK_SIZE_M
    bx = np.floor(np.asarray(x) / size).astype(int)
    by = np.floor(np.asarray(y) / size).astype(int)
    return bx * 100000 + by


def metrics_tl(y_true_tl, y_pred_tl) -> dict:
    from sklearn.metrics import mean_absolute_error, r2_score
    yt, yp = np.asarray(y_true_tl, float), np.asarray(y_pred_tl, float)
    return {"R2": float(r2_score(yt, yp)),
            "RMSE": float(np.sqrt(np.mean((yt - yp) ** 2))),
            "MAE": float(mean_absolute_error(yt, yp)),
            "MdAPE": float(np.median(np.abs(yp - yt) / yt) * 100),
            "R2_log": float(r2_score(np.log(yt), np.log(yp)))}


def spatial_cv(name, params, X, y_log, groups, n_folds=None):
    """Out-of-fold predictions in TL/m² with blocked folds (Duan smearing inside each fold)."""
    from sklearn.model_selection import GroupKFold
    n_folds = min(n_folds or C.N_FOLDS, len(np.unique(groups)))
    oof = np.full(len(y_log), np.nan)
    for tr, te in GroupKFold(n_splits=n_folds).split(X, y_log, groups):
        m = make_model(name, params).fit(X.iloc[tr], y_log[tr])
        smear = float(np.mean(np.exp(y_log[tr] - m.predict(X.iloc[tr]))))
        oof[te] = np.exp(m.predict(X.iloc[te])) * smear
    return oof


# ─────────────────────────────── bundle / registry ───────────────────────────────
def registry_path() -> Path:
    return C.MODELS_DIR / "registry.json"


def load_registry() -> dict:
    p = registry_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"current": None, "versions": []}


def save_registry(reg: dict):
    registry_path().write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")


def load_bundle(version: str | None = None) -> dict:
    import joblib
    reg = load_registry()
    v = version or reg["current"]
    entry = next(e for e in reg["versions"] if e["version"] == v)
    return joblib.load(C.MODELS_DIR / entry["file"])


def predict_unit(bundle: dict, raw: pd.DataFrame) -> np.ndarray:
    X = build_X(raw, bundle["fill"])
    return np.exp(bundle["model"].predict(X)) * bundle["smear"]


def standard_parcel(listings: pd.DataFrame | None = None) -> dict:
    """Listing attributes given to every grid cell of the land-value map."""
    sp = dict(C.STANDARD_PARCEL)
    if listings is not None and len(listings):
        sub = listings[listings["imar_grup"] == sp["imar_grup"]]
        sub = sub if len(sub) >= 10 else listings
        for k in ("m2", "emsal", "gabari"):
            if sp.get(k) is None:
                v = pd.to_numeric(sub[k], errors="coerce").median()
                sp[k] = float(v) if np.isfinite(v) else None
    return sp


def index_class(idx) -> np.ndarray:
    idx = np.asarray(idx, float)
    out = np.full(idx.shape, "", dtype=object)
    for lo, hi, name in C.INDEX_CLASSES:
        out[(idx >= lo) & (idx < hi)] = name
    return out


def price_label(asking_unit, predicted_unit, tol=None):
    tol = C.PRICE_TOLERANCE if tol is None else tol
    r = asking_unit / predicted_unit
    if r < 1 - tol:
        return "Ucuz", r
    if r > 1 + tol:
        return "Pahalı", r
    return "Makul", r


def is_demo() -> bool:
    p = C.DATA_SOURCE_FILE
    return p.exists() and json.loads(p.read_text(encoding="utf-8")).get("demo", False)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")
