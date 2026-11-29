from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.db.repositories.analyses import list_owned, require_analysis

router = APIRouter(prefix="/analyses")


def _source(summary: dict) -> str:
    return "rfm_import" if summary.get("source") == "rfm_import" else "transactions"


@router.get("")
def list_analyses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Riwayat analisis (terbaru dulu) beserta status model untuk halaman Beranda & Riwayat."""
    rows = list_owned(db, user)
    items = []
    for a in rows:
        summary = a.summary or {}
        model = summary.get("fuzzy")
        items.append({
            "analysis_id": a.id,
            "filename": a.filename,
            "created_at": a.created_at.isoformat(),
            "source": _source(summary),
            "raw_rows": a.raw_rows,
            "clean_rows": a.clean_rows,
            "total_customers": summary.get("total_customers"),
            "total_sales": summary.get("total_sales"),
            "date_start": summary.get("date_start"),
            "date_end": summary.get("date_end"),
            "model_status": "completed" if model else "not_run",
            "n_clusters": model.get("c") if model else None,
        })
    return items


@router.get("/{analysis_id}/overview")
def overview(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = require_analysis(analysis_id, db, user)
    summary = a.summary or {}
    return {"analysis_id": a.id, "filename": a.filename, "created_at": a.created_at.isoformat(),
            "source": _source(summary), "raw_rows": a.raw_rows, "clean_rows": a.clean_rows,
            "removed_rows": a.raw_rows - a.clean_rows,
            "cleaning": summary.get("cleaning"), "import_report": summary.get("import_report"),
            "date_start": summary.get("date_start"), "date_end": summary.get("date_end"),
            "model_status": "completed" if summary.get("fuzzy") else "not_run"}


@router.get("/{analysis_id}/eda")
def get_eda(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    analysis = require_analysis(analysis_id, db, user)
    eda = (analysis.summary or {}).get("eda")
    if eda is None or "rfm_distributions_scaled" not in eda:
        raise HTTPException(status_code=409,
                            detail="Hasil EDA versi terbaru belum tersedia. Silakan upload ulang dataset.")
    return {"analysis_id": analysis.id, **eda}
