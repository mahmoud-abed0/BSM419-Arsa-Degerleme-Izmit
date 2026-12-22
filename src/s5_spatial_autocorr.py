"""Step 5 — spatial autocorrelation of land value: Global Moran's I and LISA (local Moran).

Weights: k nearest neighbours (k = 8), row-standardised. Significance: 999 random permutations
(conditional permutations for LISA). Variable: log(unit_tl_m2), because prices are right-skewed.
Output: results/tables/morans_i.json, results/tables/lisa.csv, results/figures/lisa_map.png
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from common import C  # noqa: E402

K = 8
PERM = 999
rng = np.random.default_rng(C.RANDOM_STATE)


def knn_weights(xy: np.ndarray, k: int = K) -> np.ndarray:
    _, idx = cKDTree(xy).query(xy, k=k + 1)
    return idx[:, 1:]                       # row-standardised: each neighbour weight = 1/k


def morans_i(z: np.ndarray, nb: np.ndarray) -> float:
    z = z - z.mean()
    lag = z[nb].mean(axis=1)
    return float((z * lag).sum() / (z * z).sum())


def global_moran(v: np.ndarray, nb: np.ndarray) -> dict:
    I = morans_i(v, nb)
    sims = np.array([morans_i(rng.permutation(v), nb) for _ in range(PERM)])
    p = (np.sum(sims >= I) + 1) / (PERM + 1) if I >= sims.mean() else (np.sum(sims <= I) + 1) / (PERM + 1)
    return {"I": I, "E_I": -1 / (len(v) - 1), "z": float((I - sims.mean()) / sims.std()), "p_sim": float(p),
            "k": K, "permutations": PERM, "n": int(len(v))}


def lisa(v: np.ndarray, nb: np.ndarray) -> pd.DataFrame:
    n = len(v)
    z = (v - v.mean()) / v.std()
    lag = z[nb].mean(axis=1)
    Ii = z * lag
    # conditional permutation: keep z_i, draw k other values at random
    others = np.array([np.delete(z, i) for i in range(n)]) if n <= 3000 else None
    p = np.empty(n)
    for i in range(n):
        pool = others[i] if others is not None else np.delete(z, i)
        draws = rng.choice(pool, size=(PERM, nb.shape[1]), replace=True).mean(axis=1) * z[i]
        larger = np.sum(draws >= Ii[i]) if Ii[i] >= 0 else np.sum(draws <= Ii[i])
        p[i] = (larger + 1) / (PERM + 1)
    q = np.where(z > 0, np.where(lag > 0, "HH", "HL"), np.where(lag > 0, "LH", "LL"))
    cl = np.where(p < 0.05, q, "Anlamsız")
    return pd.DataFrame({"Ii": Ii, "lag": lag, "p_sim": p, "cluster": cl})


def plot_lisa(d: pd.DataFrame, out):
    import geopandas as gpd
    fig, ax = plt.subplots(figsize=(10, 6.5), dpi=150)
    if C.BOUNDARY.exists():
        gpd.read_file(C.BOUNDARY).to_crs(C.CRS_PROJ).boundary.plot(ax=ax, color="#555", lw=0.8)
    colors = {"HH": "#d7191c", "LL": "#2c7bb6", "HL": "#fdae61", "LH": "#abd9e9", "Anlamsız": "#d0d0d0"}
    labels = {"HH": "Yüksek–Yüksek (sıcak nokta)", "LL": "Düşük–Düşük (soğuk nokta)", "HL": "Yüksek–Düşük",
              "LH": "Düşük–Yüksek", "Anlamsız": "Anlamlı değil (p ≥ 0.05)"}
    for k in ["Anlamsız", "LL", "LH", "HL", "HH"]:
        s = d[d["cluster"] == k]
        if len(s):
            ax.scatter(s["x"], s["y"], s=18 if k != "Anlamsız" else 10, c=colors[k], edgecolor="k", lw=0.2,
                       label=f"{labels[k]} ({len(s)})", zorder=3)
    ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    ax.set_title("LISA kümeleri — log(birim fiyat), k = 8 en yakın komşu, 999 permütasyon", fontsize=10)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8, frameon=True)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight"); plt.close(fig)


def main():
    print("Step 5 — Moran's I and LISA")
    d = pd.read_csv(C.PROCESSED_DIR / "regression_dataset.csv", encoding="utf-8-sig")
    xy = d[["x", "y"]].to_numpy()
    xy = xy + rng.normal(0, 0.01, xy.shape)            # separates identical coordinates
    nb = knn_weights(xy)
    v = np.log(d[C.TARGET].to_numpy())
    g = global_moran(v, nb)
    L = lisa(v, nb)
    out = pd.concat([d[["point_id", "x", "y", "ilce", C.TARGET]], L], axis=1)
    out.to_csv(C.TABLE_DIR / "lisa.csv", index=False, encoding="utf-8-sig")
    g["clusters"] = out["cluster"].value_counts().to_dict()
    (C.TABLE_DIR / "morans_i.json").write_text(json.dumps(g, indent=2, ensure_ascii=False), encoding="utf-8")
    plot_lisa(out, C.FIG_DIR / "lisa_map.png")
    print(f"  Moran's I = {g['I']:.3f} (z = {g['z']:.2f}, p = {g['p_sim']:.3f}); clusters: {g['clusters']}")


if __name__ == "__main__":
    main()
