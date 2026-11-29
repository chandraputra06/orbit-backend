from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.db.repositories.analyses import require_analysis
from app.schemas.dashboard import DashboardSummary

router = APIRouter(prefix="/analyses")

@router.get("/{analysis_id}/dashboard", response_model=DashboardSummary)
def dashboard(analysis_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return require_analysis(analysis_id, db, user).summary
