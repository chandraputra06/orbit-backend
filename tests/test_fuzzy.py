import numpy as np
from io import BytesIO
import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


from app.api.v1.endpoints import fuzzy, customers, insights, upload
from app.schemas.fuzzy import PredictionInput, RunOptions, FCMOptions
from app.db.database import Base
from app.db.models import User
from app.db.repositories.users import create_user
from app.services.fuzzy_mamdani import infer, RULES, LEVELS, centroid
from app.services.membership import derive_mf, degrees


def test_rules_and_shoulders():
    peaks = derive_mf([[1, 2, 50], [10, 5, 100], [40, 12, 300]])
    rows = [[peaks[k][i] for k, i in zip(peaks, (r, f, m))] for r, f, m, _ in RULES]
    scores, labels, fires = infer(np.array(rows), peaks)
    np.testing.assert_allclose(fires, np.eye(27))
    assert list(labels) == [LEVELS[out] for _, _, _, out in RULES]
    np.testing.assert_allclose([min(scores), max(scores)], [25/3, 100-25/3])
    _, labels, _ = infer(np.array([[0, 20, 9000], [80, 1, 1]]), peaks)
    assert labels.tolist() == ["Sangat Tinggi", "Sangat Rendah"]
    np.testing.assert_allclose(degrees([1], [1, 1, 1]), [[0, 1, 0]])


def test_centroid_against_dense_numerical_integral():
    strengths = np.random.default_rng(42).random((18, 5))
    z = np.linspace(0, 100, 10001)
    triangles = np.maximum(0, 1 - abs(z - np.arange(5)[:, None] * 25) / 25)
    aggregated = np.minimum(strengths[:, :, None], triangles).max(axis=1)
    weights = np.ones_like(z)
    weights[[0, -1]] = .5
    expected = (aggregated @ (weights * z)) / (aggregated @ weights)
    np.testing.assert_allclose(centroid(strengths), expected, atol=1e-5)


def test_upload_run_read_predict_and_retry():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    csv = "CustomerID,InvoiceNo,InvoiceDate,Quantity,UnitPrice\n" + "\n".join(
        f"{i},{i}-{j},2025-01-{i:02},1,{i*10}" for i in range(1, 9) for j in range(i))
    with Session(engine) as db:
        owner = create_user(db, "owner@orbit.id", "Analyst", "analis12345")
        owner_id = owner.id
        file = UploadFile(filename="retail.csv", file=BytesIO(csv.encode()))
        analysis_id = upload.upload_analysis(file, db, owner).analysis_id
        assert fuzzy.segments(analysis_id, db, owner)["status"] == "not_run"
        fuzzy.run(analysis_id, RunOptions(), db, owner)
    with Session(engine) as db:
        owner = db.get(User, owner_id)
        results = fuzzy.segments(analysis_id, db, owner)
        assert len(results["items"]) == 8
        detail = customers.customer_detail(analysis_id, "3", db, owner)
        assert {k: v for k, v in detail.items() if k != "explanation"} in results["items"]
        assert np.isclose(sum(detail["membership"]), 1)
        values = PredictionInput(**detail)
        prediction = fuzzy.predict(analysis_id, values, db, owner)
        np.testing.assert_allclose(prediction["membership"], detail["membership"])
        assert prediction["loyalty_score"] == detail["loyalty_score"]
        assert prediction["explanation"] == detail["explanation"]
        explanation = detail["explanation"]
        active = explanation["active_rules"]
        assert active[0]["id"] == detail["dominant_rule"]
        assert active[0]["activation"] == detail["activation"]
        for rule in active:
            assert rule["activation"] == min(mu[rule[key]] for key, mu in explanation["input_memberships"].items())
        assert sum(explanation["cluster_memberships"].values()) == pytest.approx(1)
        assert fuzzy.evaluation(analysis_id, db, owner)["rule_coverage"] == 1
        assert len(fuzzy.rules(analysis_id, db, owner)["items"]) == 27
        mf = fuzzy.membership_functions(analysis_id, db, owner)
        assert mf["peaks"] == derive_mf(mf["mf_centers"])
        assert sum(row["customers"] for row in insights.insights(analysis_id, db, owner)["items"]) == 8
        with pytest.raises(HTTPException) as error:
            fuzzy.run(analysis_id, RunOptions(fcm=FCMOptions(c=8)), db, owner)
        assert error.value.status_code == 422
        assert fuzzy.segments(analysis_id, db, owner) == results
        fuzzy.run(analysis_id, RunOptions(), db, owner)
        assert fuzzy.segments(analysis_id, db, owner) == results
