"""Real local API/SQLite for browser tests; the external LLM boundary is offline."""
from src.main import app  # noqa: F401
from src.routes import investigations
from src.services import conversation_service


class OfflineInvestigationAgent:
    async def analyze_clue(self, case, clue, discovered_clues):
        return clue.analysis or "请结合其他来源交叉验证这条记录。"


investigations.InvestigationAgent = OfflineInvestigationAgent


class OfflineCharacterAgent:
    async def reply(self, context, message):
        return '你想核对哪段经历？我只能讲自己知道的事，具体记录可以一起看看。'


conversation_service.CharacterAgent = OfflineCharacterAgent
