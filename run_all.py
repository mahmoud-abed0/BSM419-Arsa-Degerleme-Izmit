"""Run the whole pipeline in order (steps 1–7). Step 2 needs the internet once (OpenStreetMap).

    python run_all.py              # all steps
    python run_all.py --skip-osm   # OSM layers already in data/osm/
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["s1_listings", "s2_osm_download", "s3_layers", "s4_dataset", "s5_spatial_autocorr", "s6_train", "s7_value_map"]

if __name__ == "__main__":
    have_osm = (ROOT / "data/osm/roads.geojson").exists() and (ROOT / "data/layers/study_area_boundary.geojson").exists()
    skip = {"s2_osm_download"} if "--skip-osm" in sys.argv or have_osm else set()
    for s in STEPS:
        if s in skip:
            print(f"(skipping {s}: data/osm/ already has the layers; delete them to download again)")
            continue
        r = subprocess.run([sys.executable, str(ROOT / "src" / f"{s}.py")], cwd=ROOT / "src")
        if r.returncode:
            sys.exit(f"Step {s} failed.")
    print("\nDone. Start the web app with:  streamlit run app/streamlit_app.py")
