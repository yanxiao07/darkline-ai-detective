"""
用户设置 API — 持久化到 data/settings.json，支持热更新
"""
import json
import logging
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from langchain_core.messages import HumanMessage
from src.agent.llm_client import build_llm_from_config, content_to_text, normalize_base_url
from src.config import get_informant_config, settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/settings", tags=["settings"])
SETTINGS_FILE = settings.settings_file

# ── 模型 ──

class LLMSettings(BaseModel):
    api_key: str = ""
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    temperature: float | None = 0.85
    max_tokens: int = 4096
    compatibility_mode: Literal["auto", "modern", "legacy"] = "auto"
    extra_body: dict[str, Any] = Field(default_factory=dict)

class ImageLLMSettings(BaseModel):
    """图片生成模型（OpenAI images API 兼容）。enabled 且配置完整时启用。"""
    enabled: bool = False
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    size: str = "1024x1024"

class PexelsSettings(BaseModel):
    """Pexels 素材图检索配置。密钥仅保存于本机 settings.json。"""
    enabled: bool = False
    api_key: str = ""

class InformantSettings(BaseModel):
    name: str = "老鬼"
    personality: str = "混迹江湖多年的情报贩子，说话痞气，消息不一定可靠"
    reliability: float = 0.7

class UserSettings(BaseModel):
    llm: LLMSettings = LLMSettings()
    informant: InformantSettings = InformantSettings()
    image_llm: ImageLLMSettings = ImageLLMSettings()
    pexels: PexelsSettings = PexelsSettings()

# ── 持久化 ──

def _load_raw() -> dict | None:
    """读取原始 JSON，不经过 Pydantic（避免校验失败丢数据）"""
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error(f"settings.json 解析失败: {e}")
    return None

def _load() -> UserSettings:
    raw = _load_raw()
    if raw:
        try:
            return UserSettings(**raw)
        except Exception as e:
            logger.error(f"设置校验失败，使用默认: {e}")
    return UserSettings()

def _save(s: UserSettings):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 原子写入：先写临时文件再替换
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(SETTINGS_FILE)

# ── 缓存 ──

_current: UserSettings | None = None

def get_settings() -> UserSettings:
    global _current
    if _current is None:
        _current = _load()
    return _current


def _resolve_llm_key(cfg: LLMSettings) -> LLMSettings:
    if not cfg.api_key.startswith('__MASKED__:'):
        return cfg
    saved = get_settings().llm
    if normalize_base_url(cfg.base_url) != normalize_base_url(saved.base_url):
        raise HTTPException(status_code=400, detail='接口地址已改变，请重新填写 API Key。')
    return cfg.model_copy(update={'api_key': saved.api_key})


class ModelListResponse(BaseModel):
    models: list[str]
    truncated: bool = False


@router.post('/models', response_model=ModelListResponse)
async def discover_models(req: LLMSettings):
    """Read IDs from the explicitly requested connection; never persist settings."""
    base = normalize_base_url(req.base_url)
    try:
        parsed = urlsplit(base)
        _ = parsed.port  # Force validation of malformed or out-of-range ports.
    except ValueError:
        raise HTTPException(status_code=400, detail='接口地址格式无效，请检查域名和端口。') from None
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment):
        raise HTTPException(status_code=400, detail='请填写不含密钥或查询参数的 HTTP(S) 接口根地址。')
    cfg = _resolve_llm_key(req)
    headers = {'Authorization': f'Bearer {cfg.api_key}'} if cfg.api_key else {}
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            async with client.stream('GET', base + '/models', headers=headers) as response:
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 1024 * 1024:
                        raise HTTPException(status_code=502, detail='模型列表过大，请直接填写模型 ID。')
        payload = json.loads(body)
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise ValueError('Invalid model list')
        ids = sorted({row['id'].strip() for row in payload['data'] if isinstance(row, dict)
            and isinstance(row.get('id'), str) and 0 < len(row['id'].strip()) <= 200
            and not any(ord(char) < 32 for char in row['id'])})
        return {'models': ids[:1000], 'truncated': len(ids) > 1000}
    except httpx.HTTPStatusError as error:
        raise HTTPException(status_code=502,
            detail=f'获取模型列表失败（HTTP {error.response.status_code}），仍可手动填写模型 ID。') from None
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail='无法读取模型列表，仍可手动填写模型 ID。') from None

# ── API ──

