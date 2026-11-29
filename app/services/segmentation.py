"""Train and apply one analysis-specific FCM + Mamdani model."""
import numpy as np
import pandas as pd

from app.services.evaluation import evaluate
from app.services.fcm import FuzzyCMeans, compute_distances, update_membership
from app.services.fuzzy_mamdani import infer, describe_rules
from app.services.membership import FEATURES, derive_mf
from app.services.preprocessing import RFMScaler
from app.services.recommendation import recommend


def apply_model(values, model):
    standardized = (np.log1p(values) - model["mean"]) / model["std"]
    membership = update_membership(compute_distances(standardized, np.array(model["centers_std"])), model["m"])
    scores, levels, fires = infer(values, model["membership_functions"])
    items = []
    for i, label in enumerate(membership.argmax(axis=1)):
        segment = model["names"][label]
        rule = fires[i].argmax()
        items.append(dict(zip(FEATURES, values[i].tolist())) | {
            "fcm_label": int(label), "membership": membership[i].tolist(), "segment": segment,
            "segment_degree": float(membership[i, label]), "loyalty_score": float(scores[i]),
            "level": str(levels[i]), "dominant_rule": int(rule + 1),
            "activation": float(fires[i, rule]), "recommended_action": recommend(segment, levels[i])})
    return items, levels, fires


def validity_sweep(x, values, c, fitted, m, seed, c_values=range(2, 7)):
    """Metrik validitas untuk beberapa jumlah cluster — dasar pemilihan c."""
    distinct = len(np.unique(values, axis=0))
    rows = []
    for k in c_values:
        if k >= len(values) or k > distinct:
            continue
        model_k = fitted if k == c else FuzzyCMeans(k, m=m, seed=seed).fit(x)
        rows.append({"c": k, **evaluate(x, model_k)})
    return rows


def train(values, c=4, m=2., seed=42):
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("RFM harus bernilai hingga dan nonnegatif.")
    required = max(3, c)
    if len(values) <= required or len(np.unique(values, axis=0)) < required:
        raise ValueError(f"FCM memerlukan lebih dari {required} pelanggan dan minimal {required} profil RFM berbeda.")
    scaler = RFMScaler()
    x = scaler.fit_transform(values)
    clusters = FuzzyCMeans(c, m=m, seed=seed).fit(x)
    v = clusters.centers_
    clusters.reorder(np.argsort(-(-v[:, 0] + v[:, 1] + v[:, 2])))
    calibration = clusters if c == 3 else FuzzyCMeans(3, m=m, seed=seed).fit(x)
    mf_centers = scaler.inverse_transform(calibration.centers_)
    names = {2: ["High Value", "At-Risk"], 3: ["High Value", "Occasional", "At-Risk"],
             4: ["High Value", "Loyal", "Occasional", "At-Risk"]}
    model = dict(mean=scaler.mean_.tolist(), std=scaler.std_.tolist(), m=m, seed=seed,
                 c=c, mf_clusters=3, names=names.get(c, [f"Segmen {i+1}" for i in range(c)]),
                 centers_std=clusters.centers_.tolist(), centers=scaler.inverse_transform(clusters.centers_).tolist(),
                 mf_centers=mf_centers.tolist(), membership_functions=derive_mf(mf_centers),
                 iterations=clusters.n_iter_, converged=clusters.converged_)
    items, levels, fires = apply_model(values, model)
    metrics = evaluate(x, clusters)
    frame = pd.DataFrame(values, columns=FEATURES)
    score = pd.Series([item["loyalty_score"] for item in items])
    correlations = frame.rank().corrwith(score.rank())
    metrics.update(rule_coverage=float((fires.max(axis=1) > 0).mean()),
                   score_range=[float(score.min()), float(score.max())],
                   spearman={k: float(v) if pd.notna(v) else None for k, v in correlations.items()})
    sensitivity = {}
    for factor in (.9, 1.1):
        shifted = derive_mf(mf_centers * factor)
        _, changed_levels, _ = infer(values, shifted)
        sensitivity[str(factor)] = float(np.mean(changed_levels != levels))
    metrics["fraction_changed_level"] = sensitivity
    metrics.update(iterations=int(clusters.n_iter_), converged=bool(clusters.converged_),
                   objective_history=[round(float(j), 4) for j in clusters.history_J_],
                   sweep=validity_sweep(x, values, c, clusters, m, seed))
    model.update(metrics=metrics, rules=describe_rules(fires))
    return model, items
