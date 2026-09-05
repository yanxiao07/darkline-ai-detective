"""
数据库引擎 — SQLAlchemy 2.0 异步配置
====================================

使用 SQLAlchemy 2.0 的异步 API (create_async_engine + async_sessionmaker)。
驱动为 aiosqlite，适合单机/开发场景。

关键概念:
- create_async_engine:   异步数据库引擎，支持 await 操作
- async_sessionmaker:    异步会话工厂，每次请求生成新会话
- get_db():              FastAPI 依赖注入函数，自动管理会话生命周期
"""
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from src.config import settings

# ── 异步引擎 ──
# echo=False 关闭 SQL 日志；开发调试时可设为 True
engine = create_async_engine(settings.db_url, echo=False)

# ── 异步会话工厂 ──
# expire_on_commit=False: 提交后不过期对象，避免在 FastAPI 响应序列化时触发懒加载
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncSession:
    """
    FastAPI 依赖注入：为每个请求创建独立的数据库会话。

    用法（在路由函数中）:
        @router.get("/cases")
        async def list_cases(db: AsyncSession = Depends(get_db)):
            ...

    会话在请求开始时创建，请求结束时自动关闭（通过 async with 上下文）。
    """
    async with async_session() as session:
        yield session
