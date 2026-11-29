"""Endpoint tambahan yang dibutuhkan frontend (riwayat, overview, EDA, evaluasi, prediksi batch)."""
import gzip
import io

import pandas as pd


def test_list_analyses_contains_status_and_counts(client, analyst_headers, fitted_analysis, transactions_file):
    pending = client.post("/api/v1/analyses", headers=analyst_headers, files=transactions_file).json()
    items = {i["analysis_id"]: i for i in client.get("/api/v1/analyses", headers=analyst_headers).json()}
    done, todo = items[fitted_analysis], items[pending["analysis_id"]]
    assert done["model_status"] == "completed" and done["n_clusters"] == 4
    assert todo["model_status"] == "not_run" and todo["n_clusters"] is None
    assert done["source"] == "transactions" and done["total_customers"] == 40
    assert list(items)[0] == pending["analysis_id"]                      # terbaru di atas


def test_overview_contains_cleaning_report(client, analyst_headers, fitted_analysis):
    ov = client.get(f"/api/v1/analyses/{fitted_analysis}/overview", headers=analyst_headers).json()
    c = ov["cleaning"]
    removed = c["missing_values"] + c["cancellations"] + c["non_positive"] + c["duplicates"]
    assert removed == ov["removed_rows"] and c["clean_rows"] == ov["clean_rows"]
    assert ov["model_status"] == "completed"


def test_eda_has_tail_bin_scaled_and_correlations(client, analyst_headers, fitted_analysis):
    eda = client.get(f"/api/v1/analyses/{fitted_analysis}/eda", headers=analyst_headers).json()
    for feature in ("recency", "frequency", "monetary"):
        dist = eda["rfm_distributions"][feature]
        assert sum(b["count"] for b in dist["bins"]) == 40
        assert "iqr_outliers" in dist["stats"]
        assert sum(b["count"] for b in eda["rfm_distributions_scaled"][feature]) == 40
    assert eda["correlations"]["method"] == "spearman" and eda["correlations"]["rf"] < 0


def test_evaluation_has_convergence_and_sweep(client, analyst_headers, fitted_analysis):
    ev = client.get(f"/api/v1/analyses/{fitted_analysis}/evaluation", headers=analyst_headers).json()
    assert ev["iterations"] == len(ev["objective_history"]) and ev["converged"] is True
    assert [row["c"] for row in ev["sweep"]] == [2, 3, 4, 5, 6]
    assert {"fpc", "pe", "xie_beni", "silhouette", "dbi"} <= set(ev["sweep"][0])


def test_predict_batch(client, analyst_headers, fitted_analysis):
    buf = io.StringIO()
    pd.DataFrame({"CustomerID": ["N1", "N2", "N3"], "Recency": [3, 60, 300],
                  "Frequency": [20, 3, 1], "Monetary": [9000, 900, 50]}).to_csv(buf, index=False)
    r = client.post(f"/api/v1/analyses/{fitted_analysis}/predict-batch", headers=analyst_headers,
                    files={"file": ("baru.csv", buf.getvalue().encode(), "text/csv")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 3 and [i["customer_id"] for i in body["items"]] == ["N1", "N2", "N3"]
    scores = [i["loyalty_score"] for i in body["items"]]
    assert scores[0] > scores[1] > scores[2]


def test_large_json_is_gzipped(client, analyst_headers, fitted_analysis):
    r = client.get(f"/api/v1/analyses/{fitted_analysis}/segments",
                   headers={**analyst_headers, "Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"
