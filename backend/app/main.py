"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  确保 ORM 模型已注册到 Base.metadata
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import Base, engine
from app.core.migrations import ensure_schema_updates


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 开发阶段直接建表；旧库缺失的新增列由轻量补丁补齐（后续可迁移到 Alembic）
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates(engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="智能学习伙伴后端 API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["系统"], summary="服务信息")
def root() -> dict:
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": f"{settings.api_v1_prefix}/health",
    }
