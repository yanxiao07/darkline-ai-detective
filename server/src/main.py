"""
暗线 (Shadow Thread) — 悬疑推理调查游戏 · 服务端入口
=====================================================

FastAPI 应用主入口文件。负责：
1. 创建 FastAPI 应用实例 + 生命周期管理（数据库初始化）
2. 配置 CORS 中间件（允许前端跨域请求）
3. 挂载 API 路由模块（cases / investigations / sites / notes）
4. 提供健康检查端点

启动方式:
    python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

技术栈:
    - FastAPI (异步 Web 框架): 路由、中间件、DI
    - SQLAlchemy 2.0 async: ORM + 异步引擎
    - LangChain + LangChain-OpenAI: LLM 调用抽象层
    - Pydantic v2: 数据验证与序列化
"""
from contextlib import asynccontextmanager
from pathlib import Path
import os
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from src.db.engine import engine
from src.db.models import Base
from src.routes.cases import router as cases_router
from src.routes.investigations import router as investigations_router
from src.routes.conversations import router as conversations_router
from src.routes.sites import router as sites_router
from src.routes.notes import router as notes_router
from src.routes.settings import router as settings_router
from src.routes.audio import router as audio_router
from src.config import BUNDLE_DIR, WEB_DIR, settings as app_settings


