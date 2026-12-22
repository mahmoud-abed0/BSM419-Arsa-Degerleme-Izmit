"""Build the final report (Word) from the results, and the private appendix with the listing URLs.

    python src/make_report.py                 # report/BSM419_Final_Report_Arsa_Degerleme.docx
                                              # report/Private_Appendix_Listings.docx (NOT for GitHub)
    python src/make_report.py --allow-demo    # preview on demo data (marked DEMO everywhere)

Screenshots of the web app: put them in report/screenshots/ with the names in SCREENSHOTS.
Every number in the text is read from results/ — nothing is typed by hand.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date

import numpy as np
import pandas as pd
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from common import C, FEATURES, is_demo, load_registry

NAVY = RGBColor(0x1B, 0x49, 0x65)
REPORT = C.ROOT / "report" / "BSM419_Final_Report_Arsa_Degerleme.docx"
PRIVATE = C.ROOT / "report" / "Private_Appendix_Listings.docx"
SHOTS = C.ROOT / "report" / "screenshots"
SCREENSHOTS = [
    ("01_harita.png", "Map and value page: click anywhere for the predicted TL/m², or on a listing for its details"),
    ("02_fiyat_kontrolu.png", "Reasonable-price check for buyers (cheap / reasonable / expensive, ±15 %)"),
    ("03_arama.png", "Search by budget, area and zoning, best-value listings on the map"),
    ("04_filtre.png", "Filtering and visualising listings and predictions by zoning and value class"),
    ("05_senaryo.png", "Scenario: a new transit station and the change in predicted values"),
    ("06_endeks.png", "Land price index map (study-area median = 100) with mahalle medians"),
    ("07_yukleme.png", "Uploading new listings, validation and model update with version history"),
    ("08_model.png", "Model comparison, SHAP explanation and downloads"),
]


# ─────────────────────────────── docx helpers ───────────────────────────────
class R:
    def __init__(self, demo: bool):
        self.doc = Document()
        self.fig = 0
        self.tab = 0
        self.demo = demo
        st = self.doc.styles["Normal"]
        st.font.name = "Calibri"
        st.font.size = Pt(10.5)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        for lvl, size in ((1, 15), (2, 12.5), (3, 11)):
            h = self.doc.styles[f"Heading {lvl}"]
            h.font.name, h.font.size, h.font.color.rgb, h.font.bold = "Calibri", Pt(size), NAVY, True
        sec = self.doc.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = Cm(2.0)
        sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.8)
        sec.different_first_page_header_footer = True
        hp = sec.header.paragraphs[0]
        hp.text = f"{C.COURSE} — Final Project Report" + ("   [DEMO DATA — NOT REAL]" if demo else "")
        hp.runs[0].font.size, hp.runs[0].font.color.rgb = Pt(8), RGBColor(0x66, 0x66, 0x66)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = fp.add_run(f"Karabük University · {C.STUDY_AREA} Land Valuation DSS · Page ")
        run.font.size = Pt(8)
        self._field(fp, "PAGE")

    def _field(self, p, code):
        r = p.add_run()
        r.font.size = Pt(8)
        for t, txt in (("begin", None), (None, code), ("end", None)):
            if t:
                e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t); r._r.append(e)
            else:
                e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt; r._r.append(e)

    def h(self, text, lvl=1):
        self.doc.add_heading(text, lvl)

    def p(self, text="", bold_prefix=None, italic=False, size=None, align=None):
        para = self.doc.add_paragraph()
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        r = para.add_run(text)
        r.italic = italic
        if size:
            r.font.size = Pt(size)
        if align:
            para.alignment = align
        para.paragraph_format.space_after = Pt(5)
        return para

    def bullets(self, items):
        for it in items:
            para = self.doc.add_paragraph(style="List Bullet")
            if isinstance(it, tuple):
                para.add_run(it[0]).bold = True
                para.add_run(it[1])
            else:
                para.add_run(it)

    def table(self, df: pd.DataFrame, caption: str, fmt: dict | None = None, widths=None, font=8.5, highlight=None):
        self.tab += 1
        cp = self.doc.add_paragraph()
        r = cp.add_run(f"Table {self.tab}. {caption}")
        r.bold, r.font.size = True, Pt(9)
        cp.paragraph_format.keep_with_next = True   # never leave a caption alone at the bottom of a page
        t = self.doc.add_table(rows=1, cols=len(df.columns))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, c in enumerate(df.columns):
            cell = t.rows[0].cells[j]
            cell.text = str(c)
            self._shade(cell, "1B4965")
            run = cell.paragraphs[0].runs[0]
            run.font.bold, run.font.size, run.font.color.rgb = True, Pt(font), RGBColor(255, 255, 255)
        fmt = fmt or {}
        for i, row in enumerate(df.itertuples(index=False)):
            cells = t.add_row().cells
            for j, v in enumerate(row):
                f = fmt.get(df.columns[j])
                txt = (f.format(v) if f and isinstance(v, (int, float, np.integer, np.floating)) and np.isfinite(v)
                       else ("—" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)))
                cells[j].text = txt
                cells[j].paragraphs[0].runs[0].font.size = Pt(font)
                if highlight and highlight(row):
                    self._shade(cells[j], "E0F2FE")
                elif i % 2:
                    self._shade(cells[j], "F4F7FA")
        if widths:
            for row in t.rows:
                for j, w in enumerate(widths):
                    row.cells[j].width = Cm(w)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    @staticmethod
    def _shade(cell, hexcolor):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexcolor)
        tcPr.append(shd)

    def figure(self, path, caption, width=15.5):
        if not path.exists():
            self.p(f"[Figure missing: {path.relative_to(C.ROOT)}]", italic=True)
            return
        self.fig += 1
        para = self.doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.add_run().add_picture(str(path), width=Cm(width))
        cp = self.doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cp.add_run(f"Figure {self.fig}. {caption}")
        r.italic, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(0x44, 0x44, 0x44)

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def tl(v, d=0):
    return f"{v:,.{d}f}"


def load_json(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


# ─────────────────────────────── report ───────────────────────────────
def build(demo: bool):
    T = C.TABLE_DIR
    summ = load_json(T / "collection_summary.json")
    moran = load_json(T / "morans_i.json")
    rmoran = load_json(T / "residual_morans_i.json")
    vmap = load_json(T / "value_map_summary.json")
    osm = load_json(C.OSM_DIR / "osm_meta.json")
    reg = load_registry()
    cur = next(e for e in reg["versions"] if e["version"] == reg["current"])
    comp = pd.read_csv(T / "model_comparison.csv")
    best = comp.sort_values("CV RMSE (TL/m²)").iloc[0]
    shap = pd.read_csv(T / "shap_importance.csv")
    data = pd.read_csv(C.PROCESSED_DIR / "regression_dataset.csv", encoding="utf-8-sig")
    clog = pd.read_csv(T / "cleaning_log.csv") if (T / "cleaning_log.csv").exists() else pd.DataFrame()
    s2_dates = C.S2_DATES or "[S2_DATES in config.py — copy the first and last date from the GEE Console]"
    r = R(demo)
    doc = r.doc

    # cover
    for _ in range(3):
        doc.add_paragraph()
    r.p("KARABÜK ÜNİVERSİTESİ — Bilgisayar Mühendisliği Bölümü", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    r.p(C.COURSE, size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    t = r.p(C.PROJECT_TITLE_TR, size=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    t.runs[0].bold, t.runs[0].font.color.rgb = True, NAVY
    r.p(C.PROJECT_TITLE_EN, italic=True, size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    if demo:
        d = r.p("DEMO DATA — NOT REAL — PREVIEW OF THE REPORT LAYOUT ONLY", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
        d.runs[0].bold, d.runs[0].font.color.rgb = True, RGBColor(0xC0, 0, 0)
    doc.add_paragraph()
    r.p("Final Project Report", size=13, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    for n, no in C.STUDENTS:
        r.p(f"{n} — {no}", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    a = r.p(f"Danışman: {C.ADVISOR}", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    a.runs[0].bold = True
    doc.add_paragraph()
    r.p(f"GitHub: {C.GITHUB_URL or '[GitHub link]'}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    r.p(f"Zenodo DOI: {('https://doi.org/' + C.ZENODO_DOI) if C.ZENODO_DOI else '[Zenodo DOI]'}", size=10,
        align=WD_ALIGN_PARAGRAPH.CENTER)
    r.p(f"Web application: {C.APP_URL or '[Streamlit app URL]'}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    if getattr(C, "GEE_URL", ""):
        r.p(f"Google Earth Engine script: {C.GEE_URL}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    r.p(date.today().strftime("%d %B %Y"), size=11, align=WD_ALIGN_PARAGRAPH.CENTER)
    r.page_break()

    # 1
    r.h("1. Introduction")
    r.p(f"Land buyers in Türkiye often cannot tell whether the asking price of a plot (arsa) is reasonable, and "
        f"municipalities, valuers and planners need a quick, transparent picture of how land value changes across a "
        f"district. This project builds a GIS and machine-learning system that predicts land value (TL/m²) for "
        f"the {C.STUDY_AREA} district (ilçe) of {C.PROVINCE}, maps it as a value surface and a price index, and serves it as a web decision support "
        f"system (DSS). The system answers four questions: what is this location worth, is the asking price reasonable, "
        f"which listings give the best value for a budget, and how would values change if the zoning ratio (emsal) "
        f"changed or a new transit station or park were built.")
    r.p("The work follows the project steps: (1) study area and manual collection of 'Satılık Arsa' listings, "
        "(2) parcel coordinates and listing details, (3) at least 15 features from the listings, Google Earth Engine "
        "and OpenStreetMap, (4) a spatial regression dataset and a test of spatial autocorrelation, (5) at least three "
        "machine-learning models with tuning and spatial cross-validation, (6) a land-value map, (7) the web DSS, and "
        "(8) publication on GitHub and Zenodo with a hosted application.")

    # 2
    r.h("2. Study area and data sources")
    r.p(f"{C.STUDY_AREA} is the central district (ilçe) of {C.PROVINCE} province and the provincial capital, at the "
        f"eastern end of the Gulf of İzmit. It combines a dense urban core along the coast and the D-100 / TEM corridor "
        f"(Yenişehir, Alikahya, Kuruçeşme and the city centre) with rural villages (köyler) in the hills to the north "
        f"and east. The project brief allows a single district as the study area; İzmit has enough 'Satılık Arsa' "
        f"listings and a wide range of land values, from village fields to central commercial plots. The district "
        f"boundary was taken from OpenStreetMap (administrative level 6). Figure {r.fig + 1} shows a recent Sentinel-2 "
        f"true-colour composite, {s2_dates}.")
    r.figure(C.FIG_DIR / "study_area_s2.png", f"Study area: Sentinel-2 L2A true-colour composite of {C.STUDY_AREA}, {s2_dates}.")
    src = pd.DataFrame([
        ("Listings", (", ".join(summ.get("by_site", {})) or "sahibinden.com") + " (manual)", f"{summ.get('ilan_tarihi_min', '')} – {summ.get('ilan_tarihi_max', '')}", "parcel"),
        ("Sentinel-2 L2A", "COPERNICUS/S2_SR_HARMONIZED (GEE)", s2_dates, "10–20 m"),
        ("Elevation, slope", "USGS/SRTMGL1_003 (GEE)", "2000", "30 m"),
        ("Night lights", "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG (GEE)", C.VIIRS_PERIOD, "~460 m"),
        ("Land cover, built-up share, water", "ESA/WorldCover/v200 (GEE)", "2021", "10 m"),
        ("Built-up change", "JRC/GHSL/P2023A/GHS_BUILT_S (GEE)", "2010 → 2020", "100 m"),
        ("Roads, transit, schools, hospitals, parks, centres, coast", "OpenStreetMap (Overpass API)",
         str(osm.get("downloaded", "")), "vector"),
        (f"{C.STUDY_AREA} district boundary", "OpenStreetMap (boundary=administrative, admin_level 6)", str(osm.get("downloaded", "")), "vector"),
    ], columns=["Data", "Source", "Date", "Resolution"])
    r.table(src, "Data sources.", widths=[3.5, 6.5, 4, 2.5])

    # 3
    r.h("3. Listing collection and cleaning")
    r.p(f"'Satılık Arsa' listings in {C.STUDY_AREA} were collected by hand from public real-estate websites; no "
        f"scraper or bot accessed the sites, and their terms of use were followed. First, the search-result pages were "
        f"browsed in a normal web browser and their text was copied by hand; a text tool was used only to arrange the "
        f"copied text into a table (title, price, area, date, neighbourhood). Then each group member opened every "
        f"listing of the neighbourhoods assigned to them, checked the price and area against the listing page, and added "
        f"by hand the details that the result pages do not show: URL, zoning (imar durumu), Kaks (emsal), gabari, deed "
        f"status (tapu durumu), seller type (kimden) and the parcel-centre coordinate, read from the listing's map and "
        f"copied from Google Maps. Seller names and telephone numbers were not recorded. Listings were published between "
        f"{summ.get('ilan_tarihi_min', '?')} and {summ.get('ilan_tarihi_max', '?')} and their details were completed "
        f"between {summ.get('toplama_tarihi_min', '?')} and {summ.get('toplama_tarihi_max', '?')}. "
        f"{summ.get('exact_location_share', 0) * 100:.0f} % of the coordinates come from the listing map (exact); the "
        f"rest are neighbourhood or street centres.")
    r.p(f"The unit price, unit_tl_m2 = price / m², is the target of the models. {summ.get('rows_read', '?')} rows were "
        f"read and {summ.get('listings_clean', '?')} listings remained after cleaning: missing or invalid price, area "
        f"or coordinate, coordinates outside {C.STUDY_AREA}, unit prices outside {C.MIN_UNIT_TL_M2}–"
        f"{C.MAX_UNIT_TL_M2:,} TL/m², duplicates (same listing number, URL, or place, price and area on two sites), and "
        f"outliers by the IQR rule (k = {C.OUTLIER_IQR_K}) on log unit price within each zoning group (Table {r.tab + 1}). "
        f"Listing numbers and URLs are kept only in the private appendix, not on GitHub or Zenodo.")
    def reason_en(t: str) -> str:
        t = str(t)
        for a_, b_ in [("tekrar eden ilan", "duplicate listing"),
                       ("aykırı birim fiyat (imar grubunda log-IQR ×3)", "outlier unit price (log-IQR ×3 within zoning group)"),
                       ("fiyat eksik veya hatalı", "missing or invalid price"), ("m² eksik veya hatalı", "missing or invalid area"),
                       ("koordinat eksik veya", "missing coordinate or outside"), ("çevresi dışında", "area")]:
            t = t.replace(a_, b_)
        return re.sub(r"birim fiyat (.+) dışında", r"unit price outside \1", t)
    rm = pd.DataFrame([(reason_en(k), v) for k, v in summ.get("removed_by_reason", {}).items()],
                      columns=["Reason", "Listings removed"])
    if len(rm):
        r.table(rm, "Listings removed during cleaning.", widths=[11, 4])
    g = data.groupby("imar_grup")["unit_tl_m2"].agg(["count", "median", "min", "max"]).reset_index()
    g.columns = ["Zoning group", "Listings", "Median TL/m²", "Min TL/m²", "Max TL/m²"]
    r.table(g, "Unit price by zoning group (cleaned listings).",
            fmt={"Median TL/m²": "{:,.0f}", "Min TL/m²": "{:,.0f}", "Max TL/m²": "{:,.0f}"})
    bm = pd.DataFrame(list(summ.get("by_member", {}).items()), columns=["Collected by", "Listings"])
    if len(bm):
        r.table(bm, "Listings collected by each member (after cleaning; a listing found by two members is counted once).",
                widths=[8, 4])

    # 4
    r.h("4. Feature engineering")
    r.p("Following earlier hedonic and machine-learning land-valuation studies, 22 features that influence land value "
        f"were prepared (Table {r.tab + 1}): five listing attributes, ten remote-sensing and terrain layers from Google Earth "
        f"Engine" + (f" (script: {C.GEE_URL})" if getattr(C, "GEE_URL", "") else "")
        + f" and seven accessibility distances from OpenStreetMap. The GEE layers were averaged over {C.GRID_M} m cells "
        "(UTM 35N), and the spectral, built-up and night-light layers were then averaged within 500 m of each cell, "
        "so each value describes the neighbourhood of the parcel. OSM distances are the straight-line distance from each "
        f"{C.GRID_M} m cell centre to the nearest feature. All 18 layers are stored in one GeoTIFF in the backend "
        "(data/layers/features.tif), so the web application can compute every feature at any location offline.")
    rows = [(k, *FEATURES[k][:4]) for k in FEATURES]
    ft = pd.DataFrame(rows, columns=["Feature", "Unit", "Source", "Date", "Resolution"])
    ft["Date"] = ft["Date"].replace({"S2 tarihleri": s2_dates, "indirme tarihi": str(osm.get("downloaded", "")),
                                     "ilan tarihi": "listing date"})
    en = {"kategori": "category", "% puan": "% points", "oran": "ratio", "su sınıfı": "water class", "sınıf": "class",
          "İlan (elle toplandı)": "Listing (manual)", "İlan": "Listing", "parsel": "parcel", "aylık": "monthly",
          " ort.": " mean", "(mod)": "(mode)", "tren, tramvay, otogar, iskele": "train, tram, bus terminal, pier"}
    for col in ("Unit", "Source", "Resolution"):
        for a, b in en.items():
            ft[col] = ft[col].astype(str).str.replace(a, b, regex=False)
    r.table(ft, "The 22 features, with source, date and resolution.", widths=[2.8, 1.8, 6.4, 3, 2.8], font=8)
    r.p("Categorical features were one-hot encoded: zoning into five groups (Konut, Ticari, Sanayi, Tarım, Diğer), "
        "deed status into three (Müstakil, Hisseli, Diğer) and land cover into five (tree, grass/shrub, crop, built, "
        "other). Missing emsal and gabari values were replaced by the median of the training data, with a flag column "
        "that tells the model the value was missing; area enters as log(m²).")

    # 5
    r.h("5. Spatial regression dataset and spatial autocorrelation")
    r.p(f"All features were joined to the listing points, one row per listing: value_points.gpkg / value_points.shp "
        f"(points with every attribute), regression_dataset.csv (point_id, latitude, longitude, x, y in EPSG:32635, "
        f"unit_tl_m2 and all feature columns) and data_dictionary.md (name, unit and source of each column). The final "
        f"dataset has {len(data)} listings. In these public files the listing number (ilan_no) is replaced by an "
        f"anonymous point_id, because the project rules say that İlan No and URLs must not be published on GitHub or "
        f"Zenodo; the private appendix links every point_id to its ilan_no and URL.")
    if moran:
        r.p(f"Global Moran's I of log unit price with 8-nearest-neighbour, row-standardised weights is "
            f"I = {moran['I']:.3f} (expected {moran['E_I']:.3f}, z = {moran['z']:.2f}, pseudo p = {moran['p_sim']:.3f}, "
            f"{moran['permutations']} permutations): land values are {'strongly ' if moran['I'] > 0.3 else ''}"
            f"{'clustered in space' if moran['p_sim'] < 0.05 else 'not significantly clustered'}. The LISA map "
            f"(Figure {r.fig + 1}) shows {moran['clusters'].get('HH', 0)} high–high and {moran['clusters'].get('LL', 0)} low–low "
            f"listings at p < 0.05. Because of this autocorrelation, random cross-validation would give optimistic "
            f"scores, so the models are evaluated with spatial block cross-validation.")
    r.figure(C.FIG_DIR / "lisa_map.png", "LISA clusters of log unit price (k = 8, 999 permutations, p < 0.05).", 14)

    # 6
    r.h("6. Model development and evaluation")
    r.p(f"The target is log(unit_tl_m2); predictions are transformed back to TL/m² with Duan's smearing factor and all "
        f"metrics are in TL/m². The study area was divided into {C.BLOCK_SIZE_M / 1000:.0f} km × "
        f"{C.BLOCK_SIZE_M / 1000:.0f} km blocks; {C.TEST_SHARE * 100:.0f} % of the blocks were held out as an "
        f"independent test set. Three machine-learning models — Random Forest, XGBoost and LightGBM — and a Ridge "
        f"regression baseline were trained. Each model was re-trained with several hyper-parameter sets (Table {r.tab + 1}, "
        f"column 'Parameter sets'), every set was scored with {C.N_FOLDS}-fold spatial block cross-validation on the "
        f"training blocks (GroupKFold, so no block is in both training and validation), and the set with the lowest CV "
        f"RMSE was kept and tested on the held-out blocks.")
    ct = comp.drop(columns=["En iyi parametreler"]).rename(columns={
        "Parametre setleri": "Parameter sets", "CV MAE (TL/m²)": "CV MAE", "CV RMSE (TL/m²)": "CV RMSE",
        "Test RMSE (TL/m²)": "Test RMSE", "Test MAE (TL/m²)": "Test MAE", "CV MdAPE (%)": "CV MdAPE %",
        "Test MdAPE (%)": "Test MdAPE %"})
    num = {c: ("{:.3f}" if "R²" in c else "{:,.0f}") for c in ct.columns if c != "Model"}
    r.table(ct, "Model comparison: spatial block CV on the training blocks and the independent test blocks "
                "(RMSE and MAE in TL/m²; MdAPE = median absolute percentage error).", fmt=num, font=7.5,
            highlight=lambda row: row[0] == best["Model"])
    r.p(f"{best['Model']} gave the lowest spatial-CV RMSE ({tl(best['CV RMSE (TL/m²)'])} TL/m², CV R² "
        f"{best['CV R²']:.3f}; test R² {best['Test R²']:.3f}) and was selected. Its tuned parameters were "
        f"{best['En iyi parametreler']}. Re-fitted on all {cur['n_train']} listings, it reaches a spatial-CV R² of "
        f"{cur['cv_r2']:.3f} and an RMSE of {tl(cur['cv_rmse'])} TL/m² (model version {cur['version']}).")
    better_test = comp[(comp["Model"] != best["Model"]) & (comp["Test R²"] > best["Test R²"])]
    if len(better_test):
        o = better_test.sort_values("Test R²", ascending=False).iloc[0]
        r.p(f"{o['Model']} has a higher test R² ({o['Test R²']:.3f}) than {best['Model']}, but the model was chosen on "
            f"spatial cross-validation, as planned before testing. The test set is a single split of a few blocks "
            f"({C.TEST_SHARE * 100:.0f} % of them), so its score depends strongly on which blocks fall into it, while "
            f"the CV score averages {C.N_FOLDS} folds over all training blocks. Choosing the model by its test score "
            f"would also use the test blocks for model selection and make the reported test score optimistic.")
    if rmoran:
        r.p(f"Moran's I of the cross-validation residuals is {rmoran['I']:.3f} (p = {rmoran['p_sim']:.3f}): "
            + ("the model has captured most of the spatial structure of land value." if rmoran["p_sim"] >= 0.05 else
               "some spatial structure remains in the errors, so nearby listings tend to be over- or under-predicted "
               "together; a spatial lag of nearby prices could improve the model in future work."))
    r.figure(C.FIG_DIR / "obs_vs_pred.png", f"Observed vs predicted unit price, spatial block CV ({best['Model']}).", 10)
    top = shap.head(5)["feature"].tolist()
    r.p(f"SHAP values explain how each feature moves the prediction of the best model (Figures {r.fig + 1}–{r.fig + 2}). The five most "
        f"important features are {', '.join(top)}."
        + (" Distance to the nearest park is the strongest feature"
           + (" by a wide margin" if len(shap) > 1 and shap["mean_abs_shap"].iloc[0] > 2 * shap["mean_abs_shap"].iloc[1] else "")
           + ". In the study area, OpenStreetMap "
           "parks lie almost only inside built-up neighbourhoods, so this distance most likely works as a measure of "
           "being inside the urban fabric (listings near a park are urban plots, distant ones are rural fields) rather "
           "than as the value of the park itself." if top and top[0] == "dist_park" else "")
        + (" Larger parcels have a lower unit price (log_m2), as expected for land." if "log_m2" in top else ""))
    r.figure(C.FIG_DIR / "shap_beeswarm.png", f"SHAP summary plot of {best['Model']} (effect on log unit price).", 14)
    r.figure(C.FIG_DIR / "shap_bar.png", "Mean absolute SHAP value of the 15 most important features.", 12)

    # 7
    r.h("7. Land-value mapping")
    sp = load_json(C.APP_DATA_DIR / "overlay_meta.json").get("standard_parcel", {})
    r.p(f"The best model predicted the unit value of every {C.GRID_M} m land cell of {C.STUDY_AREA} "
        f"({vmap.get('cells', 0):,} cells; open water excluded). So that the map shows the effect of location only, "
        f"every cell was valued as the same standard parcel: {sp.get('imar_grup', 'Konut')} zoning, "
        f"{tl(sp.get('m2') or 0)} m², emsal {sp.get('emsal') or '-'}, gabari {sp.get('gabari') or '-'} m and "
        f"{sp.get('tapu_grup', 'Müstakil')} deed (medians of the konut listings). The median predicted value is "
        f"{tl(vmap.get('median_tl_m2', 0))} TL/m². The price index divides each cell by this median and multiplies by "
        f"100. "
        + (f"{vmap.get('share_far_from_listings_pct', 0):.0f} % of the cells are more than "
           f"{C.FAR_FROM_LISTING_M / 1000:g} km from any listing; predictions there are extrapolations and the web "
           f"application warns the user. " if vmap.get("share_far_from_listings_pct", 0) >= 0.5 else
           f"Every land cell lies within {C.FAR_FROM_LISTING_M / 1000:g} km of a listing; the web application still "
           f"warns the user when a clicked point is farther than that from the nearest listing. ")
        + f"A {C.GRID_M} m grid was used: "
        f"the satellite features are averaged to {C.GRID_M} m and their neighbourhood means cover 500 m, so a 30 m grid "
        f"would add little information while making the maps about three times larger for the web application.")
    r.figure(C.FIG_DIR / "land_value_map.png", "Predicted land value (TL/m², log scale) for the standard konut parcel.")
    r.figure(C.FIG_DIR / "price_index_map.png", "Land price index (study-area median = 100).")
    di = T / "mahalle_index.csv"
    dist_tab = None
    if di.exists():
        dist_tab = r.tab + 1
        dt = pd.read_csv(di).rename(columns={"mahalle": "Mahalle", "ilan": "Listings", "medyan_endeks": "Median index",
                                             "medyan_ilan_tl_m2": "Median asking TL/m²",
                                             "medyan_tahmin_tl_m2": "Standard parcel TL/m²"})
        r.table(dt, "Price index by mahalle: median of the map index at the listings of each mahalle (mahalle with at "
                    "least 3 listings) and the median asking price of those listings.",
                fmt={"Median index": "{:.0f}", "Median asking TL/m²": "{:,.0f}", "Standard parcel TL/m²": "{:,.0f}"},
                font=8)

    # 8
    r.h("8. Decision support system")
    r.p("The web GIS application is written in Python with Streamlit and Leaflet (folium). It is designed for land "
        "buyers, valuers, municipalities and planners. Every page shows the project title, the names of all group "
        "members and the advisor, and a note that the results are only guidance and not an official appraisal by a "
        "licensed valuer.")
    r.bullets([
        ("Map and value: ", "click anywhere for the predicted TL/m², total value and index, or on a listing for its details."),
        ("Reasonable-price check: ", f"enter or select a listing (location, m², zoning, asking price); the asking unit price is "
                                     f"compared with the prediction and labelled cheap, reasonable or expensive (±{C.PRICE_TOLERANCE * 100:.0f} %, adjustable). "
                                     "For collected listings the out-of-fold prediction is used, so a listing is never judged by a model that saw its own price."),
        ("Search: ", "listings within a budget, area range and zoning, ranked by asking / predicted price and shown on the map."),
        ("Filter and visualise: ", "listings and the predicted grid by zoning, value class and price label."),
        ("Scenarios: ", "change the emsal of a listing or of the whole map, or add a new transit station, park, school or "
                        "hospital; the distance layer is updated locally and the change in predicted values is mapped."),
        ("Price index map: ", f"each {C.GRID_M} m cell as an index with study-area median = 100, with a clear legend and mahalle medians."),
        ("Upload and update: ", "new listings and feature values as CSV or GeoJSON from a template, with column and coordinate "
                                "validation and clear error messages; re-training, re-prediction and new maps, with the model "
                                "accuracy before and after the update, the model version and date."),
        ("Downloads: ", "valuation results, listings with predictions, and the value and index GeoTIFFs."),
    ])
    r.p("The backend is independent: the trained model, the 18-band feature stack, the listings and every process — "
        "upload, re-training, prediction and map generation — run in the application's own Python backend, on whatever "
        "computer or cloud server hosts it. The application never "
        "calls Google Earth Engine, Google Maps or another data service. The online OpenStreetMap background is an "
        "optional layer that can be switched off; all layers and calculations still work without it.")
    for i, (f, cap) in enumerate(SCREENSHOTS):
        alt = sorted(SHOTS.glob(f[:3] + "*.png")) if SHOTS.exists() else []
        if (SHOTS / f).exists() or alt:
            r.figure(SHOTS / f if (SHOTS / f).exists() else alt[0], f"Web application — {cap}.", 15.5)
        else:
            r.p(f"[Screenshot {f}: {cap}]", italic=True)

    # 9
    r.h("9. Findings and discussion")
    hi = pd.read_csv(di).iloc[0] if di.exists() else None
    lo = pd.read_csv(di).iloc[-1] if di.exists() else None
    r.bullets([
        f"Land value in {C.STUDY_AREA} is spatially clustered (Moran's I = {moran.get('I', float('nan')):.2f}), so "
        f"location features and spatial validation are essential.",
        f"{best['Model']} predicts unit land value with a spatial-CV R² of {best['CV R²']:.2f}; the median error is "
        f"about {best['CV MdAPE (%)']:.0f} % of the price.",
        f"The most influential features are {', '.join(top[:3])}.",
        (f"For the same standard parcel, {hi['mahalle']} has the highest median index ({hi['medyan_endeks']:.0f}) and "
         f"{lo['mahalle']} the lowest ({lo['medyan_endeks']:.0f}) (Table {dist_tab})." if hi is not None else
         "Mahalle medians could not be computed."),
    ])
    r.h("Limitations", 2)
    r.bullets([
        "Asking prices are not transaction prices: sellers usually ask more than the final price, so the map shows the "
        "asking-price level of the market.",
        (f"{(1 - summ.get('exact_location_share', 1)) * 100:.0f} % of the coordinates are approximate (neighbourhood "
         f"or street centre), because many listing maps show only an approximate location; " if
         summ.get("exact_location_share", 1) < 0.95 else "Some coordinates are approximate (neighbourhood or street "
         "centre) and ") + "some listings may be placed a few hundred "
        "metres from the true parcel.",
        "Listings are denser in some neighbourhoods than in others (forests have none); values far from listings are "
        "extrapolations.",
        "OpenStreetMap completeness varies between neighbourhoods, and the distances are straight-line, not travel time.",
        "Tree models respond to distance features in steps, so around an isolated facility (for example a park in a "
        "rural area) the value map shows circular edges. These circles mark where the model extrapolates from few "
        "listings; they are not real value boundaries.",
        "The listings come from a short period; with high inflation the TL values age quickly and the model should be "
        "re-trained with new listings (supported by the application).",
    ])

    # 10
    r.h("10. Links")
    r.bullets([("GitHub repository: ", C.GITHUB_URL or "[link]"),
               ("Zenodo archive (DOI): ", ("https://doi.org/" + C.ZENODO_DOI) if C.ZENODO_DOI else "[DOI]"),
               ("Hosted web application: ", C.APP_URL or "[link]")]
              + ([("Google Earth Engine script: ", C.GEE_URL + " (also gee/izmit_arsa_features_gee.js in the repository)")]
                 if getattr(C, "GEE_URL", "") else []))

    r.h("References")
    for ref in [
        "Breiman, L. (2001). Random forests. Machine Learning, 45(1), 5–32.",
        "Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. Proc. 22nd ACM SIGKDD, 785–794.",
        "Ke, G., et al. (2017). LightGBM: A highly efficient gradient boosting decision tree. NeurIPS 30.",
        "Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. NeurIPS 30.",
        "Anselin, L. (1995). Local indicators of spatial association—LISA. Geographical Analysis, 27(2), 93–115.",
        "Roberts, D. R., et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or "
        "phylogenetic structure. Ecography, 40(8), 913–929.",
        "Rosen, S. (1974). Hedonic prices and implicit markets. Journal of Political Economy, 82(1), 34–55.",
        "Duan, N. (1983). Smearing estimate: a nonparametric retransformation method. JASA, 78(383), 605–610.",
        "Gorelick, N., et al. (2017). Google Earth Engine: Planetary-scale geospatial analysis for everyone. Remote "
        "Sensing of Environment, 202, 18–27.",
        "Zanaga, D., et al. (2022). ESA WorldCover 10 m 2021 v200. Zenodo. https://doi.org/10.5281/zenodo.7254221",
        "Pesaresi, M., & Politis, P. (2023). GHS-BUILT-S R2023A. European Commission, JRC.",
        "Elvidge, C. D., et al. (2017). VIIRS night-time lights. Int. J. Remote Sensing, 38(21), 5860–5879.",
        "OpenStreetMap contributors (2026). OpenStreetMap. https://www.openstreetmap.org (ODbL 1.0).",
    ]:
        para = doc.add_paragraph(ref)
        para.paragraph_format.left_indent, para.paragraph_format.first_line_indent = Cm(0.8), Cm(-0.8)
        para.runs[0].font.size = Pt(9)
    r.p("Note: the private appendix with the listing numbers and URLs is delivered separately to the advisor and is not "
        "published on GitHub or Zenodo.", italic=True, size=9)
    REPORT.parent.mkdir(exist_ok=True)
    doc.save(REPORT)
    print(f"  → {REPORT.relative_to(C.ROOT)}")


def private_appendix(demo: bool):
    p = C.PRIVATE_DIR / "listings_private.csv"
    if not p.exists():
        return
    d = pd.read_csv(p, encoding="utf-8-sig")
    r = R(demo)
    sec = r.doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(1.5)
    r.h("Private appendix — listing references (not for publication)")
    r.p(f"{C.PROJECT_TITLE_TR} · {', '.join(n for n, _ in C.STUDENTS)} · Danışman: {C.ADVISOR}")
    r.p("Listing numbers and URLs of the cleaned listings, as required for reference. This appendix is not "
        "published on GitHub or Zenodo.", italic=True)
    d["ilan_tarihi"] = pd.to_datetime(d["ilan_tarihi"]).dt.strftime("%Y-%m-%d")
    t = d[["point_id", "ilan_no", "site", "ilan_tarihi", "ilce", "imar_durumu", "m2", "fiyat_tl", "toplayan", "url"]]
    r.table(t, "Cleaned listings with listing number and URL.", fmt={"m2": "{:,.0f}", "fiyat_tl": "{:,.0f}"}, font=7,
            widths=[1.4, 2.2, 2.4, 2, 1.8, 2.2, 1.4, 2.2, 3, 8])
    r.doc.save(PRIVATE)
    print(f"  → {PRIVATE.relative_to(C.ROOT)}  (private: do NOT upload to GitHub)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-demo", action="store_true")
    a = ap.parse_args()
    demo = is_demo()
    if demo and not a.allow_demo:
        raise SystemExit("The results come from DEMO data. Run the pipeline on the real listings first "
                         "(or use --allow-demo for a layout preview).")
    print("Report")
    build(demo)
    private_appendix(demo)
