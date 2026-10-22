"""
应用配置 — pydantic-settings 管理环境变量
===========================================

使用 pydantic-settings 的 BaseSettings 自动从 .env 文件和环境变量加载配置。
所有 LLM 相关的密钥/参数集中管理，避免硬编码。

配置优先级: 环境变量 > .env 文件 > 默认值
"""
import os
import sys
from pathlib import Path
from pydantic_settings import BaseSettings

from src.runtime_paths import resolve_bundled_resource_dir, resolve_runtime_data_dir


SERVER_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = resolve_runtime_data_dir(
    is_frozen=bool(getattr(sys, "frozen", False)),
    server_data_dir=SERVER_DIR / "data",
)
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
WEB_DIR = resolve_bundled_resource_dir(
    is_frozen=bool(getattr(sys, "frozen", False)),
    server_dir=SERVER_DIR,
    bundle_dir=BUNDLE_DIR,
)


class Settings(BaseSettings):
    """
    全局应用配置。

    LLM 配置:
        deepseek_api_key:  API 密钥（从环境变量 DEEPSEEK_API_KEY 读取）
        deepseek_base_url: API 端点（默认 https://api.deepseek.com/v1）
        deepseek_model:    模型名称（默认 deepseek-chat）
        temperature:        生成温度 0-1
        max_tokens:         每次请求最大输出 token 数

    路径配置:
        data_dir:            数据根目录
        db_url:              SQLite 数据库连接串（支持 aiosqlite 异步驱动）
    """

    # ── LLM / DeepSeek API ──
    deepseek_api_key: str = os.getenv(
        "LLM_API_KEY", os.getenv("OPENAI_API_KEY", os.getenv("DEEPSEEK_API_KEY", ""))
    )
    deepseek_base_url: str = os.getenv(
        "LLM_BASE_URL",
        os.getenv("OPENAI_BASE_URL", os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")),
    )
    deepseek_model: str = os.getenv(
        "LLM_MODEL", os.getenv("OPENAI_MODEL", os.getenv("DEEPSEEK_MODEL", "deepseek-chat"))
    )
    temperature: float = float(os.getenv("TEMPERATURE", "0.85"))
    max_tokens: int = int(os.getenv("MAX_TOKENS", "4096"))
    compatibility_mode: str = os.getenv("LLM_COMPATIBILITY_MODE", "auto")
    max_history_messages: int = int(os.getenv("MAX_HISTORY_MESSAGES", "20"))

    # ── 路径 ──
    data_dir: Path = DEFAULT_DATA_DIR
    cases_dir: Path = DEFAULT_DATA_DIR / "cases"
    investigations_dir: Path = DEFAULT_DATA_DIR / "investigations"
    # aiosqlite: 异步 SQLite 驱动，格式为 sqlite+aiosqlite:///绝对路径
    db_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite+aiosqlite:///" + str(DEFAULT_DATA_DIR / "game.db")
    )

    class Config:
        env_file = ".env"

    # ── 用户可配置覆盖（优先于 .env） ──
    settings_file: Path = DEFAULT_DATA_DIR / "settings.json"
    custom_audio_dir: Path = DEFAULT_DATA_DIR / "audio" / "custom"


settings = Settings()


def get_llm_config() -> dict:
    """获取 LLM 配置（用户设置优先，回退到环境变量）"""
    config = {
        "api_key": settings.deepseek_api_key,
        "base_url": settings.deepseek_base_url,
        "model": settings.deepseek_model,
        "temperature": settings.temperature,
        "max_tokens": settings.max_tokens,
        "compatibility_mode": settings.compatibility_mode,
        "extra_body": {},
    }
    # 尝试从用户设置文件覆盖
    try:
        import json
        sf = settings.settings_file
        if sf.exists():
            data = json.loads(sf.read_text(encoding="utf-8"))
            llm = data.get("llm", {})
            if "api_key" in llm: config["api_key"] = llm["api_key"]
            if llm.get("base_url"): config["base_url"] = llm["base_url"]
            if llm.get("model"): config["model"] = llm["model"]
            if "temperature" in llm:
                config["temperature"] = None if llm["temperature"] is None else float(llm["temperature"])
            if "max_tokens" in llm: config["max_tokens"] = int(llm["max_tokens"])
            if llm.get("compatibility_mode") in {"auto", "modern", "legacy"}:
                config["compatibility_mode"] = llm["compatibility_mode"]
            if isinstance(llm.get("extra_body"), dict):
                config["extra_body"] = llm["extra_body"]
    except Exception:
        pass
    return config


def get_image_llm_config() -> dict:
    """获取图片生成模型配置（enabled 且配置完整时返回，否则返回空 dict）"""
    cfg = {"enabled": False, "api_key": "", "base_url": "", "model": "", "size": "1024x1024"}
    try:
        import json
        sf = settings.settings_file
        if sf.exists():
            data = json.loads(sf.read_text(encoding="utf-8"))
            img = data.get("image_llm", {})
            cfg["enabled"] = bool(img.get("enabled"))
            for k in ("api_key", "base_url", "model", "size"):
                if img.get(k):
                    cfg[k] = img[k]
    except Exception:
        pass
    if not (cfg["enabled"] and cfg["api_key"] and cfg["base_url"] and cfg["model"]):
        return {}
    return cfg


def get_pexels_config() -> dict:
    """获取 Pexels 图片检索配置（启用且有密钥时返回，否则返回空 dict）。"""
    cfg = {"enabled": False, "api_key": os.getenv("PEXELS_API_KEY", "")}
    try:
        import json
        sf = settings.settings_file
        if sf.exists():
            data = json.loads(sf.read_text(encoding="utf-8"))
            pexels = data.get("pexels", {})
            cfg["enabled"] = bool(pexels.get("enabled"))
            if pexels.get("api_key"):
                cfg["api_key"] = pexels["api_key"]
    except Exception:
        pass
    return cfg if cfg["enabled"] and cfg["api_key"] else {}


def get_informant_config() -> dict:
    """获取线人角色配置"""
    defaults = {"name": "老鬼", "personality": "混迹江湖多年的情报贩子，说话痞气", "reliability": 0.7}
    try:
        import json
        sf = settings.settings_file
        if sf.exists():
            data = json.loads(sf.read_text(encoding="utf-8"))
            inf = data.get("informant", {})
            if inf.get("name"): defaults["name"] = inf["name"]
            if inf.get("personality"): defaults["personality"] = inf["personality"]
            if "reliability" in inf: defaults["reliability"] = float(inf["reliability"])
    except Exception:
        pass
    return defaults
