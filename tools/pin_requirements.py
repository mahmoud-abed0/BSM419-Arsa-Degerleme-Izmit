"""Pin requirements.txt to the versions installed in your .venv, so Streamlit Cloud installs the same
versions that trained the saved model (a model saved with one scikit-learn / XGBoost version may not load
in another). Run it once, after `python run_all.py`, before pushing to GitHub:
    python tools/pin_requirements.py
"""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re

p = Path(__file__).resolve().parents[1] / "requirements.txt"
out = []
for line in p.read_text().splitlines():
    m = re.match(r"^([A-Za-z0-9_.\-]+)", line.strip())
    if not m or line.strip().startswith("#"):
        out.append(line)
        continue
    name = m.group(1)
    try:
        out.append(f"{name}=={version(name)}")
    except PackageNotFoundError:
        out.append(line)
p.write_text("\n".join(out) + "\n")
print(p.read_text())
