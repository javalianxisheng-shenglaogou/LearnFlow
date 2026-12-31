"""v1 版本 API 路由汇总。"""
from fastapi import APIRouter

from app.api.v1 import (
    account,
    auth,
    coding,
    conversations,
    exercises,
    goals,
    health,
    notes,
    paths,
    profile,
    progress,
    reports,
    resources,
    search,
    units,
    wrong_questions,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(goals.router)
api_router.include_router(paths.router)
api_router.include_router(units.router)
api_router.include_router(progress.router)
api_router.include_router(conversations.router)
api_router.include_router(search.router)
api_router.include_router(exercises.router)
api_router.include_router(wrong_questions.router)
api_router.include_router(resources.router)
api_router.include_router(coding.router)
api_router.include_router(reports.router)
api_router.include_router(account.router)
api_router.include_router(notes.router)
