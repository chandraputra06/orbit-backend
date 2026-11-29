## Autentikasi dan peran

| Peran | Akses |
|---|---|
| **Admin** | Kelola akun: `GET/POST /api/v1/users`, `GET/PATCH/DELETE /api/v1/users/{id}` |
| **Analyst** | Semua endpoint analisis (`/api/v1/analyses/...`) |

- Login frontend: `POST /api/v1/auth/login` dengan JSON `{"email", "password"}`, lalu kirim header
  `Authorization: Bearer <access_token>` di setiap request. Token berlaku `ACCESS_TOKEN_EXPIRE_MINUTES` menit.
- Swagger: klik **Authorize**, isi email di kolom *username* dan kata sandi.
- `POST /api/v1/auth/register` membuat akun Analyst (matikan dengan `ALLOW_REGISTRATION=false`).
- `POST /api/v1/auth/logout` mencabut semua token milik pengguna tersebut.
- Admin pertama dibuat otomatis saat startup dari `FIRST_ADMIN_EMAIL` dan `FIRST_ADMIN_PASSWORD` bila belum ada Admin.

## Alur endpoint analisis

1. `POST /api/v1/analyses` (transaksi CSV/XLSX) atau `POST /api/v1/analyses/import-rfm` (RFM olahan)
2. `POST /api/v1/analyses/{id}/run` — menjalankan FCM + Mamdani
3. `GET /api/v1/analyses/{id}/segments?limit=&offset=&segment=&level=&search=&sort=`
4. `GET /api/v1/analyses/{id}/customers/{customer_id}`, `/membership-functions`, `/rules`, `/evaluation`, `/insights`
5. `GET /api/v1/analyses/{id}/export?format=csv|xlsx|pdf`

## Deploy ke Railway

1. **New Project → Deploy from GitHub repo** → pilih repo ini (branch `main`).
2. **+ New → Database → PostgreSQL** di proyek yang sama.
3. Service backend → **Variables**:

   ```dotenv
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   JWT_SECRET=<hasil: python -c "import secrets; print(secrets.token_urlsafe(48))">
   CORS_ORIGINS=https://<nama-frontend>.vercel.app
   MAX_UPLOAD_MB=60
   FIRST_ADMIN_EMAIL=<email admin>
   FIRST_ADMIN_PASSWORD=<password admin>
   ```

   URL `postgresql://` dari Railway otomatis diubah ke driver `psycopg` oleh `app/core/config.py`.
4. **Settings → Deploy → Custom Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. **Settings → Deploy → Healthcheck Path**: `/health`
6. **Settings → Networking → Generate Domain**, lalu isi `VITE_API_BASE=https://<domain-railway>/api/v1` di frontend.

Backend menolak start bila `JWT_SECRET` masih bawaan dan database bukan `localhost`.