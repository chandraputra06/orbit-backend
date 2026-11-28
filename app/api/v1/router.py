from fastapi import APIRouter, Depends
from app.api.v1.endpoints import (health, auth, users, upload, dashboard,
                                  analytics, fuzzy, customers, insights, export)
from app.core.security import ANALYSIS_ROLES, require_role

api_router = APIRouter()

# Publik
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, tags=["Auth"])

# Admin (pemeriksaan peran ada di masing-masing endpoint users.py)
api_router.include_router(users.router, tags=["Users (Admin)"])

# Analisis — wajib login sebagai Analyst
analysis_access = [Depends(require_role(*ANALYSIS_ROLES))]
api_router.include_router(upload.router, tags=["Upload"], dependencies=analysis_access)
api_router.include_router(dashboard.router, tags=["Dashboard"], dependencies=analysis_access)
api_router.include_router(analytics.router, tags=["Analyses"], dependencies=analysis_access)
api_router.include_router(fuzzy.router, tags=["Fuzzy Mamdani"], dependencies=analysis_access)
api_router.include_router(customers.router, tags=["Customers"], dependencies=analysis_access)
api_router.include_router(insights.router, tags=["Insights"], dependencies=analysis_access)
api_router.include_router(export.router, tags=["Export"], dependencies=analysis_access)