from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, get_current_user, verify_password
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import users
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth")


def _authenticate(db: Session, email: str, password: str) -> User:
    user = users.get_by_email(db, email)
    if user is None or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Email atau kata sandi salah")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Akun dinonaktifkan. Hubungi Admin.")
    return user


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    """Login untuk frontend (JSON). Simpan access_token dan kirim sebagai `Authorization: Bearer <token>`."""
    user = _authenticate(db, body.email, body.password)
    token, expires_in = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": user}


@router.post("/token", summary="Login form (untuk tombol Authorize di Swagger)")
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _authenticate(db, form.username, form.password)
    access_token, _ = create_access_token(user)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    """Daftar akun baru. Akun hasil daftar mandiri selalu berperan Analyst."""
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="Pendaftaran dinonaktifkan. Hubungi Admin.")
    return users.create_user(db, body.email, body.full_name, body.password, role="analyst")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Mencabut semua token milik pengguna ini (token lama langsung ditolak)."""
    user.token_version += 1
    db.commit()