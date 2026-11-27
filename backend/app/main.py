"""FastAPI 앱 생성, CORS 설정, /media StaticFiles 마운트, 라우터 등록."""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.job_manager import job_manager
from backend.app.routes import analyze, rag_script, recommend, shooting_script, titles, trends
from backend.graph.config import config
from backend.services.storage import ensure_media_root


def create_app() -> FastAPI:
    app = FastAPI(
        title="Onconc API",
        description="크리에이터 벤치마킹 & 리스크 감지 멀티 에이전트 백엔드",
        version="0.1.0",
    )

    allowed_origins_env = os.getenv(
        "CORS_ALLOW_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    allowed_origins = [origin.strip() for origin in allowed_origins_env.split(",") if origin.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    media_root = ensure_media_root()
    app.mount("/media", StaticFiles(directory=str(media_root)), name="media")

    app.include_router(trends.router)
    app.include_router(recommend.router)
    app.include_router(analyze.router)
    app.include_router(titles.router)
    app.include_router(shooting_script.router)
    app.include_router(rag_script.router)

    @app.get("/api/health", tags=["health"])
    async def health_check() -> dict[str, object]:
        return {
            "status": "ok",
            "openai_configured": config.has_openai_key,
            "youtube_configured": config.has_youtube_key,
            "jobs": job_manager.stats(),
        }

    return app


app = create_app()
