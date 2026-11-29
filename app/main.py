from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from app.core.config import settings
from app.db.database import Base, SessionLocal, engine
from app.db.migrations import ensure_analysis_owner_column
from app.db.repositories.users import ensure_first_admin
from app.db import models  # noqa: F401 -- register database tables
from app.api.v1.router import api_router

# Nilai bawaan di kode & .env.example — tidak boleh dipakai di server.
INSECURE_JWT_SECRETS = {"dev-only-ganti-di-env-dengan-string-acak-panjang", "ganti-dengan-string-acak-minimal-32-karakter"}

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.jwt_secret in INSECURE_JWT_SECRETS and "localhost" not in settings.database_url:
        raise RuntimeError("JWT_SECRET wajib diisi dengan string acak di server (lihat .env.example)")
    Base.metadata.create_all(bind=engine)  # Untuk starter; gunakan Alembic saat schema berkembang
    ensure_analysis_owner_column(engine)
    with SessionLocal() as db:
        ensure_first_admin(db)              # FIRST_ADMIN_EMAIL / FIRST_ADMIN_PASSWORD dari .env
    yield

app = FastAPI(title="ORBIT Backend API", version="0.2.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)   # respons JSON besar (segments) dikompres
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition"])   # agar FE bisa membaca nama file ekspor
app.include_router(api_router, prefix="/api/v1")
# Pertahankan URL health lama untuk pengecekan kompatibilitas starter.
@app.get("/health", tags=["Health"])
def legacy_health():
    return {"status": "ok", "service": "orbit-backend"}
