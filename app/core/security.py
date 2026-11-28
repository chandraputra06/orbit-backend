"""Hash kata sandi (Argon2), token JWT, dan pemeriksaan peran (Admin / Analyst)."""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import User

ROLES = ("admin", "analyst")
# Sesuai PRD: Admin mengelola akun, Analyst menjalankan analisis.
# Tambahkan "admin" bila Admin juga boleh membuka hasil analisis.
ANALYSIS_ROLES = ("analyst",)

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")

_INVALID_SESSION = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sesi tidak valid atau sudah berakhir. Silakan login ulang.",
    headers={"WWW-Authenticate": "Bearer"},
)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(user: User) -> tuple[str, int]:
    """Token berisi id pengguna dan versi token; berlaku access_token_expire_minutes menit."""
    lifetime = timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user.id), "ver": user.token_version,
               "exp": datetime.now(timezone.utc) + lifetime}
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(lifetime.total_seconds())


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id, version = int(payload["sub"]), int(payload["ver"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _INVALID_SESSION
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != version:
        raise _INVALID_SESSION
    return user


def require_role(*roles: str):
    """Dependency: hanya pengguna dengan salah satu peran ini yang boleh lewat."""
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Peran Anda tidak memiliki akses ke fitur ini.")
        return user
    return checker