import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Analysis, CustomerRFM, SegmentResult
from app.db.repositories.analyses import require_analysis
from app.schemas.fuzzy import MembershipFunctions, PredictionInput, PredictionResult, RunOptions
from app.services.fuzzy_mamdani import LEVELS, CUTPOINTS, explain
from app.services.membership import FEATURES, TERMS, degrees
from app.services.segmentation import apply_model, train

router = APIRouter(prefix="/analyses")


def fitted(analysis_id, db):
    model = require_analysis(analysis_id, db).summary.get("fuzzy")
    if model is None:
        raise HTTPException(409, "Jalankan model fuzzy untuk analisis ini terlebih dahulu.")
    return model


@router.post("/{analysis_id}/run")
def run(analysis_id: str, options: RunOptions = RunOptions(), db: Session = Depends(get_db)):
    analysis = db.scalar(select(Analysis).where(Analysis.id == analysis_id).with_for_update())
    if analysis is None:
        raise HTTPException(404, "Analisis tidak ditemukan")
    rows = db.execute(select(CustomerRFM.customer_id, CustomerRFM.recency, CustomerRFM.frequency,
                             CustomerRFM.monetary).where(CustomerRFM.analysis_id == analysis_id)
                      .order_by(CustomerRFM.id)).all()
    try:
        model, items = train([row[1:] for row in rows], **options.fcm.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.execute(delete(SegmentResult).where(SegmentResult.analysis_id == analysis_id))
    db.add_all([SegmentResult(analysis_id=analysis_id, customer_id=row.customer_id, result=item)
                for row, item in zip(rows, items)])
    analysis.summary = {**analysis.summary, "fuzzy": model}
    db.commit()
    return {"analysis_id": analysis_id, "status": "completed", "total_customers": len(items)}


@router.get("/{analysis_id}/segments")
def segments(analysis_id: str, db: Session = Depends(get_db)):
    model = require_analysis(analysis_id, db).summary.get("fuzzy")
    if model is None:
        return {"status": "not_run", "message": "Analisis fuzzy belum dijalankan.", "items": []}
    rows = db.scalars(select(SegmentResult).where(SegmentResult.analysis_id == analysis_id)
                      .order_by(SegmentResult.customer_id))
    return {"status": "completed", "items": [dict(customer_id=r.customer_id, **r.result) for r in rows],
            "names": model["names"], "centers": model["centers"], "metrics": model["metrics"]}


@router.get("/{analysis_id}/membership-functions", response_model=MembershipFunctions)
def membership_functions(analysis_id: str, db: Session = Depends(get_db)):
    model = fitted(analysis_id, db)
    curves = {}
    for feature, peaks in model["membership_functions"].items():
        knots = np.unique(peaks)
        curves[feature] = [{"x": float(x), **dict(zip(TERMS, mu.tolist()))}
                           for x, mu in zip(knots, degrees(knots, peaks))]
    return {"features": FEATURES, "terms": TERMS, "peaks": model["membership_functions"],
            "mf_centers": model["mf_centers"], "curves": curves,
            "config": {"fcm": {key: model[key] for key in ("c", "m", "seed")},
                       "mf_clusters": model["mf_clusters"], "levels": LEVELS, "cutpoints": CUTPOINTS}}


@router.get("/{analysis_id}/rules")
def rules(analysis_id: str, db: Session = Depends(get_db)):
    return {"items": fitted(analysis_id, db)["rules"]}


@router.get("/{analysis_id}/evaluation")
def evaluation(analysis_id: str, db: Session = Depends(get_db)):
    return fitted(analysis_id, db)["metrics"]


@router.post("/{analysis_id}/predict", response_model=PredictionResult)
def predict(analysis_id: str, data: PredictionInput, db: Session = Depends(get_db)):
    model = fitted(analysis_id, db)
    values = np.array([[data.recency, data.frequency, data.monetary]], dtype=float)
    items, _, _ = apply_model(values, model)
    return {**items[0], "explanation": explain(items[0], model)}