# ═══════════════════════════════════════════
# FastAPI 生命周期
# ═══════════════════════════════════════════

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI 生命周期上下文管理器。

    启动阶段:
    1. 确保数据目录存在 (data/cases, data/investigations)
    2. 异步创建/迁移数据库表 (SQLAlchemy Base.metadata.create_all)

    关闭阶段:
    3. 释放数据库引擎连接 (可选，uvicorn 退出时自动处理)
    """
    # All mutable state belongs to the resolved runtime data directory. In a
    # frozen build the application bundle must remain read-only.
    app_settings.cases_dir.mkdir(parents=True, exist_ok=True)
    app_settings.investigations_dir.mkdir(parents=True, exist_ok=True)

    # 创建数据库表（异步执行 DDL）
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # 轻量迁移：为旧库补充生成 token 统计列
        from sqlalchemy import text as _text
        try:
            await conn.execute(_text(
                "ALTER TABLE cases ADD COLUMN generation_tokens INTEGER DEFAULT 0"
            ))
        except Exception:
            pass  # 列已存在

    # 注册教程案件（如果不存在）
    bundled_tutorial_path = BUNDLE_DIR / "seed" / "tutorial_001.json"
    source_tutorial_path = Path(__file__).parent.parent / "data" / "cases" / "tutorial_001.json"
    tutorial_path = app_settings.cases_dir / "tutorial_001.json"
    from src.runtime_paths import copy_seed_file, restore_tutorial_images
    copy_seed_file(bundled_tutorial_path if bundled_tutorial_path.exists() else source_tutorial_path, tutorial_path)
    seed_dir = BUNDLE_DIR / "seed" if bundled_tutorial_path.exists() else Path(__file__).parent.parent / "seed"
    restore_tutorial_images(seed_dir, app_settings.data_dir)
    if tutorial_path.exists():
        from src.db.models import CaseRecord
        from src.services.case_service import case_service
        import json as _json
        tutorial_data = _json.loads(tutorial_path.read_text(encoding="utf-8"))
        async with engine.begin() as conn:
            from sqlalchemy import select as _select
            result = await conn.execute(_select(CaseRecord).where(CaseRecord.id == "tutorial_001"))
            if not result.scalar_one_or_none():
                from datetime import datetime as _dt
                await conn.execute(
                    CaseRecord.__table__.insert().values(
                        id="tutorial_001",
                        title=tutorial_data.get("title", ""),
                        crime_type=tutorial_data.get("crime_type", "theft"),
                        difficulty="easy",
                        location=tutorial_data.get("location", ""),
                        generated_at=_dt.now(),
                        status="ready",
                        json_path=str(tutorial_path),
                        clue_count=len(tutorial_data.get("clues", [])),
                        character_count=len(tutorial_data.get("characters", [])),
                    )
                )
            else:
                # The shipped tutorial can gain clues between versions. Refresh
                # its index counts while preserving the player's investigations.
                await conn.execute(
                    CaseRecord.__table__.update().where(CaseRecord.id == "tutorial_001").values(
                        clue_count=len(tutorial_data.get("clues", [])),
                        character_count=len(tutorial_data.get("characters", [])),
                    )
                )

    from src.services.seed_service import register_fixed_cases
    async with engine.begin() as conn:
        await register_fixed_cases(conn, seed_dir, app_settings.cases_dir)

    from src.services.image_jobs import image_jobs
    image_jobs.start()
    try:
        yield
    finally:
        # https://fastapi.tiangolo.com/advanced/events/#lifespan
        try:
            await image_jobs.shutdown()
        finally:
            await engine.dispose()


# ═══════════════════════════════════════════
# FastAPI 应用实例
# ═══════════════════════════════════════════

app = FastAPI(
    title="暗线 API",
    description="悬疑推理调查游戏后端 —— AI生成案件、线索发现、推理评估、虚拟网站",
    version="0.2.4",
    lifespan=lifespan,
)

# ═══════════════════════════════════════════
# CORS 中间件
# ═══════════════════════════════════════════
# Vite forwards API requests in development. Release pages share the API origin.
dev_origins = []
if not getattr(sys, "frozen", False):
    dev_origins = [f"http://{host}:3000" for host in ("localhost", "127.0.0.1", "[::1]")]
    if dev_origin := os.getenv("DARKLINE_DEV_ORIGIN"):
        dev_origins.append(dev_origin.rstrip("/"))
app.add_middleware(
    CORSMiddleware, allow_origins=dev_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
)


@app.middleware("http")
async def verify_browser_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if origin != str(request.base_url).rstrip("/") and origin not in dev_origins:
            return JSONResponse({"detail": "请求来源不被允许。"}, status_code=403)
    return await call_next(request)


# ═══════════════════════════════════════════
# 路由注册
# ═══════════════════════════════════════════
# 每个路由模块通过 APIRouter 定义各自的 prefix 和 tags
app.include_router(cases_router)
app.include_router(investigations_router)
app.include_router(conversations_router)
app.include_router(sites_router)
app.include_router(notes_router)
app.include_router(settings_router)       # /api/settings          用户配置
app.include_router(audio_router)          # /api/audio             自定义背景音乐

# 生图模型绘制的案件插图（人物肖像 / 现场照片）
from fastapi.staticfiles import StaticFiles as _StaticFiles
_images_dir = app_settings.data_dir / "images"
_images_dir.mkdir(parents=True, exist_ok=True)
_legacy_images_dir = _images_dir
app.mount("/media/images", _StaticFiles(directory=_legacy_images_dir), name="legacy-media-images")
app.mount("/media", _StaticFiles(directory=_images_dir), name="media")


@app.get("/api/health")
async def health():
    """健康检查端点，供启动器和本地运维探测服务状态。"""
    return {"status": "ok", "service": "暗线 API"}


# The release executable serves the compiled React application from the same
# localhost process. During source development Vite remains responsible for it.
if WEB_DIR.exists():
    _assets_dir = WEB_DIR / "assets"
    _audio_dir = WEB_DIR / "audio"
    app_settings.custom_audio_dir.mkdir(parents=True, exist_ok=True)
    if _assets_dir.exists():
        app.mount("/assets", _StaticFiles(directory=_assets_dir), name="web-assets")
    app.mount(
        "/audio/custom",
        _StaticFiles(directory=app_settings.custom_audio_dir),
        name="custom-audio",
    )
    if _audio_dir.exists():
        app.mount("/audio", _StaticFiles(directory=_audio_dir), name="web-audio")

    @app.get("/favicon.svg", include_in_schema=False)
    async def favicon():
        return FileResponse(WEB_DIR / "favicon.svg")

    @app.get("/logo.svg", include_in_schema=False)
    async def logo():
        return FileResponse(WEB_DIR / "logo.svg")

    @app.get("/{path:path}", include_in_schema=False)
    async def web_app(path: str):
        return FileResponse(WEB_DIR / "index.html")


