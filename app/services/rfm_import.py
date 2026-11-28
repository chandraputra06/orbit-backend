"""Impor data RFM olahan (FR-22): satu baris per pelanggan, tanpa data transaksi.

Kolom wajib (huruf besar/kecil & spasi bebas): customer_id, recency, frequency, monetary.
Alias yang diterima: CustomerID / Customer ID untuk customer_id. File hasil ekspor ORBIT
(CSV/XLSX sheet pertama) dapat langsung diimpor kembali.
"""
import pandas as pd

REQUIRED = ("customer_id", "recency", "frequency", "monetary")
ALIASES = {"customerid": "customer_id", "customer": "customer_id", "id_pelanggan": "customer_id"}


def _key(column) -> str:
    key = str(column).strip().lower().replace(" ", "_")
    return ALIASES.get(key, key)


def _customer_id(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def normalize_rfm(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Validasi & bersihkan tabel RFM. Mengembalikan (rfm, laporan pembersihan)."""
    df = raw.rename(columns=_key)
    df = df.loc[:, ~df.columns.duplicated()]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ditemukan: {', '.join(missing)}. "
                         f"Kolom yang dibutuhkan: {', '.join(REQUIRED)}")
    df = df[list(REQUIRED)].copy()
    for col in ("recency", "frequency", "monetary"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    report = {"input_rows": int(len(df))}
    df = df.dropna()
    report["removed_missing"] = report["input_rows"] - len(df)
    valid = (df["recency"] >= 0) & (df["frequency"] >= 1) & (df["monetary"] >= 0)
    report["removed_invalid"] = int((~valid).sum())
    df = df[valid].copy()
    df["customer_id"] = df["customer_id"].map(_customer_id)
    before = len(df)
    df = df.drop_duplicates(subset="customer_id", keep="first")
    report["removed_duplicates"] = before - len(df)
    if df.empty:
        raise ValueError("Tidak ada baris RFM valid (recency ≥ 0, frequency ≥ 1, monetary ≥ 0)")

    df["recency"] = df["recency"].round().astype(int)
    df["frequency"] = df["frequency"].round().astype(int)
    df["monetary"] = df["monetary"].astype(float)
    report["clean_rows"] = int(len(df))
    return df.reset_index(drop=True), report


def build_rfm_summary(rfm: pd.DataFrame, report: dict) -> dict:
    """Ringkasan setara build_dashboard; metrik berbasis tanggal tidak tersedia (None/kosong)."""
    total_orders = int(rfm["frequency"].sum())
    total_sales = float(rfm["monetary"].sum())
    return {
        "source": "rfm_import",
        "import_report": report,
        "total_customers": int(len(rfm)),
        "total_orders": total_orders,
        "total_sales": round(total_sales, 2),
        "average_order_value": round(total_sales / total_orders, 2) if total_orders else 0.0,
        "repeat_purchase_rate": round(float((rfm["frequency"] > 1).mean() * 100), 2),
        "average_recency": round(float(rfm["recency"].mean()), 2),
        "date_start": None,
        "date_end": None,
        "monthly_sales": [],
    }