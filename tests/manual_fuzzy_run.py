"""Run the same ORBIT pipeline as the API and export its customer results."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.preprocessing import clean_transactions
from app.services.rfm import calculate_rfm
from app.services.membership import FEATURES
from app.services.segmentation import train
from app.utils.file_handler import read_dataset


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "OnlineRetail.xlsx"
    output = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("hasil_fuzzy.csv")
    cleaned = clean_transactions(read_dataset(path.name, path.read_bytes()))
    rfm = calculate_rfm(cleaned)
    model, items = train(rfm[list(FEATURES)].to_numpy())
    results = pd.DataFrame(items)
    results["customer_id"] = rfm["customer_id"]
    print(results["segment"].value_counts())
    print(results["level"].value_counts())
    print(model["metrics"])
    results.rename(columns={"customer_id": "CustomerID", **{k: k.title() for k in FEATURES}}).to_csv(output, index=False)
    print(f"Tersimpan: {output}")


if __name__ == "__main__":
    main()
