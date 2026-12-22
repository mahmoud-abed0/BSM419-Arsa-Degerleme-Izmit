"""Step 6 — train, tune and compare the models with spatial (block) cross-validation; explain with SHAP.

Target: log(unit_tl_m2); every metric is computed back in TL/m² (Duan smearing correction).
 1. The 3 km blocks are split into training (80 %) and test (20 %) blocks.
 2. Each model is re-trained with several parameter sets; each set is scored with 5-fold
    spatial CV on the training blocks (GroupKFold on blocks) and the best set is kept.
 3. The tuned models are compared on the held-out test blocks.
 4. The best model (lowest CV RMSE) is explained with SHAP and re-fitted on all listings → models/model_v1.joblib
Output: results/tables/model_comparison.csv, tuning_*.csv, results/figures/shap_*.png, obs_vs_pred.png
"""
from __future__ import annotations

import itertools
import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.model_selection import GroupShuffleSplit  # noqa: E402

from common import (C, build_X, fill_values, load_registry, make_model, metrics_tl, now_str,  # noqa: E402
                    save_registry, spatial_blocks, spatial_cv, standard_parcel)

GRIDS = {
    "Ridge (doğrusal taban)": {"alpha": [0.3, 1, 3, 10, 30, 100]},
    "Random Forest": {"n_estimators": [400], "max_depth": [None, 10], "min_samples_leaf": [1, 3, 5],
                      "max_features": ["sqrt", 0.5]},
    "XGBoost": {"n_estimators": [300, 600], "max_depth": [3, 5], "learning_rate": [0.03, 0.08],
                "subsample": [0.8], "colsample_bytree": [0.8], "min_child_weight": [1, 5]},
    "LightGBM": {"n_estimators": [300, 600], "num_leaves": [7, 15], "learning_rate": [0.03, 0.08],
                 "min_child_samples": [5, 15], "subsample": [0.8], "subsample_freq": [1], "colsample_bytree": [0.8]},
}


def combos(grid: dict):
    keys = list(grid)
    for vals in itertools.product(*grid.values()):
        yield dict(zip(keys, vals))


def load():
    d = pd.read_csv(C.PROCESSED_DIR / "regression_dataset.csv", encoding="utf-8-sig")
    return d


def main(version="v1", note="İlk model (toplanan ilanlar)"):
    print("Step 6 — models")
    d = load()
    groups = spatial_blocks(d["x"], d["y"])
    y_log = np.log(d[C.TARGET].to_numpy())
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=C.TEST_SHARE, random_state=C.RANDOM_STATE)
                  .split(d, y_log, groups))
    fill = fill_values(d.iloc[tr])
    X_all = build_X(d, fill)
    Xtr, Xte, ytr, yte = X_all.iloc[tr], X_all.iloc[te], y_log[tr], y_log[te]
    print(f"  {len(d)} listings, {len(np.unique(groups))} blocks of {C.BLOCK_SIZE_M/1000:.0f} km → "
          f"train {len(tr)} / test {len(te)}")

    rows, best_params, oof_best = [], {}, {}
    for name, grid in GRIDS.items():
        tune = []
        for p in combos(grid):
            oof = spatial_cv(name, p, Xtr, ytr, groups[tr])
            m = metrics_tl(np.exp(ytr), oof)
            tune.append({**{k: str(v) for k, v in p.items()}, "CV_R2": m["R2"], "CV_RMSE": m["RMSE"], "_p": p, "_oof": oof})
        tune.sort(key=lambda r: r["CV_RMSE"])
        best = tune[0]
        best_params[name], oof_best[name] = best["_p"], best["_oof"]
        slug = name.split(" ")[0].lower()
        pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in tune]).to_csv(
            C.TABLE_DIR / f"tuning_{slug}.csv", index=False)
        cv = metrics_tl(np.exp(ytr), best["_oof"])
        model = make_model(name, best["_p"]).fit(Xtr, ytr)
        smear = float(np.mean(np.exp(ytr - model.predict(Xtr))))
        test = metrics_tl(np.exp(yte), np.exp(model.predict(Xte)) * smear)
        rows.append({"Model": name, "Parametre setleri": len(tune), "En iyi parametreler": json.dumps(best["_p"]),
                     "CV R²": cv["R2"], "CV RMSE (TL/m²)": cv["RMSE"], "CV MAE (TL/m²)": cv["MAE"],
                     "CV MdAPE (%)": cv["MdAPE"], "Test R²": test["R2"], "Test RMSE (TL/m²)": test["RMSE"],
                     "Test MAE (TL/m²)": test["MAE"], "Test MdAPE (%)": test["MdAPE"]})
        print(f"  {name:24s} CV R² {cv['R2']:.3f}  RMSE {cv['RMSE']:,.0f}   | test R² {test['R2']:.3f}  "
              f"RMSE {test['RMSE']:,.0f}  ({len(tune)} sets)")
    comp = pd.DataFrame(rows)
    comp.to_csv(C.TABLE_DIR / "model_comparison.csv", index=False, encoding="utf-8-sig")
    best_name = comp.sort_values("CV RMSE (TL/m²)").iloc[0]["Model"]
    print(f"  → best model: {best_name}")

    # observed vs predicted (spatial CV, best model)
    fig, ax = plt.subplots(figsize=(5, 5), dpi=150)
    ob, pr = np.exp(ytr), oof_best[best_name]
    ax.loglog(ob, pr, "o", ms=3, alpha=0.6, color="#1b4965")
    lim = [min(ob.min(), pr.min()) * 0.8, max(ob.max(), pr.max()) * 1.2]
    ax.plot(lim, lim, "k--", lw=0.8)
    ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_xlabel("Gözlenen birim fiyat (TL/m²)"); ax.set_ylabel("Tahmin (TL/m², mekânsal CV)")
    ax.set_title(f"{best_name} — mekânsal blok CV", fontsize=10)
    fig.tight_layout(); fig.savefig(C.FIG_DIR / "obs_vs_pred.png"); plt.close(fig)

    # final model on all listings
    fill_all = fill_values(d)
    X_full = build_X(d, fill_all)
    model = make_model(best_name, best_params[best_name]).fit(X_full, y_log)
    smear = float(np.mean(np.exp(y_log - model.predict(X_full))))
    oof_all = spatial_cv(best_name, best_params[best_name], X_full, y_log, groups)
    cv_all = metrics_tl(np.exp(y_log), oof_all)
    pd.DataFrame({"point_id": d["point_id"], "observed": np.exp(y_log), "predicted_cv": oof_all}).to_csv(
        C.TABLE_DIR / "cv_predictions.csv", index=False)
    shap_summary(model, best_name, X_full)
    residual_moran(d, y_log, oof_all)

    bundle = {"model": model, "name": best_name, "params": best_params[best_name], "fill": fill_all, "smear": smear,
              "columns": list(X_full.columns), "version": version, "trained_at": now_str(), "n_train": int(len(d)),
              "metrics_cv": cv_all, "standard_parcel": standard_parcel(d), "note": note}
    save_bundle(bundle)
    return bundle


