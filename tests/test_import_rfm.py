from io import BytesIO

import pandas as pd

RFM_CSV = (b"CustomerID,Recency,Frequency,Monetary\n"
           + b"\n".join(f"{20000 + i},{[3, 30, 45, 200][i % 4] + i % 5},{[12, 4, 2, 1][i % 4]},"
                        f"{[4000, 1200, 400, 90][i % 4] + 13 * i}".encode() for i in range(40))
           + b"\n99999,-5,1,10\n99998,10,0,10\n20000,1,1,1\n,3,3,3\n")


def test_import_rfm_then_run_and_dashboard(client, analyst_headers):
    r = client.post("/api/v1/analyses/import-rfm", headers=analyst_headers,
                    files={"file": ("rfm.csv", RFM_CSV, "text/csv")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["raw_rows"] == 44 and body["total_customers"] == 40      # 4 baris tidak valid/duplikat dibuang
    aid = body["analysis_id"]

    dash = client.get(f"/api/v1/analyses/{aid}/dashboard", headers=analyst_headers)
    assert dash.status_code == 200 and dash.json()["date_start"] is None
    assert client.get(f"/api/v1/analyses/{aid}/overview", headers=analyst_headers).status_code == 200
    eda = client.get(f"/api/v1/analyses/{aid}/eda", headers=analyst_headers)
    assert eda.status_code == 200 and eda.json()["top_products_by_quantity"] == []   # EDA RFM tetap tersedia

    assert client.post(f"/api/v1/analyses/{aid}/run", headers=analyst_headers).status_code == 200
    seg = client.get(f"/api/v1/analyses/{aid}/segments", headers=analyst_headers).json()
    assert len(seg["items"]) == 40


def test_export_can_be_reimported(client, analyst_headers, fitted_analysis):
    exported = client.get(f"/api/v1/analyses/{fitted_analysis}/export", params={"format": "xlsx"},
                          headers=analyst_headers).content
    r = client.post("/api/v1/analyses/import-rfm", headers=analyst_headers,
                    files={"file": ("orbit.xlsx", exported,
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 201 and r.json()["total_customers"] == 40


def test_import_rejects_missing_columns(client, analyst_headers):
    buf = BytesIO()
    pd.DataFrame({"customer_id": [1], "recency": [3]}).to_csv(buf, index=False)
    r = client.post("/api/v1/analyses/import-rfm", headers=analyst_headers,
                    files={"file": ("rfm.csv", buf.getvalue(), "text/csv")})
    assert r.status_code == 422 and "frequency" in r.json()["detail"]
