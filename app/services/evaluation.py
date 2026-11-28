"""Cluster validity in standardized log-RFM space."""
import numpy as np
from app.services.fcm import compute_distances, objective


def hard_metrics(x, labels, seed):
    classes = np.unique(labels)
    if not 1 < len(classes) < len(x):
        return None, None
    groups = [x[labels == label] for label in classes]
    centers = np.array([group.mean(axis=0) for group in groups])
    scatter = np.array([np.linalg.norm(group - center, axis=1).mean()
                        for group, center in zip(groups, centers)])
    separation = compute_distances(centers, centers)
    np.fill_diagonal(separation, np.inf)
    dbi = None if separation.min() == 0 else float(
        ((scatter[:, None] + scatter) / separation).max(axis=1).mean())

    # Sample queries reproducibly, but compare each to the full hard partition.
    indices = np.random.default_rng(seed).choice(len(x), min(len(x), 5000), replace=False)
    scores = []
    for batch in np.array_split(indices, (len(indices) + 63) // 64):
        means = np.column_stack([compute_distances(x[batch], group).mean(axis=1)
                                 for group in groups])
        own = np.searchsorted(classes, labels[batch])
        sizes = np.array([len(group) for group in groups])[own]
        a = means[np.arange(len(batch)), own] * sizes / np.maximum(sizes - 1, 1)
        means[np.arange(len(batch)), own] = np.inf
        b = means.min(axis=1)
        denom = np.maximum(a, b)
        scores.extend(np.divide(b - a, denom, out=np.zeros_like(a), where=(sizes > 1) & (denom > 0)))
    return float(np.mean(scores)), dbi


def evaluate(x, model):
    u, centers = model.membership_, model.centers_
    separation = compute_distances(centers, centers) ** 2
    np.fill_diagonal(separation, np.inf)
    silhouette, dbi = hard_metrics(x, model.labels_, model.seed)
    loss = objective(compute_distances(x, centers), u, model.m)
    return dict(fpc=float((u**2).sum() / len(x)),
                pe=float(-(u * np.log(np.maximum(u, 1e-300))).sum() / len(x)),
                xie_beni=float(loss / (len(x) * separation.min())) if separation.min() > 0 else None,
                silhouette=silhouette, dbi=dbi)