def save_bundle(bundle: dict):
    C.MODELS_DIR.mkdir(exist_ok=True)
    f = f"model_{bundle['version']}.joblib"
    joblib.dump(bundle, C.MODELS_DIR / f, compress=3)
    reg = load_registry()
    reg["versions"] = [e for e in reg["versions"] if e["version"] != bundle["version"]]
    reg["versions"].append({"version": bundle["version"], "file": f, "model": bundle["name"],
                            "params": bundle["params"], "date": bundle["trained_at"], "n_train": bundle["n_train"],
                            "cv_r2": bundle["metrics_cv"]["R2"], "cv_rmse": bundle["metrics_cv"]["RMSE"],
                            "cv_mae": bundle["metrics_cv"]["MAE"], "note": bundle.get("note", "")})
    reg["current"] = bundle["version"]
    save_registry(reg)
    print(f"  saved models/{f}: spatial CV on all {bundle['n_train']} listings R² {bundle['metrics_cv']['R2']:.3f}, "
          f"RMSE {bundle['metrics_cv']['RMSE']:,.0f} TL/m²")


def shap_summary(model, name, X):
    import shap
    est = model[-1] if hasattr(model, "steps") else model
    if name.startswith("Ridge"):
        Xt = model[:-1].transform(X)
        sv = shap.LinearExplainer(est, Xt).shap_values(Xt)
    else:
        sv = shap.TreeExplainer(est).shap_values(X)
    sv = np.asarray(sv)
    imp = pd.DataFrame({"feature": X.columns, "mean_abs_shap": np.abs(sv).mean(axis=0)}).sort_values(
        "mean_abs_shap", ascending=False)
    imp.to_csv(C.TABLE_DIR / "shap_importance.csv", index=False)
    shap.summary_plot(sv, X, show=False, max_display=15, plot_size=(8, 6))
    plt.title(f"SHAP — {name} (log birim fiyat üzerindeki etki)", fontsize=10)
    plt.tight_layout(); plt.savefig(C.FIG_DIR / "shap_beeswarm.png", dpi=150); plt.close("all")
    top = imp.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7, 5), dpi=150)
    ax.barh(top["feature"], top["mean_abs_shap"], color="#1b4965")
    ax.set_xlabel("ortalama |SHAP| (log TL/m²)"); ax.set_title(f"Öznitelik önemi — {name}", fontsize=10)
    fig.tight_layout(); fig.savefig(C.FIG_DIR / "shap_bar.png"); plt.close(fig)


def residual_moran(d, y_log, oof_tl):
    from s5_spatial_autocorr import global_moran, knn_weights
    res = y_log - np.log(oof_tl)
    nb = knn_weights(d[["x", "y"]].to_numpy() + np.random.default_rng(0).normal(0, 0.01, (len(d), 2)))
    g = global_moran(res, nb)
    (C.TABLE_DIR / "residual_morans_i.json").write_text(json.dumps(g, indent=2), encoding="utf-8")
    print(f"  Moran's I of the CV residuals = {g['I']:.3f} (p = {g['p_sim']:.3f})")


if __name__ == "__main__":
    main()
