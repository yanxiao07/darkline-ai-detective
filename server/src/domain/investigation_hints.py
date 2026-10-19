"""Offline directions based solely on public sources and recorded evidence."""
from src.models.case import Case


def investigation_hint(case: Case, discovered_ids: list[str], hint_count: int, area: str | None = None) -> str:
    known = [clue for clue in case.clues if clue.id in discovered_ids]
    if not known:
        sites = "、".join(site.name for site in case.sites[:2]) or "信息源"
        return f"先打开{sites}，阅读原始记录，记录能说明人物、时间或资金往来的线索。"
    directions = {
        "identity": "核对人物与案件的往来和动机，留意说法是否有独立来源支持。",
        "timeline": "打开已证实时间，回看事件来源，区分明确时间与人物自述。",
        "method": "阅读现场记录，对照人物当时能接触的物品和位置。",
        "motive": "核对已记录的债务、争议或利益往来，动机还需要机会与结果相互支持。",
    }
    if area in directions:
        return directions[area]
    stage = hint_count % 3
    if stage == 0:
        return f"回到已记录的「{known[-1].title}」，阅读全文，核对它说明的人物、时间和物品；把事实与推测分开。"
    if stage == 1:
        return "打开线索墙，比较涉及相同人物、时间或物品的记录，选择两至三条尝试联想。已有的推理判断也能参与下一层；未命中会保留选择。"
    return "打开人物所在的信息源，核对已有说法能否由已记录证据支持；也可打开提交推理，整理人物、机会与结果的依据，找出尚未闭合的主张。"
