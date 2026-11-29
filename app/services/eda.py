"""Exploratory Data Analysis untuk transaksi dan fitur RFM.

Histogram memakai bin lebar sama antara nilai minimum dan persentil ke-95,
ditambah satu bin "ekor" (> p95). Data RFM sangat miring ke kanan, sehingga
bin lebar sama pada seluruh rentang akan menumpuk hampir semua pelanggan di
bin pertama, sedangkan bin berbasis kuantil selalu menghasilkan batang yang
sama tinggi. Distribusi skala terstandardisasi (log1p + z-score) dihitung
terpisah karena itulah ruang yang dipakai FCM.
"""
import numpy as np
import pandas as pd

FEATURES = ["recency", "frequency", "monetary"]
MAIN_BINS = 8
SCALED_BINS = 10


def _histogram(numbers: pd.Series, edges: np.ndarray) -> list[dict]:
    counts, edges = np.histogram(numbers, bins=edges)
    return [{"min": round(float(edges[i]), 2), "max": round(float(edges[i + 1]), 2),
             "count": int(counts[i])} for i in range(len(counts))]


def calculate_distribution(values, bins=MAIN_BINS):
    numbers = pd.to_numeric(values, errors="coerce").dropna().astype(float)
    if numbers.empty:
        return {"stats": {}, "bins": []}

    q1, q3 = numbers.quantile(0.25), numbers.quantile(0.75)
    iqr = q3 - q1
    outliers = int(((numbers < q1 - 1.5 * iqr) | (numbers > q3 + 1.5 * iqr)).sum())
    lo, p95, hi = float(numbers.min()), float(numbers.quantile(0.95)), float(numbers.max())
    stats = {
        "min": round(lo, 2),
        "p25": round(float(q1), 2),
        "median": round(float(numbers.median()), 2),
        "mean": round(float(numbers.mean()), 2),
        "p75": round(float(q3), 2),
        "p95": round(p95, 2),
        "max": round(hi, 2),
        "iqr_outliers": outliers,          # di luar Q1 − 1,5·IQR … Q3 + 1,5·IQR
    }

    if hi == lo:
        return {"stats": stats, "bins": [{"min": lo, "max": hi, "count": int(len(numbers))}]}

    upper = p95 if p95 > lo else hi
    edges = np.linspace(lo, upper, bins + 1)
    histogram = _histogram(numbers[numbers <= upper], edges)
    tail = numbers[numbers > upper]
    if len(tail):
        histogram.append({"min": round(upper, 2), "max": round(hi, 2), "count": int(len(tail)), "tail": True})
    return {"stats": stats, "bins": histogram}


def scaled_distributions(rfm: pd.DataFrame, bins=SCALED_BINS) -> dict:
    """Distribusi setelah log1p + standardisasi (ruang yang dipakai FCM)."""
    out = {}
    for feature in FEATURES:
        logged = np.log1p(pd.to_numeric(rfm[feature], errors="coerce").dropna().astype(float))
        std = logged.std(ddof=0)
        z = (logged - logged.mean()) / (std if std > 0 else 1.0)
        if z.min() == z.max():
            out[feature] = [{"min": float(z.min()), "max": float(z.max()), "count": int(len(z))}]
        else:
            out[feature] = _histogram(z, np.linspace(z.min(), z.max(), bins + 1))
    return out


def rfm_correlations(rfm: pd.DataFrame) -> dict:
    """Korelasi Spearman antar-variabel RFM (tahan terhadap outlier & distribusi miring)."""
    corr = rfm[FEATURES].astype(float).corr(method="spearman")

    def value(a, b):
        v = corr.loc[a, b]
        return round(float(v), 4) if pd.notna(v) else None

    return {"method": "spearman", "rf": value("recency", "frequency"),
            "rm": value("recency", "monetary"), "fm": value("frequency", "monetary")}


def build_rfm_eda(rfm: pd.DataFrame) -> dict:
    """EDA yang hanya membutuhkan tabel RFM (dipakai juga untuk data RFM hasil impor)."""
    return {
        "rfm_distributions": {f: calculate_distribution(rfm[f]) for f in FEATURES},
        "rfm_distributions_scaled": scaled_distributions(rfm),
        "correlations": rfm_correlations(rfm),
        "top_products_by_quantity": [],
        "top_countries_by_orders": [],
        "monthly_orders": [],
    }


def build_eda(clean_df: pd.DataFrame, rfm: pd.DataFrame) -> dict:
    eda = build_rfm_eda(rfm)

    # Top 10 produk berdasarkan quantity
    if "StockCode" in clean_df.columns:
        products = clean_df.copy()
        products["StockCode"] = products["StockCode"].astype(str)
        agg = {"quantity": ("Quantity", "sum"), "sales": ("TotalAmount", "sum")}
        if "Description" in products.columns:
            agg["description"] = ("Description", "first")
        grouped = products.groupby("StockCode").agg(**agg).sort_values("quantity", ascending=False).head(10)
        eda["top_products_by_quantity"] = [
            {"stock_code": str(code), "description": str(row.get("description", "") or ""),
             "quantity": int(row["quantity"]), "sales": round(float(row["sales"]), 2)}
            for code, row in grouped.iterrows()
        ]

    # Top 10 negara berdasarkan invoice
    if "Country" in clean_df.columns:
        grouped = clean_df.groupby("Country", dropna=False).agg(
            orders=("InvoiceNo", "nunique"), customers=("CustomerID", "nunique"),
            sales=("TotalAmount", "sum"),
        ).sort_values("orders", ascending=False).head(10)
        eda["top_countries_by_orders"] = [
            {"country": str(country), "orders": int(row.orders), "customers": int(row.customers),
             "sales": round(float(row.sales), 2)}
            for country, row in grouped.iterrows()
        ]

    # Jumlah invoice unik per bulan
    monthly = clean_df.groupby(clean_df["InvoiceDate"].dt.strftime("%Y-%m"))["InvoiceNo"].nunique()
    eda["monthly_orders"] = [{"month": str(m), "orders": int(c)} for m, c in monthly.items()]
    return eda
