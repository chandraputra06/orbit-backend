from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import Analysis, User


def list_owned(db: Session, user: User) -> list[Analysis]:
    stmt = select(Analysis).where(Analysis.owner_id == user.id).order_by(Analysis.created_at.desc())
    return list(db.scalars(stmt))


def require_analysis(analysis_id: str, db: Session, user: User, *, for_update: bool = False) -> Analysis:
    stmt = select(Analysis).where(Analysis.id == analysis_id, Analysis.owner_id == user.id)
    if for_update:
        stmt = stmt.with_for_update()
    analysis = db.scalar(stmt)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analisis tidak ditemukan")
    return analysis
