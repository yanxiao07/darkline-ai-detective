"""图片生成服务 — OpenAI images API 兼容。

生成案件时可选用生图模型为人物与关键场景绘制插图，
图片落盘到 data/images/{case_id}/，通过 /media 静态目录暴露。
未配置生图模型时静默跳过，不影响主流程。
"""
import base64
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"
PEXELS_IMAGE_HOSTS = {"images.pexels.com"}
MAX_STOCK_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
IMAGE_SUFFIXES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@dataclass(frozen=True)
class ImageResult:
    url: str
    source: dict[str, str] | None = None


def is_image_llm_enabled(image_cfg: dict) -> bool:
    return bool(image_cfg.get("enabled") and image_cfg.get("api_key") and image_cfg.get("base_url") and image_cfg.get("model"))


def is_pexels_enabled(pexels_cfg: dict) -> bool:
    return bool(pexels_cfg.get("enabled") and pexels_cfg.get("api_key"))


def _media_url(save_path: Path) -> str:
    rel = save_path.relative_to(save_path.parents[1])
    return f"/media/{rel.as_posix()}"


def _is_safe_pexels_image_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return (
        parsed.scheme == "https"
        and parsed.hostname in PEXELS_IMAGE_HOSTS
        and not parsed.username
        and not parsed.password
    )


async def download_pexels_image(pexels_cfg: dict, query: str, save_path: Path) -> ImageResult | None:
    """查找并安全地下载一张 Pexels 图片到案件本地媒体目录。"""
    if not is_pexels_enabled(pexels_cfg) or not query.strip():
        return None
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            search = await client.get(
                PEXELS_SEARCH_URL,
                params={"query": query.strip()[:500], "per_page": 1},
                headers={"Authorization": pexels_cfg["api_key"]},
            )
            search.raise_for_status()
            data = search.json()
            photos = data.get("photos") if isinstance(data, dict) else None
            photo = photos[0] if isinstance(photos, list) and photos and isinstance(photos[0], dict) else None
            src = photo.get("src") if photo and isinstance(photo.get("src"), dict) else {}
            image_url = src.get("large") or src.get("medium") or src.get("original")
            if not _is_safe_pexels_image_url(image_url):
                logger.warning("Pexels returned an unsupported image URL")
                return None

            image = await client.get(image_url, follow_redirects=False)
            image.raise_for_status()
            content_type = image.headers.get("content-type", "").split(";", 1)[0].lower()
            declared_length = image.headers.get("content-length")
            if content_type not in ALLOWED_IMAGE_TYPES:
                logger.warning("Pexels returned an invalid image response")
                return None
            if declared_length and int(declared_length) > MAX_STOCK_IMAGE_BYTES:
                logger.warning("Pexels returned an oversized image response")
                return None

            chunks: list[bytes] = []
            total_size = 0
            async for chunk in image.aiter_bytes():
                total_size += len(chunk)
                if total_size > MAX_STOCK_IMAGE_BYTES:
                    logger.warning("Pexels image exceeded the download limit")
                    return None
                chunks.append(chunk)
            content = b"".join(chunks)
            if not content:
                logger.warning("Pexels returned an empty image response")
                return None
    except Exception as e:
        logger.warning("Pexels image search failed: %s", type(e).__name__)
        return None

    actual_path = save_path.with_suffix(IMAGE_SUFFIXES[content_type])
    actual_path.parent.mkdir(parents=True, exist_ok=True)
    actual_path.write_bytes(content)
    source = {"provider": "pexels"}
    if isinstance(photo.get("url"), str):
        source["page_url"] = photo["url"]
    if isinstance(photo.get("photographer"), str):
        source["photographer"] = photo["photographer"]
    return ImageResult(url=_media_url(actual_path), source=source)


async def generate_image(image_cfg: dict, prompt: str, save_path: Path, size: str | None = None) -> str | None:
    """
    调用兼容 OpenAI 的 /images/generations 接口生成一张图片并落盘。

    返回可公开访问的 /media/... 路径；失败返回 None（调用方跳过即可）。
    """
    if not is_image_llm_enabled(image_cfg):
        return None
    base = str(image_cfg["base_url"]).rstrip("/")
    url = f"{base}/images/generations"
    payload = {
        "model": image_cfg["model"],
        "prompt": prompt[:3800],
        "n": 1,
        "size": size or image_cfg.get("size") or "1024x1024",
        "response_format": "b64_json",
    }
    headers = {"Authorization": f"Bearer {image_cfg['api_key']}"}
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        items = data.get("data") or []
        if not items or not items[0].get("b64_json"):
            logger.warning("image generation returned no b64 data")
            return None
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_bytes(base64.b64decode(items[0]["b64_json"]))
        return _media_url(save_path)
    except Exception as e:
        logger.warning(f"image generation failed: {e}")
        return None


