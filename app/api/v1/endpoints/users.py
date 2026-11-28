"""Kelola akun pengguna — khusus Admin (FR-04)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, require_role
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import users
from app.schemas.auth import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/users")
admin_only = require_role("admin")


@router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.created_at)).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    return users.create_user(db, body.email, body.full_name, body.password, body.role)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    return users.require_user(db, user_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    user = users.require_user(db, user_id)
    loses_admin = user.role == "admin" and (body.role == "analyst" or body.is_active is False)
    if loses_admin and user.id == admin.id:
        raise HTTPException(status_code=400, detail="Tidak dapat menurunkan peran atau menonaktifkan akun sendiri")
    if loses_admin and users.count_active_admins(db) <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus ada satu Admin aktif")

    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    revoke = False
    if body.password is not None:
        user.hashed_password, revoke = hash_password(body.password), True
    if body.role is not None and body.role != user.role:
        user.role, revoke = body.role, True
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active, revoke = body.is_active, True
    if revoke:                                    # paksa login ulang setelah perubahan keamanan
        user.token_version += 1
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    user = users.require_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus akun sendiri")
    db.delete(user)
    db.commit()