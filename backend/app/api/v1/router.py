from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    auth,
    community,
    dashboard,
    documents,
    health,
    learning,
    pipeline_v2,
    quiz,
    retrieval,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(community.router)
api_router.include_router(admin.router)
api_router.include_router(retrieval.router)
api_router.include_router(learning.router)
api_router.include_router(quiz.router)
api_router.include_router(dashboard.router)
api_router.include_router(pipeline_v2.router)