async def generate_case_images(
    case: dict,
    image_cfg: dict,
    images_dir: Path,
    max_images: int = 48,
    stock_cfg: dict | None = None,
) -> int:
    """
    为已发布的案件后台生成插图（渐进增强，发布后不阻塞游玩）：
    1. 主要人物肖像（<=5）
    2. 案发现场（1）
    3. 站点内容配图：朋友圈/微博/新闻等块自带的 image_description 全部绘制，
       生成后写回块的 metadata.image_url，前端优先展示真实配图。

    3 张并发一批，直接更新传入的 case dict 并重写案件 JSON。返回成功数量。
    """
    stock_cfg = stock_cfg or {}
    if not (is_pexels_enabled(stock_cfg) or is_image_llm_enabled(image_cfg)):
        return 0
    case_id = case.get("id") or "unknown"
    case_dir = images_dir / case_id
    tasks: list[tuple[Path, str, dict]] = []

    # 1) 人物肖像（最多 5 个主要人物）
    for character in (case.get("characters") or [])[:5]:
        name = character.get("name", "")
        if not name or character.get("portrait_url"):
            continue
        prompt = character.get("avatar_prompt") or (
            f"写实人物肖像摄影，{name}，{character.get('age', '')}岁，"
            f"{character.get('occupation', '')}，气质：{character.get('personality', '')[:60]}，"
            "中性深色背景，胶片质感，悬疑剧剧照风格"
        )
        tasks.append((case_dir / f"character_{name}.png", prompt, character, ""))

    # 2) 案发现场（来自简报，1 张）
    scene_images = case.setdefault("scene_images", [])
    briefing = (case.get("briefing") or "")[:200]
    if briefing and len(scene_images) < 1:
        tasks.append((
            case_dir / "scene_main.png",
            f"悬疑电影风格的案发现场照片：{case.get('location', '')}。{briefing}。阴雨天气，冷色调，胶片颗粒感，无人物正脸特写",
            None,
            "",
        ))

    # 3) 站点内容配图：朋友圈/微博/新闻等块自带的 image_description（符合剧情场景）
    for site in case.get("sites") or []:
        site_label = str(site.get("site_type") or "site")
        for idx, block in enumerate(site.get("content_blocks") or []):
            metadata = block.get("metadata") or {}
            if metadata.get("image_url"):
                continue
            description = (metadata.get("image_description") or "").strip()
            if not description:
                continue
            tasks.append((
                case_dir / f"{site_label}_{block.get('id', idx)}.png",
                f"写实的新闻/社交媒体配图照片：{description[:300]}。真实感抓拍风格，自然的构图与光线",
                block,
                site_label,
            ))

    # 限制总量
    tasks = tasks[:max_images]
    done = 0
    changed = False

    # 分批并发（每批 3 张，控制生图服务压力）
    import asyncio as _asyncio

    valid = [t for t in tasks if len(t) == 4]
    for batch_start in range(0, len(valid), 3):
        batch = valid[batch_start:batch_start + 3]
        async def find_or_generate(prompt: str, path: Path) -> ImageResult | None:
            stock_image = await download_pexels_image(stock_cfg, prompt, path)
            if stock_image:
                return stock_image
            generated_url = await generate_image(image_cfg, prompt, path)
            return ImageResult(url=generated_url) if generated_url else None

        results = await _asyncio.gather(*[
            find_or_generate(prompt, path) for path, prompt, _, _ in batch
        ])
        for (path, prompt, target, site_label), result in zip(batch, results):
            if not result:
                continue
            done += 1
            changed = True
            if target is not None and site_label:
                metadata = target.setdefault("metadata", {})
                metadata["image_url"] = result.url
                if result.source:
                    metadata["image_source"] = result.source
            elif target is not None:
                target["portrait_url"] = result.url
            elif path.stem == "scene_main":
                scene = {"url": result.url, "caption": "案发现场资料照片"}
                if result.source:
                    scene["source"] = result.source
                scene_images.append(scene)

    if changed:
        out = Path(images_dir.parent / "cases" / f"{case_id}.json")
        if out.exists():
            out.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    return done
