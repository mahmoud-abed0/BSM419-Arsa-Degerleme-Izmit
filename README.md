# Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi — İzmit (Kocaeli)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25541552.svg)](https://doi.org/10.5281/zenodo.25541552)

**GIS and machine-learning based land valuation system for decision support — İzmit district, Kocaeli, Türkiye**

| | |
|---|---|
| **Ders / Course** | BSM419 / CME434 Coğrafi Bilgi Sistemleri — Karabük Üniversitesi, Bilgisayar Mühendisliği Bölümü |
| **Öğrenciler / Students** | Mahmoud M H Abed (2110205622) · Ahmad Shadab Nazari (2110205502) · Faizullah Faizy (2010205652) |
| **Danışman** | Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab |
| **GEE betiği / GEE script** | https://code.earthengine.google.com/4e538bf9a6c7eccf8b816d1b9ede5e73 (same code as `gee/izmit_arsa_features_gee.js`) |
| **Web uygulaması / Hosted app** | **https://bsm419-arsa-izmit.streamlit.app** |
| **Zenodo DOI** | https://doi.org/10.5281/zenodo.25541552 (all versions · v1.0.0: [10.5281/zenodo.25541553](https://doi.org/10.5281/zenodo.25541553)) |
| **Belgeler / Docs** | Kullanım kılavuzu: [sayfa 1–4](docs/kilavuz_sayfa_1-4.md) · [sayfa 5–8](docs/kilavuz_sayfa_5-8.md) — Katkılar: [Mahmoud](docs/katki_mahmoud.md) · [Ahmad](docs/katki_ahmad.md) · [Faizullah](docs/katki_faizullah.md) |

The system predicts land value (TL/m²) and a price index (study-area median = 100) for every 50 m cell of the
İzmit district (ilçe) of Kocaeli from manually collected "Satılık Arsa" listings, Google Earth Engine remote-sensing layers and
OpenStreetMap accessibility, and serves it as a web GIS decision support system for land buyers, valuers,
municipalities and planners.

> ⚠️ Results are guidance only and are **not** an official appraisal by a licensed valuer. They are based on
> asking prices, not transaction prices.

## What is inside

| Step | File | Output |
|---|---|---|
| Sentinel-2 RGB (with image dates) and 10 remote-sensing / terrain features (50 m) | `gee/izmit_arsa_features_gee.js` | `data/layers/Izmit_RS_Stack.tif`, `Izmit_S2_RGB.tif` |
| Manual listing collection template | `templates/Izmit_Arsa_Ilanlari_Sablon.xlsx` | one Excel file per member (private) |
| 1. Merge, clean, `unit_tl_m2 = Fiyat / m²` | `src/s1_listings.py` | `data/processed/value_points.csv`, `value_points.geojson` |
| 2. OpenStreetMap layers and the İzmit boundary (run once, Overpass API) | `src/s2_osm_download.py` | `data/osm/*.geojson`, `data/layers/study_area_boundary.geojson` |
| 3. OSM distance rasters + 18-band feature stack | `src/s3_layers.py` | `data/layers/features.tif` |
| 4. Spatial regression dataset | `src/s4_dataset.py` | `value_points.gpkg/.shp`, `regression_dataset.csv`, `data_dictionary.md` |
| 5. Global Moran's I and LISA | `src/s5_spatial_autocorr.py` | `results/tables/morans_i.json`, `results/figures/lisa_map.png` |
| 6. Ridge baseline, Random Forest, XGBoost, LightGBM — tuning, spatial block CV (R², RMSE in TL/m²), SHAP | `src/s6_train.py` | `results/tables/model_comparison.csv`, `models/model_v1.joblib` |
| 7. Land-value map and price index (50 m grid), mahalle index table | `src/s7_value_map.py` | `results/maps/*.tif`, `results/figures/*.png`, `results/tables/mahalle_index.csv` |
| Web DSS | `app/streamlit_app.py` | hosted on Streamlit Community Cloud: https://bsm419-arsa-izmit.streamlit.app |
| Report | `src/make_report.py` | `report/BSM419_Final_Report_Arsa_Degerleme.docx` |
| Notebook | `Arsa_Degerleme_Notebook.ipynb` | the same steps with tables and figures |

**22 features:** imar durumu, emsal, gabari, parsel alanı (m²), tapu durumu · elevation, slope, NDVI, NDBI, MNDWI,
VIIRS night lights, land cover, built-up share, built-up change 2010→2020, distance to water · distance to city / town
centre, main road, transit stop, school, hospital, park and coast. Source, date and resolution of each:
`data/processed/data_dictionary.md`.

**Web application pages:** map and value (click anywhere) · reasonable-price check (cheap / reasonable / expensive,
±15 %) · search by budget, area and zoning · filter by zoning and value class · scenarios (change emsal, add a
transit station / park / school / hospital) · price index map · upload new listings (CSV / GeoJSON, validated) and
re-train with model versions and before/after accuracy · downloads. Every page shows the title, the students and the
advisor. The backend is self-contained: no Earth Engine, Google Maps or other data API is called while the app runs;
the OpenStreetMap background map is optional.

## Data policy

Raw listings are **not** published: the repository and Zenodo are public, and republishing a copy of a site's
listings carries more risk than viewing them. Only the variables the model needs are published (coordinates,
price, m², imar, emsal, gabari, tapu, date) in `data/processed/`. Listing numbers and URLs are kept in the private
appendix of the report (`report/Private_Appendix_Listings.docx`, not in this repository). Seller names and phone
numbers were never recorded. Listings were collected by hand; no scraper or bot was used.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python run_all.py                 # steps 1–7 (step 2 needs the internet once)
streamlit run app/streamlit_app.py
python src/make_report.py         # report + private appendix
```

With only this repository (no private listings), run steps 3–7 and the app:
`python src/s3_layers.py && python src/s4_dataset.py && python src/s5_spatial_autocorr.py && python src/s6_train.py && python src/s7_value_map.py`.

To try everything before the real data exists: `python tools/make_demo_data.py` builds **synthetic** demo inputs
(the app then shows a red DEMO banner); `python tools/make_demo_data.py --clean` removes them.

## Data sources and licences

Copernicus Sentinel-2 L2A (ESA) · SRTM GL1 (USGS/NASA) · VIIRS DNB monthly (NOAA/EOG) · ESA WorldCover 2021 v200
(CC BY 4.0) · JRC GHSL GHS-BUILT-S R2023A · © OpenStreetMap contributors (ODbL 1.0; layers and the İzmit boundary) · listing
websites (manual collection, terms of use respected). Code: MIT licence (`LICENSE`).

## How to cite

Abed, M. M. H., Nazari, A. S., & Faizy, F. (2026). *Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme
Sistemi — İzmit (Kocaeli)* (Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab) [Software]. Zenodo.
https://doi.org/10.5281/zenodo.25541552
