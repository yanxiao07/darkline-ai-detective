"""自定义背景音乐目录 — 列出用户数据目录中的音频文件。

用户把自己的电影配乐（mp3/m4a/ogg/wav/flac）放进该目录即可在
大厅与设置的背景音乐菜单中直接选用，无需改代码。
"""
from fastapi import APIRouter

from src.config import settings

router = APIRouter(prefix="/api/audio", tags=["audio"])

CUSTOM_DIR = settings.custom_audio_dir

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".ogg", ".wav", ".flac"}


@router.get("/custom")
async def list_custom_tracks():
    """列出用户自定义背景音乐文件（按文件名排序）。"""
    if not CUSTOM_DIR.exists():
        return {"tracks": []}
    tracks = []
    for f in sorted(CUSTOM_DIR.iterdir()):
        if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS:
            tracks.append({
                "file": f"/audio/custom/{f.name}",
                "label": f.stem.replace("-", " ").replace("_", " "),
            })
    return {"tracks": tracks}
