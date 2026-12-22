"""Project settings: paths, study area, team and model options (edit here, nowhere else)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ── project and team (shown in the report, the README and on every page of the app) ──
PROJECT_TITLE_TR = "Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi — İzmit (Kocaeli)"
PROJECT_TITLE_EN = "GIS and Machine-Learning Based Land Valuation System for Decision Support — İzmit, Kocaeli"
COURSE = "BSM419 Coğrafi Bilgi Sistemleri"
UNIVERSITY = "Karabük Üniversitesi, Bilgisayar Mühendisliği Bölümü"
ADVISOR = "Dr. Öğr. Üyesi Sohaib K. M. Abujayyab"
STUDENTS = [  # (name, student number)
    ("Mahmoud M H Abed", "2110205622"),
    ("Ahmad Shadab Nazari", "2110205502"),
    ("Faizullah Faizy", "2010205652"),
]
GITHUB_URL = "https://github.com/mahmoud-abed0/BSM419-Arsa-Degerleme-Izmit"   # fill in after creating it
GEE_URL = "https://code.earthengine.google.com/4e538bf9a6c7eccf8b816d1b9ede5e73"   # 'Get Link' of the GEE script
APP_URL = "https://bsm419-arsa-izmit.streamlit.app"   # Streamlit Community Cloud
ZENODO_DOI = ""         # e.g. "10.5281/zenodo.1234567", after the Zenodo release

# ── study area ──
STUDY_AREA = "İzmit"                     # ilçe (district) of Kocaeli province
PROVINCE = "Kocaeli"
CENTER = (40.85, 29.98)                  # map centre (lat, lon)
BBOX = (29.70, 40.65, 30.30, 41.05)      # lon_min, lat_min, lon_max, lat_max: İzmit with a ~10 km margin
GRID_M = 50                              # cell size of the feature layers and the value map (m), as in the GEE script
CRS_PROJ = "EPSG:32635"                  # UTM 35N, metres (same grid as the GEE export)
CRS_GEO = "EPSG:4326"

# ── input files ──
LISTINGS_DIR = ROOT / "data" / "raw" / "listings"        # members' Excel files (private)
PRIVATE_DIR = ROOT / "data" / "private"                  # ilan_no + URL key (private)
LAYERS_DIR = ROOT / "data" / "layers"
OSM_DIR = ROOT / "data" / "osm"
RS_STACK = LAYERS_DIR / "Izmit_RS_Stack.tif"             # from GEE (11 bands, GRID_M)
S2_RGB = LAYERS_DIR / "Izmit_S2_RGB.tif"                  # from GEE (report figure)
BOUNDARY = LAYERS_DIR / "study_area_boundary.geojson"     # İzmit district, from OpenStreetMap (src/s2_osm_download.py)
FEATURE_STACK = LAYERS_DIR / "features.tif"               # RS + OSM distances (built by src/s3_layers.py)

# ── outputs ──
PROCESSED_DIR = ROOT / "data" / "processed"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"
FIG_DIR = RESULTS_DIR / "figures"
MAP_DIR = RESULTS_DIR / "maps"
TABLE_DIR = RESULTS_DIR / "tables"
APP_DATA_DIR = ROOT / "app" / "data"          # small files the web app reads
DATA_SOURCE_FILE = PROCESSED_DIR / "DATA_SOURCE.json"   # marks demo data

# Dates written in the report (fill in from the GEE Console and your collection log)
S2_DATES = "2026-06-02 – 2026-09-25 (44 scenes on 22 dates, median composite)"
VIIRS_PERIOD = "2025-01 – 2025-12 (monthly median)"

# ── cleaning ──
MIN_UNIT_TL_M2 = 50            # anything cheaper is almost surely a typo
MAX_UNIT_TL_M2 = 250_000
OUTLIER_IQR_K = 3.0            # on log(unit price), per IQR rule

# ── models ──
TARGET = "unit_tl_m2"
RANDOM_STATE = 42
BLOCK_SIZE_M = 2000            # spatial cross-validation blocks (m)
N_FOLDS = 5
TEST_SHARE = 0.20              # share of blocks held out for the final test
PRICE_TOLERANCE = 0.15         # ±15 % → "makul"
FAR_FROM_LISTING_M = 3000      # cells farther than this from any listing get a low-confidence warning

# Standard parcel used for the land-value map (every grid cell gets these listing attributes)
STANDARD_PARCEL = {"imar_grup": "Konut", "m2": None, "emsal": None, "gabari": None, "tapu_grup": "Müstakil"}
# None = median of the cleaned listings of that imar group

# Price-index classes (median of the study area = 100)
# İzmit's values span from village fields to the city centre (index ≈ 900), so the top is split further
INDEX_CLASSES = [(0, 50, "Çok düşük"), (50, 80, "Düşük"), (80, 120, "Orta"), (120, 200, "Yüksek"),
                 (200, 400, "Çok yüksek"), (400, 800, "Aşırı yüksek"), (800, 1e9, "En yüksek")]
