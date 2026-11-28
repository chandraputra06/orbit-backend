from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db.models import User


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip().lower()))


def require_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    return user


def create_user(db: Session, email: str, full_name: str, password: str, role: str = "analyst") -> User:
    if get_by_email(db, email) is not None:
        raise HTTPException(status_code=409, detail="Email sudah terdaftar")
    user = User(email=email.strip().lower(), full_name=full_name.strip(),
                hashed_password=hash_password(password), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def count_active_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)
                     .where(User.role == "admin", User.is_active.is_(True)))


def ensure_first_admin(db: Session) -> User | None:
    """Buat akun Admin dari FIRST_ADMIN_EMAIL/FIRST_ADMIN_PASSWORD bila belum ada Admin sama sekali."""
    if not (settings.first_admin_email and settings.first_admin_password):
        return None
    if db.scalar(select(func.count()).select_from(User).where(User.role == "admin")):
        return None
    existing = get_by_email(db, settings.first_admin_email)
    if existing is not None:                       # email sudah dipakai Analyst → naikkan jadi Admin
        existing.role, existing.is_active = "admin", True
        db.commit()
        return existing
    return create_user(db, settings.first_admin_email, settings.first_admin_name,
                       settings.first_admin_password, role="admin")