"""Build bounded image briefs from public context and authored visible facts."""

MAX_IMAGE_PROMPT_CHARS = 3800

FACTUAL_GUARD = (
    '忠于本条记录，不添加未经确认的人物、动作、物证、血迹、损坏或包内物件；'
    '不添加结论字幕、嫌疑标签、水印、箭头圈选或拼贴界面。'
    '自然曝光、合理透视，不用悬疑海报或戏剧舞台光；'
    '编号、金额和精确时间由文字记录证明，不依赖图中小字。'
)


def _bounded_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ''
    text = ' '.join(value.split())
    if len(text) <= limit:
        return text
    # Normal authored descriptions are 100–220 characters. For legacy verbose
    # input retain both the subject and trailing constraints, not only its head.
    tail = limit // 3
    return text[:limit - tail - 1] + '…' + text[-tail:]


def case_image_context(case: dict) -> str:
    """One shared brief per case; never read the solution, secrets or full story."""
    visual = case.get('visual_bible')
    visual = visual if isinstance(visual, dict) else {}
    background = []
    for label, value, limit in (
        ('时期', case.get('time_period'), 80),
        ('地域', case.get('location'), 120),
        ('公共环境', visual.get('background'), 160),
    ):
        if text := _bounded_text(value, limit):
            background.append(f'{label}：{text}')
    style = _bounded_text(visual.get('style'), 120) or '真实自然纪实摄影'
    continuity = []
    for key, label, limit in (
        ('palette', '色彩', 60), ('materials', '材质', 60), ('continuity', '连续性', 100),
    ):
        if text := _bounded_text(visual.get(key), limit):
            continuity.append(f'{label}：{text}')
    parts = [f"案件公共背景：{'；'.join(background)}。"] if background else []
    parts.append(f'全案视觉：{style}。')
    if continuity:
        parts.append('；'.join(continuity) + '。')
    if location := _bounded_text(visual.get('location'), 200):
        parts.append(f'同地点参考：{location}；仅本图明确位于该地点时复用其布局与陈设，其他地点遵循单图记录。')
    parts.append('背景只统一时代、地域与摄影基调；单图的地点、时刻、天气、光线及物件状态优先，不能强制相同。')
    return ''.join(parts)


def compose_image_prompt(subject: str, context: str, *, purpose: str, framing: str) -> str:
    """Keep the individual subject first, reserving room for context and guards."""
    prefix = f'用途：{purpose}。单图内容：'
    suffix = f'。{framing}{context}{FACTUAL_GUARD}'
    budget = min(1800, MAX_IMAGE_PROMPT_CHARS - len(prefix) - len(suffix))
    return prefix + _bounded_text(subject, budget) + suffix
