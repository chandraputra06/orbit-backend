from io import BytesIO, StringIO

import pandas as pd


def test_export_csv(client, analyst_headers, fitted_analysis):
    r = client.get(f"/api/v1/analyses/{fitted_analysis}/export", params={"format": "csv"}, headers=analyst_headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    df = pd.read_csv(StringIO(r.content.decode("utf-8-sig")))
    assert len(df) == 40
    assert {"customer_id", "recency", "frequency", "monetary", "segment", "loyalty_score", "level",
            "recommended_action"} <= set(df.columns)


def test_export_xlsx_has_all_sheets(client, analyst_headers, fitted_analysis):
    r = client.get(f"/api/v1/analyses/{fitted_analysis}/export", params={"format": "xlsx"}, headers=analyst_headers)
    assert r.status_code == 200
    sheets = pd.read_excel(BytesIO(r.content), sheet_name=None)
    assert list(sheets) == ["Pelanggan", "Ringkasan Segmen", "Level Loyalitas", "Evaluasi",
                            "Fungsi Keanggotaan", "Aturan"]
    assert len(sheets["Pelanggan"]) == 40 and len(sheets["Aturan"]) == 27
    assert sheets["Ringkasan Segmen"]["customers"].sum() == 40


def test_export_pdf(client, analyst_headers, fitted_analysis):
    r = client.get(f"/api/v1/analyses/{fitted_analysis}/export", params={"format": "pdf"}, headers=analyst_headers)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_export_requires_fitted_model_and_valid_format(client, analyst_headers, transactions_file):
    aid = client.post("/api/v1/analyses", headers=analyst_headers, files=transactions_file).json()["analysis_id"]
    assert client.get(f"/api/v1/analyses/{aid}/export", headers=analyst_headers).status_code == 409
    assert client.get(f"/api/v1/analyses/{aid}/export", params={"format": "doc"},
                      headers=analyst_headers).status_code == 422
    assert client.get(f"/api/v1/analyses/{aid}/export").status_code == 401