@router.get("/informant", response_model=InformantSettings)
async def read_informant():
    """Expose the current persona without loading model or image credentials."""
    return InformantSettings(**get_informant_config())


@router.get("")
async def read_settings():
    s = get_settings()
    data = s.model_dump()
    # 脱敏：用固定标记替代中间部分，标记不会被误判
    key = data["llm"]["api_key"]
    if key and len(key) > 6:
        data["llm"]["api_key"] = "__MASKED__:" + key[:3] + "..." + key[-3:]
    img_key = data.get("image_llm", {}).get("api_key")
    if img_key and len(img_key) > 6:
        data["image_llm"]["api_key"] = "__MASKED__:" + img_key[:3] + "..." + img_key[-3:]
    pexels_key = data.get("pexels", {}).get("api_key")
    if pexels_key and len(pexels_key) > 6:
        data["pexels"]["api_key"] = "__MASKED__:" + pexels_key[:3] + "..." + pexels_key[-3:]
    return data

@router.put("")
async def update_settings(req: UserSettings):
    s = get_settings()
    # API key 是脱敏标记 → 保留原值；否则用新值
    req.llm = _resolve_llm_key(req.llm)
    if req.image_llm.api_key.startswith("__MASKED__:"):
        req.image_llm.api_key = s.image_llm.api_key
    elif not req.image_llm.api_key.strip():
        # 空 key = 不修改已保存的 key（避免误删）
        req.image_llm.api_key = s.image_llm.api_key
    if req.pexels.api_key.startswith("__MASKED__:") or not req.pexels.api_key.strip():
        req.pexels.api_key = s.pexels.api_key
    _save(req)
    global _current
    _current = req
    return {"success": True}


@router.post("/test-image")
async def test_image_connection(req: UserSettings):
    """验证生图模型配置：真实请求一张最小测试图。"""
    cfg = req.image_llm
    if cfg.api_key.startswith("__MASKED__:"):
        cfg = cfg.model_copy(update={"api_key": get_settings().image_llm.api_key})
    if not cfg.api_key or not cfg.base_url or not cfg.model:
        return {"ok": False, "error": "请先填写 Base URL、模型和 API Key"}
    url = cfg.base_url.rstrip("/") + "/images/generations"
    try:
        import httpx
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                url,
                json={
                    "model": cfg.model,
                    "prompt": "a single small red circle on white background",
                    "n": 1,
                    "size": "256x256",
                    "response_format": "b64_json",
                },
                headers={"Authorization": f"Bearer {cfg.api_key}"},
            )
            resp.raise_for_status()
            data = resp.json()
        ok = bool((data.get("data") or [{}])[0].get("b64_json"))
        return {"ok": ok, "error": None if ok else "服务响应成功但未返回图像数据"}
    except httpx.HTTPStatusError as e:
        detail = e.response.text[:200]
        return {"ok": False, "error": f"服务返回 {e.response.status_code}: {detail}"}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


@router.post("/test-pexels")
async def test_pexels_connection(req: UserSettings):
    """验证 Pexels 图片检索配置，不下载任何图片。"""
    cfg = req.pexels
    if cfg.api_key.startswith("__MASKED__:"):
        cfg = cfg.model_copy(update={"api_key": get_settings().pexels.api_key})
    if not cfg.api_key:
        return {"ok": False, "error": "请先填写 Pexels API Key"}
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            response = await client.get(
                "https://api.pexels.com/v1/search",
                params={"query": "city street at night", "per_page": 1},
                headers={"Authorization": cfg.api_key},
            )
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get("photos"), list):
            return {"ok": False, "error": "服务响应成功但未返回图片结果"}
        return {"ok": True, "error": None}
    except httpx.HTTPStatusError as e:
        return {"ok": False, "error": f"服务返回 {e.response.status_code}"}
    except Exception:
        logger.warning("Pexels connection test failed", exc_info=True)
        return {"ok": False, "error": "无法连接 Pexels，请检查网络和 API Key"}


@router.post("/test")
async def test_connection(req: UserSettings):
    cfg = _resolve_llm_key(req.llm)
    try:
        config = cfg.model_dump()
        config["base_url"] = normalize_base_url(config["base_url"])
        llm = build_llm_from_config(config, temperature=0, timeout=15, max_retries=0)
        response = await llm.ainvoke([HumanMessage(content="回复OK")])
        reply = content_to_text(response.content)
        if not reply:
            return {"ok": False, "error": "模型返回了空内容"}
        return {"ok": True, "reply": reply}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}
