"""AI helpers used during an investigation.

The player submits theories for evaluation. Case closure is handled by that
same theory flow; this module has no second evaluation path.
"""
import asyncio
import json
import math

from langchain_core.messages import HumanMessage, SystemMessage

from src.agent.llm_client import build_llm, content_to_text
from src.agent.prompts.investigation import (
    SYSTEM_ANALYZE_CLUE,
    SYSTEM_ANALYZE_CONNECTIONS,
    SYSTEM_ASSIST,
    SYSTEM_EVALUATE_THEORY,
    SYSTEM_GENERATE_HINT,
    USER_ANALYZE_CLUE,
    USER_ANALYZE_CONNECTIONS,
    USER_ASSIST,
    USER_EVALUATE_THEORY,
    USER_GENERATE_HINT,
)
from src.config import get_informant_config
from src.domain.player_visibility import player_character, player_clue
from src.models.case import Case, Clue
from src.models.investigation import Theory


def _parse_json(text: str) -> dict:
    text = text.strip().removeprefix("```json").removesuffix("```").strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("AI response did not contain a JSON object")
        value = json.loads(text[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("AI response must be a JSON object")
    return value


class InvestigationAgent:
    def __init__(self):
        self.llm = build_llm(streaming=False)

    async def _agenerate(self, system: str, user: str) -> str:
        response = await self.llm.ainvoke([
            SystemMessage(content=system),
            HumanMessage(content=user),
        ])
        return content_to_text(response.content)

    async def evaluate_theory(self, case: Case, theory_text: str,
                              discovered_clues: list[Clue]) -> Theory:
        user = USER_EVALUATE_THEORY.format(
            solution_json=json.dumps(case.solution.model_dump(), ensure_ascii=False),
            discovered_clues_json=json.dumps(
                [clue.model_dump() for clue in discovered_clues], ensure_ascii=False
            ),
            player_theory=theory_text,
        )
        data = _parse_json(await self._agenerate(SYSTEM_EVALUATE_THEORY, user))
        score = data.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float, str)):
            raise ValueError("Missing model score")
        score = float(score)
        if not math.isfinite(score) or not 0 <= score <= 10:
            raise ValueError("Invalid model score")
        return Theory(
            content=theory_text,
            ai_evaluation=data.get("evaluation", ""),
            score=score,
        )

    async def analyze_clue(self, case: Case, clue: Clue,
                           discovered_clues: list[Clue]) -> str:
        user = USER_ANALYZE_CLUE.format(
            briefing=case.briefing,
            clue_json=json.dumps(player_clue(clue), ensure_ascii=False),
            discovered_json=json.dumps(
                [player_clue(item) for item in discovered_clues], ensure_ascii=False
            ),
        )
        return await self._agenerate(SYSTEM_ANALYZE_CLUE, user)

    async def generate_hint(self, case: Case, discovered_clue_ids: list[str],
                            area: str | None = None) -> str:
        discovered = [clue for clue in case.clues if clue.id in discovered_clue_ids]
        user = USER_GENERATE_HINT.format(
            briefing=case.briefing,
            discovered=json.dumps(
                [{"title": clue.title, "tags": player_clue(clue)["tags"]} for clue in discovered],
                ensure_ascii=False,
            ),
            area=area or "any direction",
        )
        return await self._agenerate(SYSTEM_GENERATE_HINT, user)

    async def assist_player(self, case: Case, discovered_clue_ids: list[str],
                            question: str) -> str:
        discovered = [clue for clue in case.clues if clue.id in discovered_clue_ids]
        informant = get_informant_config()
        informant_name = informant.get("name", "老鬼")
        base_reliability = informant.get("reliability", 0.7)
        if len(discovered) < 5:
            reliability_note = "Information is sparse; phrase guesses as uncertain."
            effective = max(0.3, base_reliability - 0.3)
        elif len(discovered) >= 8:
            reliability_note = "There is enough information for cross-checking."
            effective = min(0.95, base_reliability + 0.2)
        else:
            reliability_note = "Give a partial read and keep uncertainty visible."
            effective = base_reliability
        system = SYSTEM_ASSIST.format(
            informant_name=informant_name,
            informant_personality=informant.get("personality", "guarded"),
            reliability=f"{effective:.2f}",
        )
        user = USER_ASSIST.format(
            informant_name=informant_name,
            briefing=case.briefing,
            total_discovered=len(discovered),
            total_clues=len(case.clues),
            discovered_json=json.dumps([player_clue(clue) for clue in discovered], ensure_ascii=False),
            characters_json=json.dumps([player_character(character) for character in case.characters], ensure_ascii=False),
            question=question,
            reliability_note=reliability_note,
        )
        return await self._agenerate(system, user)

    async def analyze_connections(self, case: Case,
                                  discovered_clue_ids: list[str]) -> dict:
        discovered = [clue for clue in case.clues if clue.id in discovered_clue_ids]
        empty = {"groups": [], "contradictions": [], "suggested_connections": [], "summary": "Find at least three clues first."}
        if len(discovered) < 3:
            return empty
        user = USER_ANALYZE_CONNECTIONS.format(
            briefing=case.briefing,
            discovered_json=json.dumps([
                {"id": clue.id, "title": clue.title, "tags": player_clue(clue)["tags"],
                 "site_type": clue.site_type.value, "description": player_clue(clue)['description'][:100]}
                for clue in discovered
            ], ensure_ascii=False),
        )
        try:
            return _parse_json(await self._agenerate(SYSTEM_ANALYZE_CONNECTIONS, user))
        except (ValueError, TypeError, json.JSONDecodeError):
            return {**empty, "summary": "Connection analysis is temporarily unavailable."}

    async def parallel_investigation_briefing(self, case: Case,
                                              discovered_clue_ids: list[str]) -> dict:
        discovered = [clue for clue in case.clues if clue.id in discovered_clue_ids]
        latest = discovered[-1] if discovered else None

        async def latest_analysis():
            if latest is None:
                return "No clue found yet. Open a simulated site and inspect its records."
            return await self.analyze_clue(case, latest, discovered[:-1])

        latest_result, hint_result, connections_result = await asyncio.gather(
            latest_analysis(),
            self.generate_hint(case, discovered_clue_ids, "next investigation direction"),
            self.analyze_connections(case, discovered_clue_ids),
            return_exceptions=True,
        )

        def normalize(value, fallback):
            return fallback if isinstance(value, Exception) else value

        connections = normalize(connections_result, {"summary": "Connection analysis unavailable."})
        return {
            "agents": [
                {"name": "Clue reader", "status": "ok", "output": normalize(latest_result, "Clue reading unavailable.")},
                {"name": "Direction guide", "status": "ok", "output": normalize(hint_result, "Hint unavailable.")},
                {"name": "Evidence linker", "status": "ok", "output": connections},
            ],
            "summary": connections.get("summary", "Parallel briefing generated.") if isinstance(connections, dict) else "Parallel briefing generated.",
            "next_actions": [
                "Inspect more sources before connecting evidence." if len(discovered) < 3
                else "Compare the suggested links against the timeline.",
            ],
            "discovered_count": len(discovered),
            "total_clues": len(case.clues),
        }
