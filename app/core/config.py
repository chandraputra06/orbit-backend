from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://orbit:orbit_dev_password@localhost:5432/orbit"
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    max_upload_mb: int = 25

    # Autentikasi (FR-01–FR-04, NFR-08)
    jwt_secret: str = "dev-only-ganti-di-env-dengan-string-acak-panjang"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60          # sesi berakhir otomatis
    allow_registration: bool = True                # daftar mandiri selalu sebagai Analyst
    first_admin_email: str | None = None           # admin pertama dibuat saat startup bila belum ada
    first_admin_password: str | None = None
    first_admin_name: str = "Administrator"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(',') if x.strip()]

settings = Settings()