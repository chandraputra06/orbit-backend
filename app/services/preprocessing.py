from dataclasses import dataclass, field
import numpy as np
import pandas as pd

REQUIRED_COLUMNS = {"InvoiceNo", "InvoiceDate", "CustomerID", "Quantity", "UnitPrice"}

def clean_transactions_with_report(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Bersihkan transaksi dan catat jumlah baris yang dibuang di setiap langkah."""
    missing = REQUIRED_COLUMNS - set(raw.columns)
    if missing:
        raise ValueError(f"Kolom wajib tidak ditemukan: {', '.join(sorted(missing))}")
    df = raw.copy()
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["UnitPrice"] = pd.to_numeric(df["UnitPrice"], errors="coerce")
    report = {"raw_rows": int(len(df))}

    before = len(df)
    df = df.dropna(subset=["CustomerID", "InvoiceNo", "InvoiceDate", "Quantity", "UnitPrice"])
    report["missing_values"] = before - len(df)          # CustomerID kosong / tanggal & angka tidak valid

    before = len(df)
    df = df[~df["InvoiceNo"].astype(str).str.upper().str.startswith("C")]
    report["cancellations"] = before - len(df)           # invoice pembatalan berawalan "C"

    before = len(df)
    df = df[(df["Quantity"] > 0) & (df["UnitPrice"] > 0)]
    report["non_positive"] = before - len(df)            # Quantity atau UnitPrice <= 0

    before = len(df)
    df = df.drop_duplicates().copy()
    report["duplicates"] = before - len(df)

    if df.empty:
        raise ValueError("Tidak ada transaksi valid setelah cleaning")
    df["TotalAmount"] = df["Quantity"] * df["UnitPrice"]
    report["clean_rows"] = int(len(df))
    return df, report


def clean_transactions(raw: pd.DataFrame) -> pd.DataFrame:
    return clean_transactions_with_report(raw)[0]


@dataclass
class RFMScaler:
    """Transformasi fitur: x' = ln(1 + x) (opsional), lalu z = (x' - μ) / σ.

    Alasan:
    * Distribusi Frequency & Monetary sangat miring ke kanan (skewness > 10). Tanpa log,
      segelintir pelanggan grosir akan mendominasi jarak Euclidean dan menjadi cluster sendiri.
    * z-score membuat ketiga fitur berskala sama sehingga bobotnya setara pada perhitungan jarak.
    Parameter μ dan σ disimpan agar pelanggan baru ditransformasi dengan cara yang sama persis.
    """
    use_log: bool = True
    mean_: np.ndarray | None = field(default=None, repr=False)
    std_: np.ndarray | None = field(default=None, repr=False)

    def _log(self, X):
        X = np.asarray(X, dtype=float)
        return np.log1p(X) if self.use_log else X

    def fit(self, X):
        L = self._log(X)
        self.mean_ = L.mean(axis=0)
        self.std_ = L.std(axis=0)  # simpangan baku populasi (ddof=0)
        self.std_[self.std_ == 0] = 1.0
        return self

    def transform(self, X):
        return (self._log(X) - self.mean_) / self.std_

    def fit_transform(self, X):
        return self.fit(X).transform(X)

    def inverse_transform(self, Z):
        L = np.asarray(Z, dtype=float) * self.std_ + self.mean_
        return np.expm1(L) if self.use_log else L
