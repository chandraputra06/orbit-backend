from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import SegmentResult, User
from app.db.repositories.analyses import require_analysis

router = APIRouter(prefix="/analyses")


@router.get("/{analysis_id}/insights")
def insights(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    analysis = require_analysis(analysis_id, db, user)
    if "fuzzy" not in analysis.summary:
        return {"status": "not_run", "items": []}
    results = db.scalars(select(SegmentResult.result).where(SegmentResult.analysis_id == analysis_id))
    counts = Counter((r["segment"], r["recommended_action"]) for r in results)
    return {"status": "completed", "items": [
        dict(segment=segment, recommended_action=action, customers=count)
        for (segment, action), count in counts.most_common()]}
