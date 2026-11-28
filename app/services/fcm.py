"""Tahap 4: Fuzzy C-Means (FCM) — implementasi mandiri dengan NumPy.

Notasi
------
N : jumlah data (pelanggan)        c : jumlah cluster
X : matriks data N×p               V : matriks pusat cluster c×p
U : matriks keanggotaan N×c, u_ik ∈ [0,1], Σ_k u_ik = 1 untuk setiap data i
m : fuzzifier (m > 1). m→1 mendekati K-Means (keras), m besar = makin kabur.

Fungsi objektif yang diminimumkan
---------------------------------
    J_m(U, V) = Σ_i Σ_k (u_ik)^m · ||x_i − v_k||²

Algoritma (alternating optimization, Bezdek 1981)
-------------------------------------------------
1. Inisialisasi U acak, lalu normalisasi tiap baris agar berjumlah 1.
2. Pusat cluster : v_k  = Σ_i u_ik^m · x_i  /  Σ_i u_ik^m
3. Jarak         : d_ik = ||x_i − v_k||  (Euclidean)
4. Keanggotaan   : u_ik = 1 / Σ_j (d_ik / d_ij)^(2/(m−1))
5. Hitung J_m. Ulangi 2–4 sampai max|U_baru − U_lama| < ε atau iterasi = max_iter.
"""
from __future__ import annotations

import numpy as np

_EPS_DIST = 1e-10  # mencegah pembagian nol bila data tepat berada di pusat cluster


def init_membership(n: int, c: int, rng: np.random.Generator) -> np.ndarray:
    """Langkah 1: matriks U acak yang setiap barisnya berjumlah 1."""
    U = rng.random((n, c))
    return U / U.sum(axis=1, keepdims=True)


def update_centers(X: np.ndarray, U: np.ndarray, m: float) -> np.ndarray:
    """Langkah 2: v_k = Σ_i u_ik^m x_i / Σ_i u_ik^m  (rata-rata berbobot keanggotaan)."""
    Um = U ** m                                  # N×c
    mass = Um.sum(axis=0)
    if np.any(mass == 0):
        raise ValueError("Cluster kosong. Gunakan fuzzifier m lebih besar atau kurangi jumlah cluster.")
    return (Um.T @ X) / mass[:, None]


def compute_distances(X: np.ndarray, V: np.ndarray) -> np.ndarray:
    """Langkah 3: d_ik = ||x_i − v_k|| untuk semua pasangan data–pusat (N×c)."""
    diff = X[:, None, :] - V[None, :, :]          # N×c×p
    return np.sqrt((diff ** 2).sum(axis=2))


def update_membership(D: np.ndarray, m: float) -> np.ndarray:
    """Langkah 4: u_ik = 1 / Σ_j (d_ik/d_ij)^(2/(m−1)).

    Bentuk yang dipakai di kode adalah bentuk aljabar yang setara dan lebih efisien:
        u_ik = d_ik^(−2/(m−1)) / Σ_j d_ij^(−2/(m−1))
    """
    D = np.fmax(D, _EPS_DIST)
    W = np.exp((-2.0 / (m - 1.0)) * (np.log(D) - np.log(D.min(axis=1, keepdims=True))))
    return W / W.sum(axis=1, keepdims=True)


def objective(D: np.ndarray, U: np.ndarray, m: float) -> float:
    """Langkah 5: J_m = Σ_i Σ_k u_ik^m · d_ik²."""
    return float(((U ** m) * D ** 2).sum())


class FuzzyCMeans:
    """Fuzzy C-Means dengan pencatatan riwayat iterasi (untuk visualisasi proses)."""

    def __init__(self, n_clusters: int = 4, m: float = 2.0, eps: float = 1e-5,
                 max_iter: int = 300, seed: int | None = 42):
        if n_clusters < 2:
            raise ValueError("Jumlah cluster minimal 2.")
        if m <= 1:
            raise ValueError("Fuzzifier m harus > 1.")
        self.n_clusters = int(n_clusters)
        self.m = float(m)
        self.eps = float(eps)
        self.max_iter = int(max_iter)
        self.seed = seed

    def fit(self, X: np.ndarray) -> "FuzzyCMeans":
        X = np.asarray(X, dtype=float)
        if len(X) <= self.n_clusters:
            raise ValueError("Jumlah data harus lebih besar dari jumlah cluster.")
        rng = np.random.default_rng(self.seed)
        U = init_membership(len(X), self.n_clusters, rng)
        self.U_init_ = U.copy()

        self.history_J_: list[float] = []
        self.history_delta_: list[float] = []
        self.history_V_: list[np.ndarray] = []
        self.converged_ = False

        for _ in range(self.max_iter):
            V = update_centers(X, U, self.m)
            D = compute_distances(X, V)
            U_new = update_membership(D, self.m)
            delta = float(np.abs(U_new - U).max())
            U = U_new
            self.history_V_.append(V)
            self.history_J_.append(objective(D, U, self.m))
            self.history_delta_.append(delta)
            if delta < self.eps:
                self.converged_ = True
                break

        # Pusat akhir dihitung ulang dari U akhir agar U dan V konsisten satu sama lain.
        self.centers_ = update_centers(X, U, self.m)
        self.membership_ = update_membership(compute_distances(X, self.centers_), self.m)
        self.n_iter_ = len(self.history_J_)
        return self

    @property
    def labels_(self) -> np.ndarray:
        """Defuzzifikasi: setiap data diberi label cluster dengan keanggotaan tertinggi."""
        return self.membership_.argmax(axis=1)

    def predict_membership(self, X_new: np.ndarray) -> np.ndarray:
        """Derajat keanggotaan data baru terhadap pusat cluster yang sudah dilatih
        (rumus langkah 4 dengan V tetap)."""
        D = compute_distances(np.atleast_2d(np.asarray(X_new, dtype=float)), self.centers_)
        return update_membership(D, self.m)

    def reorder(self, order) -> "FuzzyCMeans":
        """Mengurutkan ulang indeks cluster (mis. dari segmen terbaik ke terburuk)."""
        order = np.asarray(order)
        self.centers_ = self.centers_[order]
        self.membership_ = self.membership_[:, order]
        self.U_init_ = self.U_init_[:, order]
        self.history_V_ = [V[order] for V in self.history_V_]
        return self
