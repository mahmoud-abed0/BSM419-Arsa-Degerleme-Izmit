"""Arsa Değerleme Karar Destek Sistemi — İzmit, Kocaeli (BSM419 final projesi).

Run locally:   streamlit run app/streamlit_app.py
Everything (model, layers, prediction, re-training, maps) runs in this backend: no Earth Engine,
Google Maps or other online data service is called. The OpenStreetMap background is optional.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import common as K  # noqa: E402
import config as C  # noqa: E402

st.set_page_config(
    page_title=f"Arsa Değerleme KDS — {C.STUDY_AREA}",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGES = [
    "🗺️ Harita ve değer",
    "💰 Fiyat kontrolü",
    "🔎 İlan arama",
    "🧭 Filtre ve görselleştirme",
    "🧪 Senaryolar",
    "📈 Fiyat endeksi haritası",
    "⬆️ Veri yükleme ve eğitim",
    "📥 Model ve indirmeler",
]
LABEL_COLORS = {"Ucuz": "#059669", "Makul": "#D97706", "Pahalı": "#DC2626"}
from s7_value_map import INDEX_COLORS  # noqa: E402

CLASS_COLORS = dict(zip([c[2] for c in C.INDEX_CLASSES], INDEX_COLORS))
IMAR_CHOICES = [
    "Konut", "Ticari", "Konut + Ticari", "Villa", "Sanayi",
    "Depo & Antrepo", "Tarla", "Bağ & Bahçe", "Zeytinlik", "Turizm", "Belirtilmemiş",
]
TAPU_CHOICES = ["Müstakil Parsel", "Hisseli Tapu", "Tahsis", "Zilliyet", "Belirtilmemiş"]
DISCLAIMER = (
    "Sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme uzmanının (SPK lisanslı) "
    "resmî ekspertiz raporu yerine geçmez. Tahminler ilan (istenen) fiyatlarına dayanır, "
    "gerçekleşen satış fiyatlarına değil."
)


# ─────────────────────────────── UI / CSS theme ───────────────────────────────
def inject_css():
    st.markdown(
        """
        <style>
        /* System fonts only: the app loads nothing from font or map services (OSM background is optional) */
        html, body, [class*="css"] {
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, 'Helvetica Neue', Arial, sans-serif;
        }
        header[data-testid="stHeader"] {
            background: rgba(248, 250, 252, 0.85) !important;
            height: 2.6rem !important;
            backdrop-filter: blur(6px);
        }
        .block-container {
            padding-top: 2.75rem !important;   /* just below the 2.6rem top bar */
            padding-bottom: 2.2rem !important;
            max-width: 1460px;
        }
        /* Hide default Streamlit deploy bar clutter during screenshots */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}

        /* Hero Banner */
        .hero-card {
            background: linear-gradient(135deg, #0F172A 0%, #134E4A 58%, #0F766E 100%);
            color: #F8FAFC;
            padding: 0.7rem 1.3rem;
            border-radius: 12px;
            margin-top: 0;
            margin-bottom: 0.45rem;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.08);
        }
        .hero-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
        }
        .hero-page {
            font-size: 0.8rem;
            font-weight: 700;
            color: #0F172A;
            background: #99F6E4;
            border-radius: 999px;
            padding: 0.1rem 0.7rem;
            white-space: nowrap;
        }
        .hero-kicker {
            font-size: 0.68rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #99F6E4;
            margin-bottom: 0.12rem;
        }
        .hero-title {
            font-size: 1.18rem;
            font-weight: 800;
            line-height: 1.22;
            margin: 0 0 0.28rem 0;
            color: #FFFFFF;
        }
        .hero-meta {
            font-size: 0.79rem;
            color: #E2E8F0;
            line-height: 1.4;
        }
        .hero-meta b {
            color: #FFFFFF;
            font-weight: 600;
        }

        /* Disclaimer bar */
        .disclaimer-bar {
            background: #FFFBEB;
            border: 1px solid #FDE68A;
            border-left: 5px solid #D97706;
            color: #78350F;
            border-radius: 10px;
            padding: 0.36rem 0.85rem;
            font-size: 0.76rem;
            margin-bottom: 0.5rem;
            line-height: 1.35;
        }

        /* Section Title */
        .section-heading {
            font-size: 1.08rem;
            font-weight: 800;
            color: #0F172A;
            margin: 0.1rem 0 0.1rem 0;
            padding-bottom: 0.25rem;
            border-bottom: 2px solid #E2E8F0;
        }

        /* KPI Cards */
        [data-testid="stMetric"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 0.8rem 0.95rem !important;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.78rem !important;
            font-weight: 600 !important;
            color: #64748B !important;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.45rem !important;
            font-weight: 800 !important;
            color: #0F172A !important;
        }

        /* Compact KPI grid (map page side panel) */
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 8px;
            margin: 0.15rem 0 0.55rem 0;
        }
        .kpi {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.45rem 0.7rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }
        .kpi-l { font-size: 0.72rem; font-weight: 600; color: #64748B; }
        .kpi-v {
            font-size: 1.12rem; font-weight: 800; color: #0F172A;
            white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }

        /* Info/Summary Mini Strip */
        .mini-panel {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            margin-bottom: 0.75rem;
        }
        .mini-panel-title {
            font-size: 0.82rem;
            font-weight: 700;
            color: #0F766E;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 0.35rem;
        }

        /* Legend chips */
        .legend-row {
            display: flex;
            flex-wrap: wrap;
            gap: 6px 12px;
            align-items: center;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.45rem 0.75rem;
            margin-top: 0.45rem;
            font-size: 0.77rem;
            color: #334155;
        }
        .legend-chip {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            font-weight: 500;
        }
        .legend-swatch {
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 3px;
            border: 1px solid rgba(15, 23, 42, 0.15);
        }

        /* Pro Sidebar Navigation (hidden radio dots + active emerald pill) */
        section[data-testid="stSidebar"] {
            background: #E9EEF3 !important;
            border-right: 1px solid #CBD5E1;
            min-width: 280px !important;
            max-width: 280px !important;
        }
        /* compact sidebar: everything (pages, OSM switch, names, GitHub link) fits without scrolling */
        [data-testid="stSidebarHeader"] {
            height: 2.5rem !important;
            min-height: 2.5rem !important;
            padding-top: 0.4rem !important;
            padding-bottom: 0 !important;
        }
        [data-testid="stSidebarUserContent"] {
            padding-top: 0 !important;
            padding-bottom: 0.8rem !important;
        }
        section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.55rem !important;
        }
        section[data-testid="stSidebar"] hr {
            margin: 0.35rem 0 !important;
        }
        .sidebar-brand {
            background: linear-gradient(135deg, #0F172A 0%, #134E4A 100%);
            color: #FFFFFF;
            padding: 0.6rem 0.9rem;
            border-radius: 12px;
            margin-bottom: 0.55rem;
            box-shadow: 0 4px 12px rgba(15, 23, 42, 0.10);
        }
        .sidebar-brand-title {
            font-size: 1.02rem;
            font-weight: 800;
            color: #FFFFFF;
            margin: 0;
        }
        .sidebar-brand-sub {
            font-size: 0.74rem;
            color: #99F6E4;
            font-weight: 600;
            margin-top: 0.15rem;
            letter-spacing: 0.02em;
        }
        section[data-testid="stSidebar"] [role="radiogroup"] {
            gap: 0.08rem !important;
        }
        section[data-testid="stSidebar"] [role="radiogroup"] label {
            width: 100% !important;
            border-radius: 9px !important;
            padding: 0.34rem 0.72rem !important;
            margin: 0 !important;
            border: 1px solid transparent !important;
            transition: all 0.15s ease !important;
            font-size: 0.86rem !important;
            font-weight: 500 !important;
            color: #334155 !important;
            cursor: pointer !important;
        }
        /* Hide radio circle dot */
        section[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {
            display: none !important;
        }
        section[data-testid="stSidebar"] [role="radiogroup"] label:hover {
            background: #DCE5EE !important;
            color: #0F172A !important;
        }
        /* Active pill highlight */
        section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
            background: #ECFDF5 !important;
            border: 1px solid #99F6E4 !important;
            border-left: 4px solid #0F766E !important;
            color: #0F766E !important;
            font-weight: 700 !important;
            box-shadow: 0 2px 6px rgba(15, 118, 110, 0.08);
        }
        .sidebar-footer {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.55rem 0.75rem;
            font-size: 0.73rem;
            color: #334155;
            line-height: 1.45;
        }

        /* Map frame rounding */
        iframe[title="streamlit_folium.st_folium"] {
            border-radius: 12px;
            border: 1px solid #CBD5E1;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
        }

        /* Verdict card */
        .verdict-card {
            border-radius: 12px;
            padding: 1rem 1.2rem;
            margin: 0.7rem 0;
            box-shadow: 0 3px 10px rgba(15, 23, 42, 0.06);
        }
        .verdict-badge {
            display: inline-block;
            color: #FFFFFF;
            font-size: 0.82rem;
            font-weight: 700;
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            letter-spacing: 0.03em;
            margin-bottom: 0.45rem;
        }
        .verdict-title {
            font-size: 1.35rem;
            font-weight: 800;
            margin: 0 0 0.35rem 0;
        }
        .verdict-detail {
            font-size: 0.9rem;
            color: #1E293B;
            line-height: 1.55;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────── formatting ───────────────────────────────
def tl(v, d=0) -> str:
    if v is None or not np.isfinite(v):
        return "—"
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def place(r) -> str:
    for k in ("mahalle", "ilce"):
        v = getattr(r, k, None)
        if isinstance(v, str) and v.strip():
            return v
    return "—"


def header(page: str | None = None):
    """Banner (course, page name, title, students, advisor) and disclaimer in one block, so that Streamlit adds
    no gaps between them and the map starts high on the screen."""
    names = " · ".join(f"{n} ({no})" for n, no in C.STUDENTS)
    st.markdown(
        f"""
        <div class="hero-card">
          <div class="hero-top">
            <div class="hero-kicker">{C.COURSE} · {C.UNIVERSITY}</div>
            {f'<div class="hero-page">{page}</div>' if page else ""}
          </div>
          <div class="hero-title">{C.PROJECT_TITLE_TR}</div>
          <div class="hero-meta">
            <b>Öğrenciler:</b> {names} &nbsp;·&nbsp; <b>Danışman:</b> {C.ADVISOR}
          </div>
        </div>
        <div class="disclaimer-bar">⚠️ <b>Yasal Uyarı:</b> {DISCLAIMER}</div>
        """,
        unsafe_allow_html=True,
    )
    if K.is_demo():
        st.error(
            "DEMO VERİSİ: bu uygulama şu anda yapay (gerçek olmayan) ilanlar ve katmanlarla çalışıyor. "
            "Gerçek ilanlar toplanınca `python tools/make_demo_data.py --clean` ve `python run_all.py`."
        )


# ─────────────────────────────── cached data ───────────────────────────────
def current_version() -> str:
    return K.load_registry()["current"]


@st.cache_resource(show_spinner="Katmanlar yükleniyor…")
def get_stack():
    return K.Stack()


@st.cache_resource(show_spinner="Model yükleniyor…")
def get_bundle(version: str):
    return K.load_bundle(version)


@st.cache_resource(show_spinner="Değer ızgarası yükleniyor…")
def get_unit_grid(version: str):
    import rasterio
    with rasterio.open(C.MAP_DIR / "land_value_tl_m2.tif") as src:
        a = src.read(1).astype("float32")
    return a


def get_meta() -> dict:
    return json.loads((C.APP_DATA_DIR / "overlay_meta.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def get_listings(version: str) -> pd.DataFrame:
    from retrain import training_table
    d = training_table()
    cv = C.TABLE_DIR / "cv_predictions.csv"
    if cv.exists():
        d = d.merge(pd.read_csv(cv)[["point_id", "predicted_cv"]], on="point_id", how="left")
    else:
        d["predicted_cv"] = np.nan
    b = get_bundle(version)
    full = K.predict_unit(b, d)
    d["tahmin_tl_m2"] = d["predicted_cv"].fillna(pd.Series(full, index=d.index))
    d["oran"] = d["unit_tl_m2"] / d["tahmin_tl_m2"]
    d["etiket"] = [K.price_label(a, p)[0] for a, p in zip(d["unit_tl_m2"], d["tahmin_tl_m2"])]
    med = get_meta()["median_tl_m2"]
    d["endeks"] = d["tahmin_tl_m2"] / med * 100
    d["deger_sinifi"] = K.index_class(d["endeks"])
    return d


@st.cache_resource(show_spinner=False)
def get_listing_tree(version: str):
    from scipy.spatial import cKDTree
    d = get_listings(version)
    return cKDTree(d[["x", "y"]].to_numpy())


@st.cache_data(show_spinner=False)
def boundary_geojson():
    return json.loads(C.BOUNDARY.read_text(encoding="utf-8")) if C.BOUNDARY.exists() else None


@st.cache_data(show_spinner=False)
def fit_box():
    gj = boundary_geojson()
    if not gj:
        (s_, w_), (n_, e_) = get_meta()["bounds"]
        return [[s_, w_], [n_, e_]]
    pts = []

    def walk(c):
        if isinstance(c[0], (int, float)):
            pts.append(c)
        else:
            for x in c:
                walk(x)

    for f in gj["features"]:
        walk(f["geometry"]["coordinates"])
    a = np.array(pts)
    return [[float(a[:, 1].min()), float(a[:, 0].min())], [float(a[:, 1].max()), float(a[:, 0].max())]]


@st.cache_data(show_spinner=False)
def overlay_array(name: str, version: str):
    from PIL import Image
    return np.array(Image.open(C.APP_DATA_DIR / name))


# ─────────────────────────────── maps ───────────────────────────────
def legend_html(kind: str) -> str:
    """HTML of a map legend: 'value' (TL/m²), 'index' (price-index classes) or 'etiket' (Ucuz / Makul / Pahalı)."""
    if kind == "value":
        from s7_value_map import legend_html_colors
        rows = [(c, tl(v)) for v, c in legend_html_colors(get_meta())][::-1]
        title, rnd = "Arazi değeri (TL/m², log)", "2px"
    elif kind == "index":
        rows = [(CLASS_COLORS[n], f"{n} ({lo:g}–{hi:g})" if hi < 1e8 else f"{n} (> {lo:g})")
                for lo, hi, n in C.INDEX_CLASSES][::-1]
        title, rnd = "Fiyat endeksi (medyan = 100)", "2px"
    else:
        rows = [(c, k) for k, c in LABEL_COLORS.items()]
        title, rnd = f"İlanlar: istenen / tahmin (±%{C.PRICE_TOLERANCE * 100:.0f})", "50%"

    def sw(c):
        return (f'<span style="display:inline-block;width:11px;height:11px;margin-right:5px;vertical-align:-1px;'
                f'background:{c};border:1px solid rgba(15,23,42,.3);border-radius:{rnd}"></span>')
    if kind == "etiket":
        body = "".join(f'<span style="margin-right:9px;white-space:nowrap">{sw(c)}{t}</span>' for c, t in rows)
    else:
        body = "".join(f'<div style="white-space:nowrap">{sw(c)}{t}</div>' for c, t in rows)
    return ('<div style="background:rgba(255,255,255,.93);padding:6px 9px;border-radius:8px;'
            'box-shadow:0 1px 5px rgba(0,0,0,.25);font:11px/1.45 Segoe UI,Arial,sans-serif;color:#0F172A">'
            f'<div style="font-weight:700;margin-bottom:2px">{title}</div>{body}</div>')


def add_map_legend(m, kind: str):
    """Legend drawn inside the map (bottom right), as in a desktop GIS layout; each kind once per map."""
    from branca.element import MacroElement, Template
    done = getattr(m, "_legend_kinds", set())
    if kind in done:
        return
    m._legend_kinds = done | {kind}

    class _Legend(MacroElement):
        _template = Template("""
            {% macro script(this, kwargs) %}
            (function () {
                var c = L.control({position: "bottomright"});
                c.onAdd = function () {
                    var d = L.DomUtil.create("div");
                    d.innerHTML = {{ this.html_json }};
                    L.DomEvent.disableClickPropagation(d);
                    return d;
                };
                c.addTo({{ this._parent.get_name() }});
            })();
            {% endmacro %}
        """)

        def __init__(self, html):
            super().__init__()
            self._name = "Legend"
            self.html_json = json.dumps(html)

    m.add_child(_Legend(legend_html(kind)))


def add_tile_seam_fix(m):
    """Hide the thin lines between OpenStreetMap tiles that browsers can draw at fractional zoom or display
    scaling (125 %, 150 %). Each tile is drawn half a pixel larger so neighbours overlap, and Leaflet's
    'plus-lighter' tile blending is switched off: with it, the overlapping strips would add up to white lines."""
    from branca.element import MacroElement, Template

    class _SeamFix(MacroElement):
        _template = Template("""
            {% macro script(this, kwargs) %}
            (function () {
                if (document.getElementById("tile-seam-fix")) { return; }
                var s = document.createElement("style");
                s.id = "tile-seam-fix";
                s.innerHTML = ".leaflet-container img.leaflet-tile{mix-blend-mode:normal !important;width:256.5px !important;height:256.5px !important}";
                document.head.appendChild(s);
            })();
            {% endmacro %}
        """)

    m.add_child(_SeamFix())


def base_map(overlay: str | None = "value", center=C.CENTER, zoom=11, overlay_img=None, overlay_bounds=None,
             fit=True, legend="auto"):
    import folium
    # zoom_snap 0.25: fit_bounds may use quarter zoom levels, so İzmit fills the frame at any map height
    # (with whole levels only, a slightly too small map halves the size of İzmit)
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True, zoom_snap=0.25)
    if fit:
        m.fit_bounds(fit_box(), padding=(8, 8))
    if st.session_state.get("basemap", True):
        folium.TileLayer("OpenStreetMap", name="OpenStreetMap (çevrimiçi, isteğe bağlı)").add_to(m)
        add_tile_seam_fix(m)
    v = current_version()
    meta = get_meta()
    if overlay in ("value", "index"):
        img = overlay_array("value_overlay.png" if overlay == "value" else "index_overlay.png", v)
        folium.raster_layers.ImageOverlay(
            img, bounds=meta["bounds"], mercator_project=True,
            opacity=0.82 if overlay_img is None else 0.35,
            name="Arazi değeri (TL/m²)" if overlay == "value" else "Fiyat endeksi",
        ).add_to(m)
    if overlay_img is not None:
        folium.raster_layers.ImageOverlay(
            overlay_img, bounds=overlay_bounds or meta["bounds"], mercator_project=True,
            name="Senaryo / filtre katmanı", opacity=0.9,
        ).add_to(m)
    gj = boundary_geojson()
    if gj:
        folium.GeoJson(
            gj, name=f"{C.STUDY_AREA} sınırı",
            style_function=lambda f: {"color": "#0F172A", "weight": 2.0, "fillOpacity": 0},
        ).add_to(m)
    kind = overlay if legend == "auto" else legend
    if kind in ("value", "index"):
        add_map_legend(m, kind)
    return m


def add_listings(m, d: pd.DataFrame, color_by="etiket", radius=5, name="İlanlar"):
    import folium
    fg = folium.FeatureGroup(name=name)
    for r in d.itertuples():
        col = LABEL_COLORS.get(r.etiket, "#555") if color_by == "etiket" else CLASS_COLORS.get(r.deger_sinifi, "#555")
        pop = (
            f"<div style='font-family:Segoe UI,Arial,sans-serif;font-size:12px;line-height:1.45'>"
            f"<b style='font-size:13px;color:#0F172A'>{r.point_id}</b> · {place(r)}<br>"
            f"<b>İmar:</b> {r.imar_durumu}<br>"
            f"<b>Alan / Fiyat:</b> {tl(r.m2)} m² · {tl(r.fiyat_tl)} TL<br>"
            f"<b>İlan:</b> {tl(r.unit_tl_m2)} TL/m² · <b>Tahmin:</b> {tl(r.tahmin_tl_m2)} TL/m²<br>"
            f"<b>Oran:</b> {r.oran:.2f} → <b style='color:{col}'>{r.etiket}</b></div>"
        )
        folium.CircleMarker(
            [r.latitude, r.longitude], radius=radius, color="#0F172A", weight=0.7, fill=True,
            fill_color=col, fill_opacity=0.92, popup=folium.Popup(pop, max_width=270),
            tooltip=f"{r.point_id} ({r.etiket})",
        ).add_to(fg)
    fg.add_to(m)
    add_map_legend(m, "etiket" if color_by == "etiket" else "index")


def show_map(m, key, height=560):
    import folium
    from streamlit_folium import st_folium
    folium.LayerControl(collapsed=True).add_to(m)
    return st_folium(m, key=key, height=height, use_container_width=True,
                     returned_objects=["last_clicked", "last_object_clicked"])


def value_legend():
    from s7_value_map import legend_html_colors
    meta = get_meta()
    chips = "".join(
        f"<span class='legend-chip'><span class='legend-swatch' style='background:{c}'></span>{tl(v)}</span>"
        for v, c in legend_html_colors(meta)
    )
    st.markdown(f"<div class='legend-row'><b>Arazi değeri (TL/m², log):</b> {chips}</div>", unsafe_allow_html=True)


def index_legend():
    chips = "".join(
        f"<span class='legend-chip'><span class='legend-swatch' style='background:{CLASS_COLORS[n]}'></span>"
        f"{n} ({lo:g}–{hi:g})</span>" if hi < 1e8 else
        f"<span class='legend-chip'><span class='legend-swatch' style='background:{CLASS_COLORS[n]}'></span>"
        f"{n} (> {lo:g})</span>"
        for lo, hi, n in C.INDEX_CLASSES
    )
    st.markdown(f"<div class='legend-row'><b>Fiyat endeksi (medyan = 100):</b> {chips}</div>", unsafe_allow_html=True)


def label_legend():
    chips = "".join(
        f"<span class='legend-chip'><span class='legend-swatch' style='border-radius:999px;background:{c}'></span>{k}</span>"
        for k, c in LABEL_COLORS.items()
    )
    st.markdown(
        f"<div class='legend-row'><b>İlanlar (istenen / tahmin ±%{C.PRICE_TOLERANCE*100:.0f}):</b> {chips}</div>",
        unsafe_allow_html=True,
    )


# ─────────────────────────────── valuation ───────────────────────────────
def point_features(lat, lon):
    f = get_stack().sample_lonlat([lon], [lat])
    ok = bool(f["in_aoi"].iloc[0] == 1 and np.isfinite(f.to_numpy()).all() and round(f["landcover"].iloc[0]) != 80)
    return f, ok


def value_at(lat, lon, attrs: dict, overrides: dict | None = None):
    f, ok = point_features(lat, lon)
    if not ok:
        return None
    row = f.copy()
    row["imar_grup"] = K.imar_group(attrs["imar"])
    row["tapu_grup"] = K.tapu_group(attrs["tapu"])
    row["m2"], row["emsal"], row["gabari"] = attrs["m2"], attrs.get("emsal"), attrs.get("gabari")
    for k, v in (overrides or {}).items():
        row[k] = v
    v = current_version()
    unit = float(K.predict_unit(get_bundle(v), row)[0])
    x, y = K.to_proj([lon], [lat])
    dist, _ = get_listing_tree(v).query(np.c_[x, y])
    return {
        "unit": unit, "total": unit * attrs["m2"],
        "index": unit / get_meta()["median_tl_m2"] * 100,
        "dist_listing": float(dist[0]), "features": f,
    }


def attrs_form(prefix: str, defaults: dict | None = None, price=False, fold_optional=False):
    sp = get_bundle(current_version())["standard_parcel"]
    defaults = defaults or {}
    out = {}
    if price:   # the asking price is the key input of the price check, so it comes first
        out["price"] = st.number_input(
            "İstenen fiyat (TL)", 1_000.0, 1e11, float(defaults.get("price") or 5_000_000),
            step=50_000.0, format="%.0f", key=f"{prefix}_price",
        )
    c1, c2, c3 = st.columns(3)
    imar = c1.selectbox(
        "İmar durumu", IMAR_CHOICES,
        index=IMAR_CHOICES.index(defaults.get("imar", "Konut")) if defaults.get("imar", "Konut") in IMAR_CHOICES else 0,
        key=f"{prefix}_imar",
    )
    m2 = c2.number_input("Alan (m²)", 10.0, 1e7, float(defaults.get("m2") or sp.get("m2") or 500), step=50.0,
                         key=f"{prefix}_m2")
    tapu = c3.selectbox("Tapu durumu", TAPU_CHOICES, key=f"{prefix}_tapu")
    # emsal and gabari are optional: on the price-check page they fold away so the verdict stays on screen
    box = st.expander("Emsal ve gabari (isteğe bağlı)") if fold_optional else st.container()
    c4, c5 = box.columns(2)
    em_known = c4.checkbox("Emsal biliniyor", value=defaults.get("emsal") is not None, key=f"{prefix}_emk")
    emsal = c4.number_input("Kaks (emsal)", 0.05, 10.0, float(defaults.get("emsal") or sp.get("emsal") or 1.0),
                            step=0.05, key=f"{prefix}_em", disabled=not em_known)
    gb_known = c5.checkbox("Gabari biliniyor", value=defaults.get("gabari") is not None, key=f"{prefix}_gbk")
    gabari = c5.number_input("Gabari (m)", 1.0, 200.0, float(defaults.get("gabari") or sp.get("gabari") or 9.5),
                             step=0.5, key=f"{prefix}_gb", disabled=not gb_known)
    out.update({
        "imar": imar, "m2": m2, "tapu": tapu,
        "emsal": emsal if em_known else None,
        "gabari": gabari if gb_known else None,
    })
    return out


def confidence_note(dist):
    if dist > C.FAR_FROM_LISTING_M:
        st.warning(f"Güven düşük: en yakın ilan {tl(dist / 1000, 1)} km uzakta; model bu bölgede az veriyle tahmin yapıyor.")
    else:
        st.caption(f"En yakın ilan {tl(dist / 1000, 1)} km uzakta.")


def location_input(key: str, out: dict | None) -> tuple[float, float] | None:
    if out and out.get("last_clicked"):
        new = (out["last_clicked"]["lat"], out["last_clicked"]["lng"])
        if new != st.session_state.get(f"{key}_last"):
            st.session_state[f"{key}_last"] = new
            st.session_state[key] = new
            st.rerun()
    txt = st.text_input("…veya koordinat yazın (enlem, boylam)", key=f"{key}_txt", placeholder="40.76612, 29.94023")
    # a typed coordinate is used once, when it changes, so a later click on the map is not overridden by it;
    # the rerun draws the marker at the typed point at once
    if txt and txt != st.session_state.get(f"{key}_txt_last"):
        st.session_state[f"{key}_txt_last"] = txt
        lat, lon = K.parse_coord(txt)
        if np.isfinite(lat):
            st.session_state[key] = (lat, lon)
            st.rerun()
        else:
            st.error("Koordinat okunamadı. Örnek: 40.76612, 29.94023")
    return st.session_state.get(key)


# ─────────────────────────────── pages ───────────────────────────────
def page_map():
    v = current_version()
    b = get_bundle(v)
    d = get_listings(v)
    meta = get_meta()

    # Map on the left, everything else in the side panel: the whole map is visible without scrolling
    left, right = st.columns([3.05, 1.95], gap="medium")
    with right:
        ov = st.radio("Harita katmanı", ["Arazi değeri", "Fiyat endeksi", "Yok"], horizontal=True, key="map_ov")
        show_l = st.checkbox("İlan noktalarını göster", True, key="map_show")
        slot = st.container()   # click result goes here, at the top of the panel (filled after the map)
        kpis = [("Toplam ilan", f"{len(d):,}".replace(",", ".")), ("Medyan değer (TL/m²)", tl(meta["median_tl_m2"])),
                ("Etkin model", f"{b['name']} {v}"), ("Mekânsal CV R²", f"{b['metrics_cv']['R2']:.3f}")]
        st.markdown("<div class='kpi-grid'>" + "".join(
            f"<div class='kpi'><div class='kpi-l'>{k}</div><div class='kpi-v' title='{val}'>{val}</div></div>"
            for k, val in kpis) + "</div>", unsafe_allow_html=True)
        with st.expander("Parsel özellikleri (tıklanan nokta için)", expanded=False):
            attrs = attrs_form("map")
    with left:
        m = base_map({"Arazi değeri": "value", "Fiyat endeksi": "index"}.get(ov))
        if show_l:
            add_listings(m, d)
        mp = st.session_state.get("map_pt")
        if mp:   # marker at the clicked location (kept between reruns)
            import folium
            folium.Marker(mp, tooltip="Seçilen konum").add_to(m)
        out = show_map(m, "map_main", height=490)
        new = (out["last_clicked"]["lat"], out["last_clicked"]["lng"]) if out and out.get("last_clicked") else None
        if new and new != mp:
            st.session_state["map_pt"] = new
            st.rerun()

    with slot:
        obj = out.get("last_object_clicked") if out else None
        mp = st.session_state.get("map_pt")
        pt = {"lat": mp[0], "lng": mp[1]} if mp else None
        if not (obj or pt):
            st.markdown(
            "<div class='mini-panel'>"
            "<div class='mini-panel-title'>Hızlı Kullanım</div>"
            "<div style='font-size:0.86rem;color:#334155;line-height:1.48'>"
            "Haritada herhangi bir noktaya tıklayarak o konumdaki tahmini <b>TL/m²</b> değerini görün. "
            "Bir ilan noktasına tıkladığınızda ilanın ayrıntıları ve <b>Ucuz / Makul / Pahalı</b> değerlendirmesi açılır."
            "</div></div>",
            unsafe_allow_html=True,
            )
        if obj:
            dd = (d["latitude"] - obj["lat"]) ** 2 + (d["longitude"] - obj["lng"]) ** 2
            if dd.min() < 1e-10:
                r = d.loc[dd.idxmin()]
                col = LABEL_COLORS.get(r.etiket, "#334155")
                st.markdown(
                    f"<div class='mini-panel' style='border-left:5px solid {col};padding:.6rem .85rem'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center'>"
                    f"<span style='font-weight:800;font-size:1rem;color:#0F172A'>İlan {r.point_id} · {place(r)}</span>"
                    f"<span class='verdict-badge' style='background:{col};margin:0'>{r.etiket}</span></div>"
                    f"<div style='font-size:.84rem;color:#334155;line-height:1.5;margin-top:.25rem'>"
                    f"{r.imar_durumu} · {tl(r.m2)} m² · {tl(r.fiyat_tl)} TL<br>"
                    f"İlan <b>{tl(r.unit_tl_m2)} TL/m²</b> · Tahmin <b>{tl(r.tahmin_tl_m2)} TL/m²</b> · "
                    f"oran <b>{r.oran:.2f}</b></div></div>",
                    unsafe_allow_html=True,
                )
                with st.expander("İlanın tüm bilgileri"):
                    st.table(pd.DataFrame({
                    "": ["İmar", "Alan", "Fiyat", "İlan birim fiyatı", "Tahmin (mekânsal CV)",
                         "Oran", "Tapu", "Emsal", "Gabari", "İlan tarihi"],
                    "Değer": [str(r.imar_durumu), f"{tl(r.m2)} m²", f"{tl(r.fiyat_tl)} TL",
                              f"{tl(r.unit_tl_m2)} TL/m²", f"{tl(r.tahmin_tl_m2)} TL/m²",
                              f"{r.oran:.2f}", str(r.tapu_durumu),
                              tl(r.emsal, 2) if pd.notna(r.emsal) else "—",
                              tl(r.gabari, 1) if pd.notna(r.gabari) else "—", str(r.ilan_tarihi)],
                    }).set_index(""))

        if pt:
            res = value_at(pt["lat"], pt["lng"], attrs)
            st.markdown(f"<div class='mini-panel-title' style='margin:.1rem 0 .3rem'>Seçilen konum · "
                        f"{pt['lat']:.5f}, {pt['lng']:.5f}</div>", unsafe_allow_html=True)
            if res is None:
                st.error("Bu nokta çalışma alanının dışında veya su üzerinde.")
            else:
                cells = [("Birim değer", f"{tl(res['unit'])} TL/m²"),
                         (f"Toplam ({tl(attrs['m2'])} m²)", f"{tl(res['total'] / 1e6, 2)} mn TL"),
                         ("Fiyat endeksi", f"{res['index']:.0f}")]
                st.markdown("<div class='kpi-grid' style='grid-template-columns:repeat(3,minmax(0,1fr))'>" + "".join(
                    f"<div class='kpi'><div class='kpi-l'>{k}</div><div class='kpi-v' title='{val}'>{val}</div></div>"
                    for k, val in cells) + "</div>", unsafe_allow_html=True)
                st.caption(
                    f"Değer sınıfı: **{K.index_class([res['index']])[0]}** · {attrs['imar']}, "
                    f"{K.tapu_group(attrs['tapu'])} tapu"
                )
                confidence_note(res["dist_listing"])
                with st.expander("Bu konumdaki öznitelikler (yerel katmanlardan)"):
                    f = res["features"].T.rename(columns={0: "değer"})
                    f["birim"] = [K.FEATURES.get(i, ("",))[0] for i in f.index]
                    st.dataframe(f.round(3), width="stretch")


def page_price_check():
    v = current_version()
    d = get_listings(v)
    # map on the left (as on the first page); mode, tolerance, verdict and form in the side panel
    left, right = st.columns([3.05, 1.95], gap="medium")
    with right:
        mode = st.radio("İlan", ["Yeni ilan girin", "Toplanan bir ilanı seçin"], horizontal=True, key="pc_mode",
                        label_visibility="collapsed")
        tol = st.slider("Tolerans (±%)", 5, 30, int(C.PRICE_TOLERANCE * 100), key="pc_tol") / 100
        st.caption("Oran = istenen / tahmin: 1 − tolerans altı → Ucuz, 1 ± tolerans → Makul, "
                   "1 + tolerans üstü → Pahalı.")
        slot = st.container()   # the verdict, filled after the form
    result = None
    if mode == "Yeni ilan girin":
        with left:
            m = base_map("value", zoom=10)
            loc = st.session_state.get("pc_loc")
            if loc:
                import folium
                folium.Marker(loc, tooltip="Seçilen parsel").add_to(m)
            out = show_map(m, "pc_map", height=490)
        with right:
            loc = location_input("pc_loc", out)
            attrs = attrs_form("pc", price=True, fold_optional=True)
        with slot:
            if loc:
                res = value_at(loc[0], loc[1], attrs)
                if res is None:
                    st.error("Seçilen nokta çalışma alanının dışında veya su üzerinde.")
                else:
                    ask_unit = attrs["price"] / attrs["m2"]
                    lab, ratio = K.price_label(ask_unit, res["unit"], tol)
                    result = {
                        "enlem": loc[0], "boylam": loc[1],
                        **{k: attrs[k] for k in ("imar", "m2", "tapu", "emsal", "gabari")},
                        "istenen_fiyat_tl": attrs["price"], "istenen_tl_m2": ask_unit,
                        "tahmin_tl_m2": res["unit"], "tahmini_toplam_tl": res["total"],
                        "oran": ratio, "etiket": lab, "tolerans": tol,
                        "model": f"{get_bundle(v)['name']} {v}", "en_yakin_ilan_m": res["dist_listing"],
                    }
                    show_verdict(result)
                    confidence_note(res["dist_listing"])
            else:
                st.info("Parselin konumunu haritaya tıklayarak seçin veya aşağıya koordinatını yazın.")
        target = right
    else:
        with left:
            opts = d.sort_values("point_id")
            pid = st.selectbox(
                "İlan", opts["point_id"],
                format_func=lambda p: (
                    lambda r: f"{p} · {place(r)} · {r.imar_durumu} · {tl(r.m2)} m² · {tl(r.fiyat_tl)} TL"
                )(opts.set_index("point_id").loc[p]),
                key="pc_pid",
            )
            r = d.set_index("point_id").loc[pid]
            lab, ratio = K.price_label(r.unit_tl_m2, r.tahmin_tl_m2, tol)
            result = {
                "point_id": pid, "mahalle": place(r), "imar": r.imar_durumu, "m2": r.m2,
                "istenen_fiyat_tl": r.fiyat_tl, "istenen_tl_m2": r.unit_tl_m2,
                "tahmin_tl_m2": r.tahmin_tl_m2, "tahmini_toplam_tl": r.tahmin_tl_m2 * r.m2,
                "oran": ratio, "etiket": lab, "tolerans": tol, "model": f"{get_bundle(v)['name']} {v}",
            }
            st.caption(
                "Toplanan ilanlarda tahmin, o ilan eğitimden çıkarılarak (mekânsal çapraz doğrulama) yapılır; "
                "böylece model ilanın kendi fiyatını ezberlemiş olmaz."
            )
            show_verdict(result)
        target = left
    if result:
        buf = io.StringIO()
        pd.DataFrame([result]).to_csv(buf, index=False)
        target.download_button("Sonucu indir (CSV)", buf.getvalue().encode("utf-8-sig"), "fiyat_kontrolu.csv",
                               "text/csv")


def show_verdict(r):
    col = LABEL_COLORS[r["etiket"]]
    st.markdown(
        f"<div class='verdict-card' style='background:{col}14;border:1px solid {col}55;border-left:8px solid {col}'>"
        f"<span class='verdict-badge' style='background:{col}'>{r['etiket'].upper()}</span>"
        f"<div class='verdict-title' style='color:{col}'>Oran: {r['oran']:.2f}</div>"
        f"<div class='verdict-detail'>"
        f"İstenen: <b>{tl(r['istenen_tl_m2'])} TL/m²</b> ({tl(r['istenen_fiyat_tl'])} TL) · "
        f"Tahmin: <b>{tl(r['tahmin_tl_m2'])} TL/m²</b> ({tl(r['tahmini_toplam_tl'])} TL)<br>"
        f"Makul aralık (±%{r['tolerans']*100:.0f}): "
        f"<b>{tl(r['tahmin_tl_m2'] * (1 - r['tolerans']))} – {tl(r['tahmin_tl_m2'] * (1 + r['tolerans']))} TL/m²</b>"
        f"</div></div>",
        unsafe_allow_html=True,
    )


def page_search():
    v = current_version()
    d = get_listings(v)
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("En fazla bütçe (TL)", 0.0, 1e11, float(np.nanpercentile(d["fiyat_tl"], 60)),
                             step=250_000.0, format="%.0f", key="s_budget")
    lo, hi = c2.slider("Alan (m²)", 0, int(d["m2"].quantile(0.98)) + 1, (0, int(d["m2"].quantile(0.98)) + 1), key="s_m2")
    imar = c3.multiselect("İmar grubu", K.IMAR_GROUPS, default=["Konut", "Ticari"], key="s_imar")
    c4, c5 = st.columns(2)
    mah = c4.multiselect("Mahalle (boş = hepsi)", sorted(d["mahalle"].dropna().astype(str).unique()), key="s_mah")
    only = c5.multiselect("Fiyat etiketi", list(LABEL_COLORS), default=["Ucuz", "Makul"], key="s_lab")
    q = d[(d["fiyat_tl"] <= budget) & d["m2"].between(lo, hi) & d["imar_grup"].isin(imar) & d["etiket"].isin(only)]
    if mah:
        q = q[q["mahalle"].astype(str).isin(mah)]
    q = q.sort_values("oran")
    st.markdown(f"**{len(q)} ilan** ölçütlere uyuyor; en uygun değerliler (istenen / tahmin oranı en düşük) önce.")
    left, right = st.columns([3, 2])
    with left:
        m = base_map("value")
        top = q.head(25)
        add_listings(m, q, radius=4, name="Uyan ilanlar")
        import folium
        for i, r in enumerate(top.itertuples(), start=1):
            folium.Marker(
                [r.latitude, r.longitude], tooltip=f"#{i} {r.point_id} oran {r.oran:.2f}",
                icon=folium.DivIcon(
                    html=f"<div style='font-size:10px;font-weight:700;color:#fff;background:#0F766E;"
                         f"border:1px solid #fff;border-radius:9px;width:19px;height:19px;"
                         f"line-height:17px;text-align:center;box-shadow:0 1px 4px rgba(0,0,0,0.3)'>{i}</div>"
                ),
            ).add_to(m)
        show_map(m, "search_map", height=510)
    with right:
        cols = ["point_id", "mahalle", "imar_durumu", "m2", "fiyat_tl", "unit_tl_m2", "tahmin_tl_m2", "oran", "etiket"]
        st.dataframe(
            q[cols].head(25).rename(columns={"unit_tl_m2": "ilan TL/m²", "tahmin_tl_m2": "tahmin TL/m²"})
            .style.format({"m2": "{:,.0f}", "fiyat_tl": "{:,.0f}", "ilan TL/m²": "{:,.0f}",
                           "tahmin TL/m²": "{:,.0f}", "oran": "{:.2f}"}),
            hide_index=True, height=480,
        )
    st.download_button(
        "Arama sonuçlarını indir (CSV)",
        q[cols + ["latitude", "longitude"]].to_csv(index=False).encode("utf-8-sig"),
        "arama_sonuclari.csv", "text/csv",
    )


def page_filter():
    v = current_version()
    d = get_listings(v)
    classes = [c[2] for c in C.INDEX_CLASSES]
    c1, c2, c3 = st.columns(3)
    imar = c1.multiselect("İmar grubu", K.IMAR_GROUPS, default=K.IMAR_GROUPS, key="f_imar")
    cls = c2.multiselect("Değer sınıfı (tahmin endeksi)", classes, default=classes, key="f_cls")
    lab = c3.multiselect("Fiyat etiketi", list(LABEL_COLORS), default=list(LABEL_COLORS), key="f_lab")
    color_by = st.radio("İlanları renklendir", ["Değer sınıfı", "Fiyat etiketi"], horizontal=True, key="f_col")
    grid_filter = st.checkbox("Tahmin ızgarasında yalnızca seçili değer sınıflarını göster", True, key="f_grid")
    q = d[d["imar_grup"].isin(imar) & d["deger_sinifi"].isin(cls) & d["etiket"].isin(lab)]
    left, right = st.columns([3, 2])
    with left:
        img = bounds = None
        if grid_filter and set(cls) != set(classes):
            img, bounds = filtered_index_overlay(tuple(cls), v)
        m = base_map(("index" if grid_filter else None) if img is None else None, overlay_img=img, overlay_bounds=bounds,
                     legend="index")
        add_listings(m, q, color_by="etiket" if color_by == "Fiyat etiketi" else "sinif")
        show_map(m, "filter_map", height=510)
    with right:
        st.metric("Seçili İlanlar", f"{len(q)} / {len(d)}")
        st.markdown("**İmar grubuna göre medyan birim fiyat (TL/m²)**")
        st.bar_chart(
            q.groupby("imar_grup")[["unit_tl_m2", "tahmin_tl_m2"]].median()
            .rename(columns={"unit_tl_m2": "ilan", "tahmin_tl_m2": "tahmin"}),
            stack=False, color=["#0F766E", "#94A3B8"],
        )
        st.markdown("**Değer sınıfı × fiyat etiketi (ilan sayısı)**")
        st.dataframe(
            pd.crosstab(q["deger_sinifi"], q["etiket"]).reindex([c for c in classes if c in set(q["deger_sinifi"])]),
            width="stretch",
        )
    st.download_button(
        "Filtrelenen ilanları indir (CSV)",
        q.drop(columns=["x", "y"], errors="ignore").to_csv(index=False).encode("utf-8-sig"),
        "filtrelenen_ilanlar.csv", "text/csv",
    )


@st.cache_data(show_spinner="Katman hazırlanıyor…")
def filtered_index_overlay(cls: tuple, version: str):
    from s7_value_map import rgba_index, to_wgs84
    unit = get_unit_grid(version)
    idx = unit / get_meta()["median_tl_m2"] * 100
    keep = np.isin(K.index_class(idx), list(cls))
    i84, bounds = to_wgs84(np.where(keep, idx, np.nan), get_stack())
    return rgba_index(i84), bounds


def page_scenarios():
    kind = st.radio(
        "Senaryo",
        ["Emsal değişikliği", "Yeni toplu taşıma istasyonu / park / okul / hastane"],
        horizontal=True, key="sc_kind",
    )
    if kind == "Emsal değişikliği":
        scenario_emsal()
    else:
        scenario_facility()


def scenario_emsal():
    v = current_version()
    d = get_listings(v)
    b = get_bundle(v)
    st.markdown("Bir ilanın (veya tüm konut alanının) emsali değişseydi tahmini değer nasıl değişirdi?")
    pid = st.selectbox(
        "İlan", d.sort_values("point_id")["point_id"], key="se_pid",
        format_func=lambda p: (
            lambda r: f"{p} · {place(r)} · {r.imar_durumu} · emsal {tl(r.emsal, 2) if pd.notna(r.emsal) else '—'}"
        )(d.set_index("point_id").loc[p]),
    )
    r = d.set_index("point_id").loc[pid]
    cur = float(r.emsal) if pd.notna(r.emsal) else float(b["fill"]["emsal"])
    new = st.slider("Yeni emsal", 0.1, 4.0, min(4.0, round(cur + 0.5, 2)), 0.05, key="se_new")
    row = pd.DataFrame([r.to_dict()])
    before = float(K.predict_unit(b, row)[0])
    row["emsal"] = new
    after = float(K.predict_unit(b, row)[0])
    a1, a2, a3 = st.columns(3)
    a1.metric(f"Emsal {tl(cur, 2)} (TL/m²)", tl(before))
    a2.metric(f"Emsal {tl(new, 2)} (TL/m²)", tl(after), f"{(after / before - 1) * 100:+.1f} %")
    a3.metric("Parsel toplamı farkı (milyon TL)", tl((after - before) * r.m2 / 1e6, 2))
    st.divider()
    st.markdown("**Tüm alan:** standart konut parselinin emsali değişirse haritadaki değerler nasıl değişir?")
    sp = b["standard_parcel"]
    e2 = st.slider("Standart parselin emsali", 0.1, 4.0, float(round((sp.get("emsal") or 1.0) + 0.5, 2)), 0.05, key="se_all")
    if st.button("Haritayı yeniden hesapla", type="primary", key="se_run"):
        from s7_value_map import predict_grid
        with st.spinner("Tüm ızgara yeniden tahmin ediliyor…"):
            g1 = get_unit_grid(v)
            g2 = predict_grid(b, get_stack(), overrides={"emsal": e2})
        ch = (g2 / g1 - 1) * 100
        vals = ch[np.isfinite(ch)]
        c1, c2, c3 = st.columns(3)
        c1.metric("Medyan değişim", f"{np.median(vals):+.1f} %")
        c2.metric("%5–%95 aralığı", f"{np.percentile(vals, 5):+.1f} … {np.percentile(vals, 95):+.1f} %")
        c3.metric("Yeni medyan değer (TL/m²)", tl(np.nanmedian(g2)))
        st.caption(
            f"Standart parsel: emsal {tl(sp.get('emsal') or 0, 2)} → {tl(e2, 2)}. Ağaç modelleri eğitim "
            "verisindeki aralığın dışına çıkamaz: çok yüksek emsal değerlerinde etki sabitlenir."
        )


def scenario_facility():
    v = current_version()
    b = get_bundle(v)
    st_ = get_stack()
    kinds = {
        "Toplu taşıma istasyonu (metro, tramvay, tren)": "dist_transit",
        "Park": "dist_park",
        "Okul": "dist_school",
        "Hastane": "dist_hospital",
    }
    c1, c2 = st.columns([2, 1])
    kind = c1.selectbox("Eklenecek tesis", list(kinds), key="sf_kind")
    radius = c2.slider("Değişimi göster (km yarıçap)", 1, 10, 3, key="sf_rad")
    left, right = st.columns([3, 2])
    loc = st.session_state.get("sf_loc")
    res = st.session_state.get("sf_res")
    with left:
        st.caption("Haritaya tıklayarak yeni tesisin yerini seçin, sonra 'Senaryoyu çalıştır'.")
        img = bounds = None
        if res and res["key"] == (loc, kind, v):
            img, bounds = res["img"], res["bounds"]
        m = base_map("value", overlay_img=img, overlay_bounds=bounds, legend=None)
        if loc:
            import folium
            folium.Marker(loc, tooltip=kind, icon=folium.Icon(color="red", icon="star")).add_to(m)
            folium.Circle(loc, radius=radius * 1000, color="#DC2626", fill=False, weight=1.5).add_to(m)
        out = show_map(m, "sf_map", height=510)
        if img is not None:
            st.markdown(
                "<div class='legend-row'><b>Değişim (%):</b> "
                "<span class='legend-chip'><span class='legend-swatch' style='background:#fee08b'></span>+1%</span>"
                "<span class='legend-chip'><span class='legend-swatch' style='background:#fc8d59'></span>+5%</span>"
                "<span class='legend-chip'><span class='legend-swatch' style='background:#d73027'></span>+15% ve üzeri</span>"
                "<span style='color:#64748B'>(mavi: azalış)</span></div>",
                unsafe_allow_html=True,
            )
    with right:
        if out and out.get("last_clicked"):
            new = (out["last_clicked"]["lat"], out["last_clicked"]["lng"])
            if new != loc:
                st.session_state["sf_loc"] = new
                st.rerun()
        if not loc:
            st.info("Önce haritadan bir konum seçin.")
            return
        st.write(f"**Seçilen konum:** `{loc[0]:.5f}, {loc[1]:.5f}`")
        if not point_features(*loc)[1]:
            st.error("Bu nokta çalışma alanının dışında veya su üzerinde: haritada kara üzerinde bir yer seçin.")
            return
        if st.button("Senaryoyu çalıştır", type="primary", key="sf_run"):
            with st.spinner("Yeni uzaklıklar hesaplanıyor ve değerler yeniden tahmin ediliyor…"):
                st.session_state["sf_res"] = run_facility(b, st_, loc, kinds[kind], radius, (loc, kind, v))
            st.rerun()
        if res and res["key"] == (loc, kind, v):
            s = res["stats"]
            a, bb = st.columns(2)
            a.metric("Etkilenen hücre", tl(s["cells"]), help=f"Yeni tesis en yakın tesis olan {C.GRID_M} m hücreler")
            bb.metric(f"{radius} km içinde ort. değişim", f"{s['mean_r']:+.1f} %")
            a.metric("En büyük artış", f"{s['max']:+.1f} %")
            bb.metric(f"{radius} km içinde ilan", tl(s["n_list"]))
            if len(res["listings"]):
                st.dataframe(res["listings"], hide_index=True, width="stretch")
                st.download_button(
                    "Etkilenen ilanları indir (CSV)",
                    res["listings"].to_csv(index=False).encode("utf-8-sig"),
                    "senaryo_ilanlar.csv", "text/csv",
                )
            st.caption(
                "Öznitelik katmanları arka uçta yerel olarak güncellenir: yeni uzaklık = min(eski uzaklık, "
                "yeni tesise uzaklık). Başka hiçbir öznitelik değişmez."
            )


def run_facility(b, st_, loc, col, radius_km, key):
    from s7_value_map import to_wgs84
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm
    v = current_version()
    x0, y0 = K.to_proj([loc[1]], [loc[0]])
    X, Y = st_.cell_centers()
    dnew = np.hypot(X - x0[0], Y - y0[0]).astype("float32")
    old = st_.data[st_.idx[col]]
    changed = (dnew < old) & st_.valid_land()
    g1 = get_unit_grid(v)
    ch = np.full(st_.shape, np.nan, dtype="float32")
    ch[st_.valid_land()] = 0.0
    if changed.any():
        df, _ = st_.grid_frame(changed)
        sp = b["standard_parcel"]
        for k in ("imar_grup", "tapu_grup", "m2", "emsal", "gabari"):
            df[k] = sp.get(k)
        df[col] = dnew[changed]
        g2 = K.predict_unit(b, df)
        ch[changed] = (g2 / g1[changed] - 1) * 100
    within = (dnew <= radius_km * 1000) & np.isfinite(ch)
    show = np.where(within, ch, np.nan)
    show[np.abs(show) < 0.5] = np.nan
    s84, bounds = to_wgs84(show, st_)
    norm = TwoSlopeNorm(vmin=-15, vcenter=0, vmax=15)
    rgba = plt.get_cmap("RdYlBu_r")(norm(np.nan_to_num(np.clip(s84, -15, 15))))
    rgba[..., 3] = np.where(np.isfinite(s84), 0.85, 0)
    img = (rgba * 255).astype("uint8")
    d = get_listings(v)
    dl = np.hypot(d["x"] - x0[0], d["y"] - y0[0])
    near = d[dl <= radius_km * 1000].copy()
    tab = pd.DataFrame()
    if len(near):
        before = K.predict_unit(b, near)
        near[col] = np.minimum(near[col], dl[near.index])
        after = K.predict_unit(b, near)
        tab = pd.DataFrame({
            "point_id": near["point_id"], "imar": near["imar_durumu"],
            "önce TL/m²": before.round(0), "sonra TL/m²": after.round(0),
            "değişim %": ((after / before - 1) * 100).round(2),
        }).sort_values("değişim %", ascending=False)
    stats = {
        "cells": int(changed.sum()),
        "mean_r": float(np.nanmean(ch[within])) if within.any() else 0.0,
        "max": float(np.nanmax(ch)) if np.isfinite(ch).any() else 0.0,
        "n_list": int(len(near)),
    }
    return {"key": key, "img": img, "bounds": bounds, "stats": stats, "listings": tab}


def page_index():
    v = current_version()
    meta = get_meta()
    left, right = st.columns([3, 2])
    with left:
        m = base_map("index")
        out = show_map(m, "idx_map", height=510)
    with right:
        st.markdown(
            f"<div class='mini-panel'>"
            f"<div class='mini-panel-title'>Endeks Özeti</div>"
            f"<div style='font-size:0.86rem;color:#334155;line-height:1.5'>"
            f"Her <b>{C.GRID_M} m</b> hücre için tahmin edilen birim değer, <b>çalışma alanı medyanı = 100</b> "
            f"olacak şekilde endekslenmiştir.<br>"
            f"Medyan: <b>{tl(meta['median_tl_m2'])} TL/m²</b> ({meta['model']} {meta['version']})<br>"
            f"Standart parsel: <b>{meta['standard_parcel']['imar_grup']}</b> imar, "
            f"<b>{tl(meta['standard_parcel'].get('m2') or 0)} m²</b>, "
            f"<b>{meta['standard_parcel']['tapu_grup']}</b> tapu.</div></div>",
            unsafe_allow_html=True,
        )
        pt = out.get("last_clicked") if out else None
        if pt:
            g = get_unit_grid(v)
            r, c = get_stack().rowcol(*K.to_proj([pt["lng"]], [pt["lat"]]))
            if 0 <= r[0] < g.shape[0] and 0 <= c[0] < g.shape[1] and np.isfinite(g[r[0], c[0]]):
                idx = g[r[0], c[0]] / meta["median_tl_m2"] * 100
                st.metric("Tıklanan hücrenin endeksi", f"{idx:.0f}", K.index_class([idx])[0], delta_color="off")
        dt = C.TABLE_DIR / "mahalle_index.csv"
        if dt.exists():
            t = pd.read_csv(dt)
            st.markdown("**Mahallelere göre medyan endeks** (en az 3 ilan olan mahalleler)")
            st.bar_chart(t.head(25).set_index("mahalle")["medyan_endeks"], horizontal=True, sort="-medyan_endeks",
                         color="#0F766E")
            st.dataframe(
                t.rename(columns={
                    "medyan_endeks": "medyan endeks",
                    "medyan_ilan_tl_m2": "medyan ilan TL/m²",
                    "medyan_tahmin_tl_m2": "standart parsel TL/m²",
                }).style.format({
                    "medyan endeks": "{:.0f}",
                    "medyan ilan TL/m²": "{:,.0f}",
                    "standart parsel TL/m²": "{:,.0f}",
                }),
                hide_index=True, height=320,
            )
        f = C.MAP_DIR / "land_value_index.tif"
        if f.exists():
            st.download_button("Endeks haritasını indir (GeoTIFF)", f.read_bytes(), "arazi_fiyat_endeksi.tif")


def page_upload():
    from retrain import add_uploads, read_upload, retrain, set_current, template_frame, validate
    reg = K.load_registry()
    v = reg["current"]
    b = get_bundle(v)
    k1, k2, k3 = st.columns(3)
    k1.metric("Etkin Model", f"{b['name']} {v}")
    k2.metric("Eğitim İlanı", f"{b['n_train']}")
    k3.metric("Mekânsal CV R² / RMSE", f"{b['metrics_cv']['R2']:.3f} · {tl(b['metrics_cv']['RMSE'])} TL/m²")

    hist = pd.DataFrame(reg["versions"])[["version", "date", "model", "n_train", "cv_r2", "cv_rmse", "note"]]
    st.dataframe(
        hist.rename(columns={
            "version": "sürüm", "date": "tarih", "n_train": "ilan",
            "cv_r2": "CV R²", "cv_rmse": "CV RMSE (TL/m²)", "note": "not",
        }).style.format({"CV R²": "{:.3f}", "CV RMSE (TL/m²)": "{:,.0f}"}),
        hide_index=True,
    )
    st.subheader("1. Şablonu indirin")
    st.download_button("Yeni ilan şablonu (CSV)", template_frame().to_csv(index=False).encode("utf-8-sig"),
                       "yeni_ilan_sablonu.csv", "text/csv")
    st.caption(
        "Gerekli sütunlar: latitude, longitude, imar_durumu, m2, fiyat_tl. İsteğe bağlı: ilan_tarihi, ilce, mahalle, "
        "kaks_emsal, gabari, tapu_durumu. GeoJSON: Point geometri + aynı özellikler."
    )
    st.subheader("2. Dosyayı yükleyin")
    up = st.file_uploader("CSV veya GeoJSON", type=["csv", "geojson", "json"], key="up_file")
    if up is not None:
        try:
            raw = read_upload(up.name, up.getvalue())
        except Exception as e:  # noqa: BLE001
            st.error(f"Dosya okunamadı: {e}")
            return
        valid, errors = validate(raw, get_stack())
        a, bb = st.columns(2)
        a.metric("Satır", len(raw))
        bb.metric("Geçerli", len(valid))
        if errors:
            st.error(
                "Doğrulama hataları:\n\n" + "\n".join(f"- {e}" for e in errors[:50]) +
                (f"\n- … ve {len(errors) - 50} hata daha" if len(errors) > 50 else "")
            )
        if len(valid):
            st.dataframe(valid[["latitude", "longitude", "imar_durumu", "m2", "fiyat_tl", "unit_tl_m2", "mahalle"]],
                         hide_index=True)
            st.subheader("3. Modeli güncelleyin")
            st.caption(
                f"Geçerli {len(valid)} satır eğitim verisine eklenir; {b['name']} aynı parametrelerle yeniden "
                "eğitilir, mekânsal CV ile değerlendirilir, harita ve endeks yeniden üretilir."
            )
            if st.button(f"{len(valid)} ilanı ekle ve modeli yeniden eğit", type="primary", key="up_go"):
                with st.spinner("Yeniden eğitiliyor ve haritalar üretiliyor (birkaç saniye–1 dakika)…"):
                    add_uploads(valid)
                    res = retrain()
                st.cache_resource.clear()
                st.cache_data.clear()
                st.session_state["up_result"] = res
                st.rerun()
    res = st.session_state.get("up_result")
    if res:
        st.success(f"Model güncellendi: {res['before']['version']} → {res['after']['version']}")
        t = pd.DataFrame([res["before"], res["after"]], index=["Güncelleme öncesi", "Güncelleme sonrası"])
        st.dataframe(
            t[["version", "n", "R2", "RMSE", "MAE", "MdAPE"]].rename(columns={
                "version": "sürüm", "n": "ilan", "R2": "CV R²",
                "RMSE": "CV RMSE (TL/m²)", "MAE": "CV MAE (TL/m²)", "MdAPE": "MdAPE (%)",
            }).style.format({
                "CV R²": "{:.3f}", "CV RMSE (TL/m²)": "{:,.0f}",
                "CV MAE (TL/m²)": "{:,.0f}", "MdAPE (%)": "{:.1f}",
            })
        )
        st.caption("Güncellenmiş harita ve endeks tüm sayfalarda kullanılıyor.")
        m = base_map("value")
        add_listings(m, get_listings(current_version()))
        show_map(m, "up_map", height=420)
    st.subheader("Sürüm değiştir")
    vs = [e["version"] for e in reg["versions"]]
    sel = st.selectbox("Model sürümü", vs, index=vs.index(v), key="up_ver")
    if sel != v and st.button(f"{sel} sürümünü etkinleştir", key="up_set"):
        with st.spinner("Harita yeniden üretiliyor…"):
            set_current(sel)
        st.cache_resource.clear()
        st.cache_data.clear()
        st.rerun()
    st.caption(
        "Not: Streamlit Community Cloud'da yüklenen dosyalar uygulama yeniden başlatılınca silinir; kalıcı "
        "güncelleme için yeni ilanları GitHub deposuna ekleyip `python run_all.py` çalıştırın."
    )


def page_model():
    v = current_version()
    b = get_bundle(v)
    k1, k2, k3 = st.columns(3)
    k1.metric("Etkin Model", f"{b['name']} {v}")
    k2.metric("Eğitim Tarihi", b["trained_at"])
    k3.metric("Toplam İlan", f"{b['n_train']}")

    comp = C.TABLE_DIR / "model_comparison.csv"
    if comp.exists():
        t = pd.read_csv(comp)
        st.markdown("**Modellerin karşılaştırılması** (mekânsal blok çapraz doğrulama ve bağımsız test blokları)")
        num = [c for c in t.columns if c not in ("Model", "En iyi parametreler")]
        st.dataframe(
            t.drop(columns=["En iyi parametreler"]).style.format({
                c: "{:,.3f}" if "R²" in c else "{:,.0f}" for c in num
            }),
            hide_index=True,
        )
    mi = C.TABLE_DIR / "morans_i.json"
    if mi.exists():
        g = json.loads(mi.read_text())
        st.markdown(
            f"<div class='mini-panel'>"
            f"<div class='mini-panel-title'>Mekânsal Otokorelasyon (Global Moran's I)</div>"
            f"<div style='font-size:0.95rem;color:#0F172A'>Log birim fiyat (k = 8): "
            f"<b>I = {g['I']:.3f}</b> · <b>z = {g['z']:.2f}</b> · <b>p = {g['p_sim']:.3f}</b></div></div>",
            unsafe_allow_html=True,
        )
    c1, c2 = st.columns(2)
    for col, f, cap in [
        (c1, "shap_beeswarm.png", "SHAP özet grafiği"),
        (c2, "shap_bar.png", "Öznitelik önemi (SHAP)"),
        (c1, "obs_vs_pred.png", "Gözlenen – tahmin (mekânsal CV)"),
        (c2, "lisa_map.png", "LISA kümeleri"),
    ]:
        p = C.FIG_DIR / f
        if p.exists():
            col.image(str(p), caption=cap, width="stretch")

    st.subheader("İndirmeler")
    d = get_listings(v)
    pub = [
        "point_id", "ilan_tarihi", "ilce", "mahalle", "imar_durumu", "m2", "fiyat_tl",
        "unit_tl_m2", "tahmin_tl_m2", "oran", "etiket", "endeks", "deger_sinifi",
        "latitude", "longitude",
    ]
    c1, c2, c3 = st.columns(3)
    c1.download_button("İlanlar + tahminler (CSV)", d[pub].to_csv(index=False).encode("utf-8-sig"), "ilan_tahminleri.csv")
    for col, f, name in [
        (c2, C.MAP_DIR / "land_value_tl_m2.tif", "arazi_degeri_tl_m2.tif"),
        (c3, C.MAP_DIR / "land_value_index.tif", "arazi_fiyat_endeksi.tif"),
    ]:
        if f.exists():
            col.download_button(f"{name} (GeoTIFF)", f.read_bytes(), name)
    if comp.exists():
        c1.download_button("Model karşılaştırma tablosu (CSV)", comp.read_bytes(), "model_karsilastirma.csv")
    vp = C.PROCESSED_DIR / "value_points.geojson"
    if vp.exists():
        c2.download_button("value_points.geojson", vp.read_bytes(), "value_points.geojson")


# ─────────────────────────────── main ───────────────────────────────
def main():
    inject_css()
    with st.sidebar:
        st.markdown(
            f"<div class='sidebar-brand'>"
            f"<div class='sidebar-brand-title'>🗺️ Arsa Değerleme KDS</div>"
            f"<div class='sidebar-brand-sub'>{C.STUDY_AREA} · BSM419 (2026)</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
        page = st.radio("Sayfa", PAGES, key="page", label_visibility="collapsed")
        st.divider()
        st.toggle(
            "Çevrimiçi altlık harita (OSM)", value=True, key="basemap",
            help="İsteğe bağlı arka plan. Kapalıyken de tüm katmanlar ve hesaplar çalışır.",
        )
        st.markdown(
            f"<div class='sidebar-footer'>"
            f"<b>{C.COURSE}</b><br>"
            f"<b>Danışman:</b> {C.ADVISOR}<div style='height:.35rem'></div>"
            + "<br>".join(f"• {n}" for n, _ in C.STUDENTS)
            + (f"<div style='height:.35rem'></div><a href='{C.GITHUB_URL}' target='_blank' style='color:#0F766E;font-weight:600;text-decoration:none'>GitHub deposu ↗</a>" if C.GITHUB_URL else "")
            + (f" · <a href='https://doi.org/{C.ZENODO_DOI}' target='_blank' style='color:#0F766E;font-weight:600;text-decoration:none'>Zenodo DOI ↗</a>" if C.ZENODO_DOI else "")
            + "</div>",
            unsafe_allow_html=True,
        )

    header(page)
    if not K.registry_path().exists():
        st.error("Model bulunamadı: önce `python run_all.py` çalıştırın.")
        return
    {
        PAGES[0]: page_map,
        PAGES[1]: page_price_check,
        PAGES[2]: page_search,
        PAGES[3]: page_filter,
        PAGES[4]: page_scenarios,
        PAGES[5]: page_index,
        PAGES[6]: page_upload,
        PAGES[7]: page_model,
    }[page]()
    st.divider()
    st.caption(
        f"{C.PROJECT_TITLE_TR} · Öğrenciler: {', '.join(n for n, _ in C.STUDENTS)} · Danışman: {C.ADVISOR} · "
        "Veriler: ilanlar (elle toplandı), Sentinel-2, SRTM, VIIRS, ESA WorldCover, GHSL, © OpenStreetMap katkıcıları"
    )


main()