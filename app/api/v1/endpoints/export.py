from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import SegmentResult, User
from app.db.repositories.analyses import require_analysis
from app.services.export import results_frame, to_csv, to_pdf, to_xlsx

router = APIRouter(prefix="/analyses")

MEDIA_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@router.get("/{analysis_id}/export", response_class=Response,
            responses={200: {"content": {m: {} for m in MEDIA_TYPES.values()}}})
def export(analysis_id: str, format: Literal["csv", "xlsx", "pdf"] = Query("csv"),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Unduh hasil segmentasi: `csv` / `xlsx` (per pelanggan + ringkasan) atau `pdf` (laporan ringkas)."""
    analysis = require_analysis(analysis_id, db, user)
    model = analysis.summary.get("fuzzy")
    if model is None:
        raise HTTPException(409, "Jalankan model fuzzy untuk analisis ini terlebih dahulu.")
    rows = db.execute(select(SegmentResult.customer_id, SegmentResult.result)
                      .where(SegmentResult.analysis_id == analysis_id)
                      .order_by(SegmentResult.customer_id)).all()
    df = results_frame(rows, model)
    content = {"csv": lambda: to_csv(df), "xlsx": lambda: to_xlsx(df, model),
               "pdf": lambda: to_pdf(df, model, analysis)}[format]()
    filename = f"orbit_{analysis_id[:8]}.{format}"
    return Response(content, media_type=MEDIA_TYPES[format],
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
