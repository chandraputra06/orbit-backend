from collections import Counter
from typing import Annotated

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import CustomerRFM, SegmentResult, User
from app.db.repositories.analyses import require_analysis
from app.schemas.fuzzy import MembershipFunctions, PredictionInput, PredictionResult, RunOptions
from app.services.fuzzy_mamdani import LEVELS, CUTPOINTS, explain
from app.services.membership import FEATURES, TERMS, degrees
from app.services.rfm_import import normalize_rfm
from app.services.segmentation import apply_model, train
from app.utils.file_handler import read_upload

router = APIRouter(prefix="/analyses")


def fitted(analysis_id: str, db: Session, user: User):
    model = require_analysis(analysis_id, db, user).summary.get("fuzzy")
    if model is None:
        raise HTTPException(409, "Jalankan model fuzzy untuk analisis ini terlebih dahulu.")
    return model


@router.post("/{analysis_id}/run")
def run(analysis_id: str, options: RunOptions = RunOptions(), db: Session = Depends(get_db),
        user: User = Depends(get_current_user)):
    analysis = require_analysis(analysis_id, db, user, for_update=True)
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


SORT_KEYS = ("customer_id", "loyalty_score", "segment_degree", "recency", "frequency", "monetary")


def _share(values, labels):
    counts = Counter(values)
    total = len(values) or 1
    return [{"name": label, "customers": counts.get(label, 0),
             "pct": round(100 * counts.get(label, 0) / total, 2)} for label in labels]


@router.get("/{analysis_id}/segments")
def segments(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user),
             limit: Annotated[int | None, Query(ge=1, le=5000, description="Kosong = semua")] = None,
             offset: Annotated[int, Query(ge=0)] = 0,
             segment: Annotated[str | None, Query(description="Filter segmen, mis. High Value")] = None,
             level: Annotated[str | None, Query(description="Filter level loyalitas, mis. Tinggi")] = None,
             search: Annotated[str | None, Query(description="Cari sebagian customer_id")] = None,
             sort: Annotated[str, Query(description="Kolom urut; awali '-' untuk menurun. "
                                                    "Pilihan: " + ", ".join(SORT_KEYS))] = "customer_id"):
    model = require_analysis(analysis_id, db, user).summary.get("fuzzy")
    if model is None:
        return {"status": "not_run", "message": "Analisis fuzzy belum dijalankan.", "items": []}
    key = sort.removeprefix("-")
    if key not in SORT_KEYS:
        raise HTTPException(422, f"sort tidak dikenal: {sort}. Pilihan: {', '.join(SORT_KEYS)}")

    rows = db.scalars(select(SegmentResult).where(SegmentResult.analysis_id == analysis_id)
                      .order_by(SegmentResult.customer_id))
    all_items = [dict(customer_id=r.customer_id, **r.result) for r in rows]
    items = [i for i in all_items
             if (segment is None or i["segment"] == segment)
             and (level is None or i["level"] == level)
             and (search is None or search in i["customer_id"])]
    items.sort(key=lambda i: i[key], reverse=sort.startswith("-"))
    page = items[offset:offset + limit] if limit is not None else items[offset:]

    return {"status": "completed", "total": len(items), "limit": limit, "offset": offset,
            "summary": {"segments": _share([i["segment"] for i in all_items], model["names"]),
                        "levels": _share([i["level"] for i in all_items], LEVELS)},
            "items": page, "names": model["names"], "centers": model["centers"], "metrics": model["metrics"]}


@router.get("/{analysis_id}/membership-functions", response_model=MembershipFunctions)
def membership_functions(analysis_id: str, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    model = fitted(analysis_id, db, user)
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
def rules(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"items": fitted(analysis_id, db, user)["rules"]}


@router.get("/{analysis_id}/evaluation")
def evaluation(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return fitted(analysis_id, db, user)["metrics"]


@router.post("/{analysis_id}/predict", response_model=PredictionResult)
def predict(analysis_id: str, data: PredictionInput, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)):
    model = fitted(analysis_id, db, user)
    values = np.array([[data.recency, data.frequency, data.monetary]], dtype=float)
    items, _, _ = apply_model(values, model)
    return {**items[0], "explanation": explain(items[0], model)}


MAX_BATCH_ROWS = 10_000


@router.post("/{analysis_id}/predict-batch")
def predict_batch(analysis_id: str, file: UploadFile = File(...), db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """Prediksi banyak pelanggan sekaligus dari CSV/XLSX berkolom customer_id, recency, frequency, monetary."""
    model = fitted(analysis_id, db, user)
    raw = read_upload(file)
    try:
        rfm, report = normalize_rfm(raw)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    if len(rfm) > MAX_BATCH_ROWS:
        raise HTTPException(422, f"Maksimal {MAX_BATCH_ROWS:,} baris per batch".replace(",", "."))
    items, _, _ = apply_model(rfm[list(FEATURES)].to_numpy(dtype=float), model)
    return {"total": len(items), "report": report, "names": model["names"],
            "items": [{"customer_id": cid, **item} for cid, item in zip(rfm["customer_id"], items)]}
