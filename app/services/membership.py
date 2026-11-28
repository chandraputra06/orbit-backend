"""Rendah, Sedang, Tinggi in original RFM units, calibrated by three FCM centers."""
import numpy as np

FEATURES = ("recency", "frequency", "monetary")
TERMS = ("Rendah", "Sedang", "Tinggi")


def derive_mf(centers):
    return dict(zip(FEATURES, np.sort(centers, axis=0).T.tolist()))


def degrees(values, peaks):
    low, mid, high = peaks
    # A constant feature carries no evidence for either extreme.
    if np.isclose(low, high):
        return np.tile([0., 1., 0.], (len(values), 1))
    # When adjacent peaks coincide, split their support equally.
    knots, groups = np.unique(peaks, return_inverse=True)
    basis = np.eye(3)
    heights = np.array([basis[groups == i].mean(axis=0) for i in range(len(knots))])
    return np.column_stack([np.interp(values, knots, column) for column in heights.T])
