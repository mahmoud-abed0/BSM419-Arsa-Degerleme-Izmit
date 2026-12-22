"""Writes Arsa_Degerleme_Notebook.ipynb: the whole analysis step by step, with tables and figures."""
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
nb.cells = [
    md("# Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi — İzmit (Kocaeli)\n"
       "**BSM419 / CME434 Coğrafi Bilgi Sistemleri — Karabük Üniversitesi**  \n"
       "Öğrenciler: Mahmoud M H Abed (2110205622), Ahmad Shadab Nazari (2110205502), Faizullah Faizy (2010205652)  \n"
       "**Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab**\n\n"
       "This notebook runs the pipeline step by step (the same code as `run_all.py`) and shows the results. "
       "Raw listings (listing numbers, URLs) are private and are not in the repository; the public "
       "`data/processed/value_points.csv` is enough to run steps 4–7."),
    code("import sys, json\nfrom pathlib import Path\nROOT = Path.cwd()\nsys.path.insert(0, str(ROOT / 'src'))\n"
         "import pandas as pd\nfrom IPython.display import Image, display, Markdown\nimport common as K\nfrom config import *\n"
         "pd.set_option('display.max_columns', 40)"),
    md("## 1. Listings (manual collection → cleaning → unit price)\nNeeds the private Excel files in `data/raw/listings/`; "
       "skip this cell if you only have the public data."),
    code("if any(LISTINGS_DIR.glob('*.xlsx')):\n    import s1_listings; s1_listings.main()\n"
         "print(json.dumps(json.load(open(TABLE_DIR / 'collection_summary.json', encoding='utf-8')), indent=1, ensure_ascii=False))"),
    md("## 2–3. OpenStreetMap layers, İzmit boundary and the 18-band feature stack\nThe GEE layers come from `gee/izmit_arsa_features_gee.js`."),
    code("if not (OSM_DIR / 'roads.geojson').exists() or not BOUNDARY.exists():\n    import s2_osm_download; s2_osm_download.main()\n"
         "import s3_layers; s3_layers.main()"),
    md("## 4. Spatial regression dataset"),
    code("import s4_dataset; s4_dataset.main()\nd = pd.read_csv(PROCESSED_DIR / 'regression_dataset.csv')\nd.describe().T.round(2)"),
    code("display(Markdown((PROCESSED_DIR / 'data_dictionary.md').read_text(encoding='utf-8')))"),
    md("## 5. Spatial autocorrelation — Global Moran's I and LISA"),
    code("import s5_spatial_autocorr; s5_spatial_autocorr.main()\ndisplay(Image(str(FIG_DIR / 'lisa_map.png'), width=700))"),
    md("## 6. Models — tuning with spatial block cross-validation, comparison, SHAP"),
    code("import s6_train; s6_train.main()\npd.read_csv(TABLE_DIR / 'model_comparison.csv')"),
    code("for f in ['obs_vs_pred.png', 'shap_beeswarm.png', 'shap_bar.png']:\n    display(Image(str(FIG_DIR / f), width=650))"),
    md("## 7. Land-value map and price index (median = 100)"),
    code("import s7_value_map; s7_value_map.main()\nfor f in ['land_value_map.png', 'price_index_map.png']:\n"
         "    display(Image(str(FIG_DIR / f), width=800))\npd.read_csv(TABLE_DIR / 'mahalle_index.csv')"),
    md("## 8. Web application\n`streamlit run app/streamlit_app.py` — see the hosted link in README.md."),
]
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, ROOT / "Arsa_Degerleme_Notebook.ipynb")
print("Arsa_Degerleme_Notebook.ipynb written")
