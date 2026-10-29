from fastapi import APIRouter

from app.api.v1.endpoints import admin, auth, documents, health, retrieval, learning, quiz, dashboard

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(admin.router)
api_router.include_router(retrieval.router)

api_router.include_router(learning.router)

api_router.include_router(quiz.router)

# Step 10: read-only private learner statistics.
api_router.include_router(dashboard.router)

# Readiness endpoints only; no v2 generation enabled.
from app.api.v1.endpoints import pipeline_v2
api_router.include_router(pipeline_v2.router)
