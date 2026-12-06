#!/usr/bin/env python3
"""Train and evaluate the calibrated subsurface-ice ML pipeline on
``lunar_ice_master_training_v1.csv``.

IMPORTANT SCIENTIFIC NOTE:
The shipped master training CSV is a *physics-constrained SYNTHETIC* dataset.
Site-held-out metrics (val=Shackleton, test=Faustini) validate pipeline code,
probability calibration, and ablation behaviour, NOT real lunar accuracy.
Real-data accuracy requires weak-label evaluation against LCROSS, LEND, and
published DFSAR/Mini-RF candidate deposits.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "lunar_ice_master_dataset" / "master_dataset" / "lunar_ice_master_training_v1.csv"
MODELS_DIR = ROOT / "backend" / "data" / "models"

RADAR_S_FEATURES = ["S_cpr", "S_dop", "S_s0", "sigma0_S_dB", "snr_S_dB", "incidence_deg"]
RADAR_LS_FEATURES = ["S_cpr", "S_dop", "S_s0", "L_cpr", "L_dop", "L_s0", "sigma0_S_dB", "snr_S_dB", "incidence_deg"]
CONTEXT_FEATURES = [
    "slope5m_deg",
    "rough_rms_5m_m",
    "rock_frac",
    "horizon_elev_deg",
    "illum_frac",
    "tmax_K",
    "tmean_K",
    "cold_trap",
    "dist_to_psr_edge_m",
    "cpr_in_out_ratio",
]
TOPO_ONLY_FEATURES = [
    "slope5m_deg",
    "rough_rms_5m_m",
    "horizon_elev_deg",
    "illum_frac",
    "dist_to_psr_edge_m",
]


def assert_stokes_invariants(df: pd.DataFrame) -> None:
    for band in ("S", "L"):
        s0, s1, s2, s3 = (df[f"{band}_s{i}"].to_numpy() for i in range(4))
        dop = np.sqrt(s1**2 + s2**2 + s3**2) / s0
        cpr = (s0 - s3) / (s0 + s3)
        # Stored CSV rounds S0..S3 to 5 decimals; verify approximate match & exact identity
        assert np.allclose(dop, df[f"{band}_dop"].to_numpy(), atol=0.01)
        assert np.allclose(cpr, df[f"{band}_cpr"].to_numpy(), atol=0.01)
        assert np.all(cpr <= (1.0 + dop) / (1.0 - dop) + 1e-6)


def calibration_curve_stats(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> dict[str, Any]:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    reliability = []
    n = len(y_true)
    for b0, b1 in zip(bins[:-1], bins[1:]):
        mask = (y_prob >= b0) & (y_prob < b1 if b1 < 1.0 else y_prob <= b1)
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        conf = float(y_prob[mask].mean())
        acc = float(y_true[mask].mean())
        ece += (cnt / max(n, 1)) * abs(acc - conf)
        reliability.append({"bin": [round(float(b0), 2), round(float(b1), 2)], "n": cnt, "mean_pred": round(conf, 4), "frac_pos": round(acc, 4)})
    return {"ece": round(float(ece), 5), "brier": round(float(brier_score_loss(y_true, y_prob)), 5), "bins": reliability}


def fit_group_calibrated_classifier(
    df_train: pd.DataFrame, features: list[str]
) -> tuple[HistGradientBoostingClassifier, IsotonicRegression]:
    """Fit HGB classifier and out-of-fold site-grouped isotonic calibrator."""
    X = df_train[features].to_numpy(dtype=np.float32)
    y = df_train["radar_detectable"].to_numpy(dtype=np.int32)
    groups = df_train["site"].to_numpy()

    gkf = GroupKFold(n_splits=min(5, len(np.unique(groups))))
    oof_raw = np.zeros(len(df_train), dtype=np.float64)
    for tr_idx, va_idx in gkf.split(X, y, groups):
        fold_clf = HistGradientBoostingClassifier(
            max_depth=5, learning_rate=0.05, max_iter=200, l2_regularization=2.0, random_state=42
        )
        fold_clf.fit(X[tr_idx], y[tr_idx])
        oof_raw[va_idx] = fold_clf.predict_proba(X[va_idx])[:, 1]

    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.001, y_max=0.999)
    iso.fit(oof_raw, y)

    full_clf = HistGradientBoostingClassifier(
        max_depth=5, learning_rate=0.05, max_iter=200, l2_regularization=2.0, random_state=42
    )
    full_clf.fit(X, y)
    return full_clf, iso


def predict_calibrated(clf: HistGradientBoostingClassifier, iso: IsotonicRegression, X: np.ndarray) -> np.ndarray:
    raw = clf.predict_proba(X)[:, 1]
    return iso.predict(raw).astype(np.float32)


def train_all() -> dict[str, Any]:
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Master dataset not found at {CSV_PATH}")

    df = pd.read_csv(CSV_PATH)
    assert_stokes_invariants(df)

    tr = df[df["split"] == "train"].copy()
    va = df[df["split"] == "val"].copy()
    te = df[df["split"] == "test"].copy()

    # Check zero label leakage
    forbidden = {"ice_present", "radar_detectable", "ice_wt_pct", "ice_top_depth_m", "ice_thickness_m", "ice_mass_kg_m2", "hard_negative", "rule_ice_flag"}
    all_used = set(RADAR_LS_FEATURES + CONTEXT_FEATURES)
    assert not (all_used & forbidden), f"Feature leakage detected: {all_used & forbidden}"

    models_bundle: dict[str, Any] = {}
    metrics: dict[str, Any] = {
        "_warning": "Trained and evaluated on SYNTHETIC master dataset (v1.0). Scores are optimistic by construction; real lunar accuracy will be lower.",
        "dataset_rows": {"train": len(tr), "val_Shackleton": len(va), "test_Faustini": len(te)},
        "models": {},
    }

    # 1. Baseline rule comparison
    rule_res = {}
    for split_name, d in (("val_Shackleton", va), ("test_Faustini", te)):
        y = d["radar_detectable"].to_numpy()
        pred = d["rule_ice_flag"].to_numpy()
        hn = d["hard_negative"].to_numpy() == 1
        rule_res[split_name] = {
            "precision": round(float(precision_score(y, pred)), 4),
            "recall": round(float(recall_score(y, pred)), 4),
            "f1": round(float(f1_score(y, pred)), 4),
            "hard_negative_fpr": round(float(pred[hn].mean()) if hn.any() else 0.0, 4),
        }
    metrics["models"]["legacy_rule_CPR>1_DoP<0.13"] = rule_res

    # 2. Ablations: radar_only, s_band_context, full_ls_context, topo_prior_only
    specs = [
        ("radar_only", RADAR_LS_FEATURES),
        ("s_band_context", RADAR_S_FEATURES + CONTEXT_FEATURES),
        ("full_ls_context", RADAR_LS_FEATURES + CONTEXT_FEATURES),
        ("topo_prior_only", TOPO_ONLY_FEATURES),
    ]
    for name, feats in specs:
        clf, iso = fit_group_calibrated_classifier(tr, feats)
        models_bundle[f"clf_{name}"] = {"clf": clf, "iso": iso, "features": feats}
        split_out = {}
        for split_name, d in (("val_Shackleton", va), ("test_Faustini", te)):
            y = d["radar_detectable"].to_numpy()
            p = predict_calibrated(clf, iso, d[feats].to_numpy(dtype=np.float32))
            hn = d["hard_negative"].to_numpy() == 1
            cal = calibration_curve_stats(y, p)
            split_out[split_name] = {
                "auroc": round(float(roc_auc_score(y, p)), 4),
                "auprc": round(float(average_precision_score(y, p)), 4),
                "f1_at_0p5": round(float(f1_score(y, p >= 0.5)), 4),
                "brier": cal["brier"],
                "ece": cal["ece"],
                "hard_negative_fpr_at_0p5": round(float((p[hn] >= 0.5).mean()) if hn.any() else 0.0, 4),
                "calibration_bins": cal["bins"],
            }
        metrics["models"][name] = split_out

    # 3. Quantile Regressors (P10 / P50 / P90) on icy rows with split-conformal check
    tr_ice = tr[tr["ice_present"] == 1]
    va_ice = va[va["ice_present"] == 1]
    te_ice = te[te["ice_present"] == 1]

    reg_feats = RADAR_S_FEATURES + CONTEXT_FEATURES
    regressors: dict[str, Any] = {"features": reg_feats}
    reg_metrics: dict[str, Any] = {}

    for target in ("ice_wt_pct", "ice_thickness_m", "ice_top_depth_m"):
        y_tr = tr_ice[target].fillna(0.0).to_numpy(dtype=np.float32)
        y_va = va_ice[target].fillna(0.0).to_numpy(dtype=np.float32)
        y_te = te_ice[target].fillna(0.0).to_numpy(dtype=np.float32)
        X_tr = tr_ice[reg_feats].to_numpy(dtype=np.float32)
        X_va = va_ice[reg_feats].to_numpy(dtype=np.float32)
        X_te = te_ice[reg_feats].to_numpy(dtype=np.float32)

        q_models = {}
        for q_name, q_val in (("p10", 0.10), ("p50", 0.50), ("p90", 0.90)):
            m = HistGradientBoostingRegressor(
                loss="quantile", quantile=q_val, max_depth=5, learning_rate=0.05, max_iter=200, random_state=42
            )
            m.fit(X_tr, y_tr)
            q_models[q_name] = m

        # Split-conformal nonconformity adjustment on validation set for 80% coverage [P10, P90]
        va_lo = q_models["p10"].predict(X_va)
        va_hi = q_models["p90"].predict(X_va)
        scores = np.maximum(va_lo - y_va, y_va - va_hi)
        q_conf = float(np.quantile(scores, 0.80))
        q_models["conformal_margin"] = max(0.0, q_conf)

        te_lo = np.maximum(0.0, q_models["p10"].predict(X_te) - q_models["conformal_margin"])
        te_mid = np.maximum(0.0, q_models["p50"].predict(X_te))
        te_hi = np.maximum(te_mid, q_models["p90"].predict(X_te) + q_models["conformal_margin"])
        cov = float(np.mean((y_te >= te_lo) & (y_te <= te_hi)))

        regressors[target] = q_models
        reg_metrics[target] = {
            "test_mae_p50": round(float(mean_absolute_error(y_te, te_mid)), 4),
            "test_baseline_median_mae": round(float(mean_absolute_error(y_te, np.full_like(y_te, float(np.median(y_tr))))), 4),
            "conformal_margin": round(q_models["conformal_margin"], 4),
            "test_interval_coverage_target_80pct": round(cov, 4),
        }

    models_bundle["regressors"] = regressors
    metrics["regressors"] = reg_metrics

    # Failure cases: top 5 highest-confidence false positives on test_Faustini
    full_m = models_bundle["clf_full_ls_context"]
    p_te = predict_calibrated(full_m["clf"], full_m["iso"], te[RADAR_LS_FEATURES + CONTEXT_FEATURES].to_numpy(dtype=np.float32))
    te_neg = te[te["radar_detectable"] == 0].copy()
    te_neg["pred_prob"] = p_te[te["radar_detectable"].to_numpy() == 0]
    worst = te_neg.sort_values("pred_prob", ascending=False).head(5)
    metrics["failure_cases_top5_fp"] = [
        {
            "sample_id": r["sample_id"],
            "scenario": r["scenario"],
            "S_cpr": round(float(r["S_cpr"]), 3),
            "S_dop": round(float(r["S_dop"]), 3),
            "rock_frac": round(float(r["rock_frac"]), 3),
            "hard_negative": int(r["hard_negative"]),
            "pred_prob": round(float(r["pred_prob"]), 4),
        }
        for _, r in worst.iterrows()
    ]

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / "ice_pipeline_v1.joblib"
    joblib.dump(models_bundle, model_path, compress=3)
    metrics_path = MODELS_DIR / "model_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"[train] saved model bundle -> {model_path}")
    print(f"[train] saved metrics      -> {metrics_path}")
    return metrics


if __name__ == "__main__":
    m = train_all()
    print(json.dumps(m["models"]["full_ls_context"]["test_Faustini"], indent=2))
    print(json.dumps(m["regressors"], indent=2))
