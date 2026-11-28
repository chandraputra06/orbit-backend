"""Batch Mamdani inference with min implication, max aggregation and area centroid."""
from itertools import product

import numpy as np

from app.services.membership import FEATURES, TERMS, degrees

LEVELS = ("Sangat Rendah", "Rendah", "Sedang", "Tinggi", "Sangat Tinggi")
CUTPOINTS = (20, 40, 60, 80)
# Index by goodness = (2 - recency) + frequency + monetary.
CONSEQUENTS = (0, 1, 1, 2, 3, 3, 4)
RULES = tuple((r, f, m, CONSEQUENTS[2 - r + f + m])
              for r, f, m in product(range(3), repeat=3))


def centroid(strengths):
    """Integrate the piecewise-linear union of five clipped triangles exactly."""
    area = np.zeros(len(strengths))
    moment = np.zeros_like(area)
    for i in range(4):
        # On each 25-point interval only its two adjacent triangles overlap.
        left, right = strengths[:, i:i + 1], strengths[:, i + 1:i + 2]
        zeros = np.zeros_like(left)
        t = np.sort(np.hstack((zeros, left, 1 - left, right, 1 - right,
                               zeros + .5, zeros + 1)), axis=1)
        height = np.maximum(np.minimum(1 - t, left), np.minimum(t, right))
        x = 25 * (i + t)
        width = np.diff(x)
        start, end = height[:, :-1], height[:, 1:]
        pieces = width * (start + end) / 2
        area += pieces.sum(axis=1)
        moment += (x[:, :-1] * pieces + width**2 * (start + 2 * end) / 6).sum(axis=1)
    return moment / area


def infer(values, peaks):
    recency, frequency, monetary = [degrees(values[:, i], peaks[name])
                                    for i, name in enumerate(FEATURES)]
    fires = np.empty((len(values), len(RULES)))
    strengths = np.zeros((len(values), len(LEVELS)))
    for j, (r, f, m, level) in enumerate(RULES):
        alpha = np.minimum.reduce([recency[:, r], frequency[:, f], monetary[:, m]])
        fires[:, j] = alpha
        strengths[:, level] = np.maximum(strengths[:, level], alpha)
    scores = centroid(strengths)
    levels = np.asarray(LEVELS)[np.digitize(scores, CUTPOINTS)]
    return scores, levels, fires


def describe_rules(fires):
    return [dict(id=i + 1, recency=TERMS[r], frequency=TERMS[f], monetary=TERMS[m],
                 level=LEVELS[level], active_customers=int((fires[:, i] > 0).sum()),
                 max_activation=float(fires[:, i].max()))
            for i, (r, f, m, level) in enumerate(RULES)]


def explain(result, model):
    """Resolve customer-specific activations against the fitted analysis rules."""
    inputs = {}
    for feature in FEATURES:
        mu = degrees([result[feature]], model["membership_functions"][feature])[0]
        inputs[feature] = dict(zip(TERMS, mu.tolist()))
    active = []
    for rule in model["rules"]:
        alpha = min(inputs[feature][rule[feature]] for feature in FEATURES)
        if alpha > 0:
            item = {key: rule[key] for key in ("id", *FEATURES, "level")}
            active.append({**item, "activation": alpha})
    active.sort(key=lambda rule: -rule["activation"])
    return {"input_memberships": inputs, "active_rules": active,
            "cluster_memberships": dict(zip(model["names"], result["membership"]))}
