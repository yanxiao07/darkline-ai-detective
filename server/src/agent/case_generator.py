"""
案件生成流水线 — LangChain 多步 LLM 调用
=========================================

这是整个游戏的核心：使用 LangChain + DeepSeek LLM 通过多步流水线自动生成
一个完整的侦探推理案件。

流水线步骤（共6步）：
1. 生成案件骨架 (Skeleton)   — 标题、地点、简报、隐藏真相
2. 生成人物 (Characters)     — 6-8个角色，关系网、秘密、不在场证明
3. 生成时间线 (Timeline)     — 案发前后事件，含矛盾点
4. 生成线索 (Clues)          — 分布在各虚拟网站的线索（含红鲱鱼）
5. 生成网站内容 (Sites)      — 将线索嵌入仿真网站（QQ邮箱/微信/微博等）
6. 验证审核 (Validate)       — AI 自检案件可玩性和逻辑一致性

关键技术点：
- LangChain 的 SystemMessage/HumanMessage 模式：system 定义角色和格式，user 提供上下文
- JSON 解析容错：LLM 输出可能包含 markdown 代码块或格式错误，使用多种策略解析
- 线索链接：通过 tags 交叉引用自动建立线索之间的关联
- 角色角色隐藏：真凶的 role_in_case 从 "perpetrator" 改为 "suspect"
"""
import json
import asyncio
import time
import logging

from langchain_core.messages import SystemMessage, HumanMessage

from src.agent.llm_client import build_llm, content_to_text, extract_usage
from src.config import settings
from src.agent.prompts.case_generation import (
    SYSTEM_SKELETON, USER_SKELETON,
    SYSTEM_CHARACTERS, USER_CHARACTERS,
    SYSTEM_TIMELINE, USER_TIMELINE,
    SYSTEM_CLUES, USER_CLUES,
    SYSTEM_TIME_SOURCES_REPAIR,
    SYSTEM_SITE_CONTENT, USER_SITE_CONTENT,
    SYSTEM_VALIDATE, USER_VALIDATE,
    SYSTEM_TITLE, USER_TITLE,
)
from src.models.case import (
    Case, Character, CharacterRelationship, Clue, TimelineEvent,
    SimulatedSite, SiteContentBlock, CaseSolution,
    CrimeType, Difficulty, SiteType, CharacterRole,
    TruthGraph, Deduction, Questioning,
)
from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.character_availability import resolve_contact_status, public_contact_fact, character_state_issues
from src.domain.deduction_graph import blocked_by_cycles, deduction_budget_issues
from src.domain.timeline_sources import timeline_source_issues
from src.domain.generated_investigation import questioning_issues
from src.services.case_memory_service import CaseMemoryService
from src.services.world_echo_service import WorldEcho, WorldEchoService


# ═══════════════════════════════════════════════
# JSON 解析工具
# ═══════════════════════════════════════════════

def _parse_json_response(text: str) -> dict | list:
    """
    从 LLM 响应中提取 JSON 对象或数组。

    LLM 的输出可能包含：
    1. Markdown 代码块 (```json ... ```)
    2. 纯 JSON 文本
    3. 格式错误的 JSON（如尾部逗号、缺失引号等）

    使用多重策略解析，最终验证返回类型必须是 dict 或 list。
    """
    import re
    original = text.strip()

    def _validate(result):
        """验证解析结果必须是 dict 或 list（拒绝纯字符串/数字等）"""
        if isinstance(result, (dict, list)):
            return result
        raise ValueError(f"Parsed JSON is {type(result).__name__}, expected dict or list")

    # 策略1: 去掉 markdown 代码块围栏
    if original.startswith("```"):
        lines = original.split("\n")
        lines = lines[1:]  # 去掉开头的 ```
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]  # 去掉结尾的 ```
        text = "\n".join(lines).strip()
    else:
        text = original

    # 策略2: 直接解析
    try:
        return _validate(json.loads(text))
    except (json.JSONDecodeError, ValueError):
        pass

    # 策略3: 括号匹配提取（处理 LLM 在 JSON 前后加了额外文本的情况）
    for opener, closer in [("[", "]"), ("{", "}")]:
        start = text.find(opener)
        if start == -1:
            continue
        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(text)):
            c = text[i]
            if escape:
                escape = False
                continue
            if c == "\\":
                escape = True
                continue
            if c == '"' and not escape:
                in_string = not in_string
                continue
            if in_string:
                continue
            if c == opener:
                depth += 1
            elif c == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return _validate(json.loads(text[start:i+1]))
                    except (json.JSONDecodeError, ValueError):
                        break

    # 策略4: 正则表达式兜底
    m = re.search(r'\{[\s\S]*\}', text) or re.search(r'\[[\s\S]*\]', text)
    if m:
        try:
            return _validate(json.loads(m.group()))
        except (json.JSONDecodeError, ValueError):
            pass

    raise ValueError(f"Failed to parse JSON from: {original[:300]}...")


# ═══════════════════════════════════════════════
# CaseGenerator — 案件生成流水线
# ═══════════════════════════════════════════════

class CaseGenerator:
    """
    案件生成器。

    使用 LangChain 的 SystemMessage/HumanMessage 模式调用 LLM：
    - SystemMessage: 定义 AI 的角色、输出格式、规则约束
    - HumanMessage: 提供具体的上下文和参数

    每一步的 prompt 定义在 src/agent/prompts/case_generation.py 中。
    """

    def __init__(self):
        # 单次调用超时：LLM 挂起时快速失败，避免整个生成流程无限等待
        self.llm = build_llm(streaming=False, timeout=240.0, max_retries=1)
        self.cases_dir = settings.cases_dir
        self.memory_service = CaseMemoryService(settings.data_dir)
        self.world_echo_service = WorldEchoService(settings.data_dir)
        # 最近一次生成的逐阶段 token 消耗（usage_source=provider 时为服务商实测值）
        self.stage_usage: list[dict] = []

    @staticmethod
    def _resolve_crime_type(raw_crime_type: object, requested_crime_type: CrimeType | None) -> CrimeType:
        """Reject conflicting story metadata instead of disguising it with a new label."""
        if raw_crime_type is None and requested_crime_type is not None:
            return requested_crime_type
        try:
            actual = CrimeType(str(raw_crime_type))
        except ValueError as exc:
            raise CaseValidationError(['skeleton.crime_type must be a valid crime type']) from exc
        if requested_crime_type is not None and actual != requested_crime_type:
            raise CaseValidationError(['skeleton.crime_type conflicts with requested crime_type; regenerate the story'])
        return actual

    @staticmethod
    def _parse_story_review(raw: str) -> dict:
        try:
            review = _parse_json_response(raw)
        except ValueError as exc:
            raise CaseValidationError(['story review returned an invalid report']) from exc
        if (not isinstance(review, dict) or type(review.get('approved')) is not bool
                or not isinstance(review.get('issues'), list)):
            raise CaseValidationError(['story review returned an invalid report'])
        if review['approved'] is not True or review['issues']:
            raise CaseValidationError(['story review rejected the case; see private generation diagnostics'])
        return review

    @staticmethod
    def _stage_budget(stage: str, difficulty: Difficulty) -> int:
        """Give structured stages enough room even when chat settings are compact."""
        budgets = {
            "skeleton": 3072,
            "characters": 6144,
            "timeline": 6144,
            "clues": {Difficulty.EASY: 6144, Difficulty.MEDIUM: 8192, Difficulty.HARD: 10240},
            "site": {Difficulty.EASY: 6144, Difficulty.MEDIUM: 9216, Difficulty.HARD: 12288},
            "validate": 3072,
        }
        budget = budgets[stage]
        return budget if isinstance(budget, int) else budget[difficulty]

    def _generate(self, system: str, user: str) -> str:
        """
        调用 LLM 生成内容（同步版本，供线程池调用）。

        LangChain 调用链：
        1. 构建 [SystemMessage, HumanMessage] 消息列表
        2. llm.invoke() 发送请求到 DeepSeek API
        3. 返回响应的文本内容
        """
        resp = self.llm.invoke([
            SystemMessage(content=system),
            HumanMessage(content=user),
        ])
        return content_to_text(resp.content)

    async def _agenerate(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int | None = None,
        stage: str = "",
    ) -> str:
        """
        异步调用 LLM 生成内容。

        LangChain v1 的 ChatModel 支持原生 ainvoke，避免为 I/O 型模型调用额外占用线程池。
        每次调用记录 token 用量与耗时到 stage_usage，供生成成本展示与预算优化。
        """
        llm = self.llm.bind(max_tokens=max_tokens) if max_tokens is not None else self.llm
        started = time.perf_counter()
        self.current_step = stage
        metadata = {'run_id': getattr(self, 'run_id', None), 'step': stage,
                    'attempt': getattr(self, 'generation_attempt', 1)}
        try:
            resp = await llm.ainvoke([
                SystemMessage(content=system), HumanMessage(content=user),
            ], config={'metadata': metadata})
        except (Exception, asyncio.CancelledError) as error:
            error.add_note('generation_step=' + stage)
            duration_ms = round((time.perf_counter() - started) * 1000, 1)
            self.stage_usage.append({'stage': stage, 'input_tokens': 0, 'output_tokens': 0,
                'total_tokens': 0, 'duration_ms': duration_ms, 'usage_source': 'unavailable',
                'status': 'cancelled' if isinstance(error, asyncio.CancelledError) else 'failed'})
            logging.getLogger(__name__).warning(json.dumps({'event': 'generation.model_failed', **metadata,
                'duration_ms': duration_ms, 'error_type': type(error).__name__}))
            raise
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        usage = extract_usage(resp) or {}
        self.stage_usage.append({
            "stage": stage,
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "duration_ms": duration_ms,
            "usage_source": "provider" if usage else "unavailable",
            "status": "completed",
        })
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.model_completed', **metadata,
            'duration_ms': duration_ms, 'total_tokens': usage.get('total_tokens')}))
        return content_to_text(resp.content)

    async def _load_previous_cases(self) -> dict:
        """
        加载已有案件的压缩摘要，仅用于避免生成相似案件。

        世界彩蛋由 WorldEchoService 单独处理，避免这里意外把历史案件的
        完整解答传入后续站点生成提示词。
        """
        memory_context, memory_titles = self._load_avoidance_memory()
        return {
            "titles": sorted(memory_titles),
            "avoidance_context": memory_context,
        }

    async def generate_case(self, difficulty: Difficulty,
                            crime_type: CrimeType | None = None,
                            db=None) -> Case:
        """
        执行案件生成流水线（优化版：局部并行化 + 去重）。

        优化点：
        - 人物先生成，时间线随后生成（时间线依赖人物名单和关系）
        - 所有网站内容并行生成（都只依赖骨架+人物+线索）
        - easy/medium 难度跳过验证审核（节省1次LLM调用）
        - 注入已有案件标题避免重复
        - 历史案件以虚拟时间线为准生成无剧透彩蛋
        - 按难度区分人物数量、线索数量、红鲱鱼比例、噪音比例、剧情复杂度

        参数:
            db: AsyncSession | None — 数据库会话，用于查询真正已破解的案件
        """
        ct = crime_type.value if crime_type else "各类"

        # ── 难度参数化配置 ──
        diff_value = difficulty.value
        diff_config = {
            "easy": {
                "clue_count": 10, "red_herring_ratio": 0.15,
                "char_min": 5, "char_max": 6,
                "noise_ratio": "30-40%",
                "min_sites": 3, "max_sites": 4,
                "deduction_spec": "设计 1 条联想链：2 条基础线索 → 1 条 tier=2 的推理线索",
                "complexity": (
                    "单层剧情，一次直接的犯罪。1个红鲱鱼误导方向。"
                    "作案动机相对明确，作案手法直接。至少2个嫌疑人（含真凶）。"
                    "真相隐藏在表面之下1层，关联2-3条线索即可推理。"
                    "使用3-4个虚拟网站，只选择与案情直接相关的。"
                ),
            },
            "medium": {
                "clue_count": 16, "red_herring_ratio": 0.25,
                "char_min": 7, "char_max": 8,
                "noise_ratio": "40-50%",
                "min_sites": 4, "max_sites": 5,
                "deduction_spec": "设计 2-3 条联想链：其中 1 条为两段链（多条基础线索 → tier=2 → 与另一条基础线索再联想 → tier=3 核心线索）",
                "complexity": (
                    "双层剧情：表面看起来是一回事，深入调查发现另有隐情。2个合理的红鲱鱼。"
                    "至少3个嫌疑人，每个都有动机和机会。作案手法有一定技术含量。"
                    "真相需要关联4-5条线索才能完整推理。至少1个角色有虚假不在场证明。"
                    "使用4-5个虚拟网站，在多个平台留下数字痕迹。"
                ),
            },
            "hard": {
                "clue_count": 22, "red_herring_ratio": 0.33,
                "char_min": 8, "char_max": 10,
                "noise_ratio": "50-60%",
                "min_sites": 5, "max_sites": 6,
                "deduction_spec": "设计 3-4 条联想链，必须包含两段链（基础线索 → tier=2 → 与基础线索再联想 → tier=3 核心线索），核心线索直接指认真凶",
                "complexity": (
                    "多层剧情+反转：看似A是凶手→调查发现是B→最终真相是C。3-4个精心设计的红鲱鱼，每个都有看似合理的证据链。"
                    "至少3个嫌疑人都有看似合理的动机和虚假不在场证明。可能涉及共谋/模仿作案/栽赃陷害。"
                    "真相需要关联6-8条跨网站的线索。关键证据隐藏在看似无关的内容中。作案动机不直观，需深挖人物背景。"
                    "作案手法精巧/多步骤。至少2个角色有精心构造的虚假不在场证明。"
                    "⚠️ 必须使用5-6个虚拟网站！困难案件涉及面广，几乎所有网站都应该有数字痕迹。"
                    "案件的真相碎片散落在各个网站中，玩家必须遍历所有网站才能拼出完整图景。"
                ),
            },
        }
        cfg = diff_config.get(diff_value, diff_config["medium"])
        clue_count = cfg["clue_count"]
        char_min, char_max = cfg["char_min"], cfg["char_max"]
        noise_ratio = cfg["noise_ratio"]
        complexity_instruction = cfg["complexity"]

        # ── 去重记忆（世界彩蛋在骨架确定虚拟日期后加载） ──
        prev = await self._load_previous_cases()
        avoid_hint = prev["avoidance_context"]

        # ── 第1步：案件骨架（按难度调整剧情复杂度 + 随机种子增加多样性） ──
        self.stage_usage = []
        self.provenance_draft = None
        import random as _random
        random_seed = _random.randint(1, 99999)
        system_skel = SYSTEM_SKELETON.replace("{difficulty}", diff_value)
        system_skel += (
            f"\n\n[系统内部参数: 随机熵={random_seed}，确保与之前生成的故事完全不同。"
            f"注意：此参数仅用于增加多样性，不要在标题中体现数字或序号。]"
        )
        user_skel = USER_SKELETON.format(
            difficulty=diff_value, crime_type=ct,
            complexity_instruction=complexity_instruction,
        ) + avoid_hint
        raw_skel = await self._agenerate(
            system_skel,
            user_skel,
            max_tokens=self._stage_budget("skeleton", difficulty),
            stage="skeleton",
        )
        try:
            skel = _parse_json_response(raw_skel)
        except ValueError as e:
            import logging
            logging.getLogger("case_generator").error(
                f"Failed to parse skeleton JSON. Raw output (first 500 chars): {raw_skel[:500]}"
            )
            raise ValueError(f"Case skeleton generation failed: {e}") from e
        if isinstance(skel, list):
            skel = skel[0]
        if not isinstance(skel, dict):
            import logging
            logging.getLogger("case_generator").error(
                f"Parsed skeleton is not a dict: type={type(skel)}, value={str(skel)[:300]}"
            )
            raise ValueError(f"Expected dict from skeleton parse, got {type(skel).__name__}")
        crime_type = self._resolve_crime_type(skel.get('crime_type'), crime_type)

        # 骨架的虚拟时间决定历史事件是否已发生。日期不明确时服务会保守地返回空列表。
        world_echoes = await self.world_echo_service.recent_echoes(
            db,
            target_time_period=str(skel.get("time_period", "")),
        )

        # ── 第2+3步：人物 + 时间线 ──
        case_json = json.dumps(skel, ensure_ascii=False)
        suspect_min = 3 if diff_value == "hard" else (2 if diff_value == "medium" else 1)
        false_alibi_count = 2 if diff_value == "hard" else (1 if diff_value == "medium" else 0)
        user_char = USER_CHARACTERS.format(
            case_json=case_json,
            char_min=char_min, char_max=char_max,
            suspect_min=suspect_min, false_alibi_count=false_alibi_count,
        )
        user_tl = USER_TIMELINE.format(
            case_json=case_json,
            characters_json="[将在人物生成后填充]",
        )

        # 先生成人物（时间线需要人物信息，所以时间线稍后）
        feedback = ''
        self.current_step = 'characters'
        for attempt in range(2):
            raw_chars = await self._agenerate(
                SYSTEM_CHARACTERS, user_char + feedback,
                max_tokens=self._stage_budget('characters', difficulty),
                stage='characters' if attempt == 0 else 'characters:retry')
            try:
                chars_data = _parse_json_response(raw_chars)
                if isinstance(chars_data, dict):
                    chars_data = [chars_data]
                if not isinstance(chars_data, list) or not chars_data or not all(isinstance(row, dict) for row in chars_data):
                    raise CaseValidationError(['characters must be a nonempty list of objects'])
                characters = self._build_characters(chars_data)
                issues = character_state_issues(skel.get('briefing', ''), characters)
                if len({person.name for person in characters}) != len(characters):
                    issues.append('character names must be unique')
                if issues:
                    raise CaseValidationError(issues)
                break
            except ValueError as exc:
                if attempt == 1:
                    raise
                feedback = f'\n仅重写人物阶段，保持案件骨架和人物身份不变。修复以下矛盾，状态依据必须逐字摘自公开简报：{exc}'
        for person, raw_person in zip(characters, chars_data):
            fact = public_contact_fact(skel.get('briefing', ''), person.name)
            person.dialogue_status = resolve_contact_status(skel.get('briefing', ''), person)
            if fact and not person.dialogue_status_source:
                person.dialogue_status_source = fact[1]
            raw_person['dialogue_status'] = person.dialogue_status
            raw_person['dialogue_status_source'] = person.dialogue_status_source

        # 时间线：只需要人物的身份事实（姓名/年龄/职业/角色/不在场证明），
        # 秘密与背景细节会显著增加输入 token 却不参与时间编排
        chars_json = json.dumps(
            self._compact_characters(chars_data, {
                "name", "age", "occupation", "role_in_case", "alibi", "relationships", "dialogue_status",
            }),
            ensure_ascii=False,
        )
        user_tl = USER_TIMELINE.format(case_json=case_json, characters_json=chars_json)
        raw_tl = await self._agenerate(
            SYSTEM_TIMELINE,
            user_tl,
            max_tokens=self._stage_budget("timeline", difficulty),
            stage="timeline",
        )
        tl_data = _parse_json_response(raw_tl)
        if isinstance(tl_data, dict):
            tl_data = [tl_data]
        timeline = self._build_timeline(tl_data)

        # ── 第4步：线索（只分配到 relevant_sites 中的网站） ──
        # 从骨架中提取相关网站列表
        relevant_sites: list[str] = skel.get("relevant_sites", [
            "email", "chat", "social", "news", "police_db", "bank"
        ])
        # 过滤非法值（LLM 可能生成不是有效 SiteType 的字符串）
        valid_site_types = {"email", "chat", "social", "news", "police_db", "bank"}
        relevant_sites = [s for s in relevant_sites if s in valid_site_types]

        # 按难度强制最小/最大网站数（来自 diff_config）
        site_count_min = cfg.get("min_sites", 4)
        site_count_max = cfg.get("max_sites", 6)
        if len(relevant_sites) < site_count_min:
            # 太少网站 → 从默认列表中补齐
            defaults = ["chat", "email", "police_db", "social", "news", "bank"]
            for s in defaults:
                if s not in relevant_sites:
                    relevant_sites.append(s)
                if len(relevant_sites) >= site_count_min:
                    break
        # 限制不超过最大值（但保留LLM的选择优先）
        if len(relevant_sites) > site_count_max:
            relevant_sites = relevant_sites[:site_count_max]

        # 每个网站最少线索数
        min_clues_per_site = max(2, clue_count // len(relevant_sites) - 1)

        site_names_cn = {
            "email": "QQ邮箱", "chat": "微信", "social": "新浪微博",
            "news": "热点新闻", "police_db": "公安系统", "bank": "网上银行",
        }
        relevant_sites_note = "\n".join(
            f"- **{s}** ({site_names_cn.get(s, s)}) — 至少 {min_clues_per_site} 条线索"
            for s in relevant_sites
        )
        relevant_sites_reason = skel.get("relevant_sites_reason", "")
        if relevant_sites_reason:
            relevant_sites_note += f"\n\n选择理由：{relevant_sites_reason}"

        red_herring_count = max(2, int(clue_count * cfg["red_herring_ratio"]))
        system_clue = SYSTEM_CLUES.format(
            clue_count=clue_count,
            min_clues_per_site=min_clues_per_site,
            deduction_spec=cfg.get("deduction_spec", "设计 1 条联想链"),
        )
        user_clue = USER_CLUES.format(
            case_json=case_json,
            characters_json=chars_json,
            timeline_json=json.dumps([{'event_key': f'event_{index + 1:03d}', 'timestamp': event.timestamp,
                'description': event.description, 'confirmed': event.confirmed} for index, event in enumerate(timeline)], ensure_ascii=False),
            clue_count=clue_count,
            red_herring_count=red_herring_count,
            relevant_sites_note=relevant_sites_note,
            min_clues_per_site=min_clues_per_site,
            site_count=len(relevant_sites),
        )
        # Rebuild only a rejected clue draft; preserve the successful story stages.
        import logging
        logger = logging.getLogger('case_generator')
        feedback = ''
        self.current_step = 'clues'
        for draft_attempt in range(2):
            raw_clues = await self._agenerate(
                system_clue, user_clue + feedback,
                max_tokens=self._stage_budget('clues', difficulty),
                stage='clues' if draft_attempt == 0 else 'clues:retry',
            )
            try:
                parsed_clues = _parse_json_response(raw_clues)
                if not isinstance(parsed_clues, dict) or not isinstance(parsed_clues.get('clues'), list):
                    raise CaseValidationError(['clues stage must return a JSON object containing a clues array'])
                clues_data = parsed_clues['clues']
                if not all(isinstance(row, dict) for row in clues_data):
                    raise CaseValidationError(['every clues row must be an object'])
                clues = self._build_clues(clues_data)
                base_clue_count = len(clues)
                if base_clue_count < max(3, int(clue_count * 0.6)):
                    raise CaseValidationError([f'base clue count {base_clue_count}/{clue_count} is below the required minimum'])
                deductions, questionings = self._build_investigation_rules(
                    parsed_clues.get('deductions', []), parsed_clues.get('questionings', []),
                    clues, characters, relevant_sites,
                )
                issues = deduction_budget_issues(clues, deductions, difficulty, questionings=questionings)
                issues.extend(questioning_issues(clues, deductions, questionings))
                if issues:
                    raise CaseValidationError(issues)
                timeline_sources_raw = parsed_clues.get('timeline_sources', [])
                break
            except ValueError as error:
                if draft_attempt == 1:
                    raise CaseValidationError(getattr(error, 'issues', [str(error)])) from error
                self.clue_draft_issues = getattr(error, 'issues', [str(error)])
                feedback = (
                    '\n\n上次线索草稿未通过校验。诊断：'
                    + json.dumps(self.clue_draft_issues, ensure_ascii=False)
                    + f'\n仅重新生成线索阶段，保持上述骨架、人物、时间线不变。输出完整 JSON 对象，包含至少{clue_count}条基础线索及 deductions、questionings、timeline_sources。'
                    + '只使用列明的已有站点和人物；补全缺失配方字段与引用，不降低难度，不把隐藏结果塞入基础记录。'
                )
                logger.warning(json.dumps({'event': 'generation.clue_retry', 'run_id': getattr(self, 'run_id', None),
                    'issues': self.clue_draft_issues}, ensure_ascii=False))

        self.current_step = 'timeline_sources'
        self.provenance_draft = {
            'timeline': [event.model_dump() for event in timeline],
            'clues': [{'title': clue.title, 'description': clue.description} for clue in clues],
            'timeline_sources': timeline_sources_raw,
        }
        try:
            timeline = self._bind_timeline_sources(timeline_sources_raw, timeline, clues)
        except CaseValidationError as error:
            # One bounded reference-only repair: never rewrite source facts to fit author events.
            approved = []
            for mapping in timeline_sources_raw if isinstance(timeline_sources_raw, list) else []:
                try:
                    self._bind_timeline_sources([mapping], timeline, clues)
                except CaseValidationError:
                    continue
                approved.append(mapping)
            if approved:
                # Invalid optional proposals must not discard already verified evidence.
                # Keep the first valid explicit proposal for each event, without model IO.
                unique = {}
                for item in approved:
                    unique.setdefault(item['event_key'], item)
                timeline = self._bind_timeline_sources(list(unique.values()), timeline, clues)
                logger.warning(json.dumps({'event': 'generation.sources_filtered', 'run_id': getattr(self, 'run_id', None),
                    'retained': len(unique), 'issues': error.issues}, ensure_ascii=False))
            else:
                repair_context = {
                    'issues': error.issues,
                    'timeline': [{'event_key': f'event_{index + 1:03d}', 'timestamp': event.timestamp,
                        'description': event.description, 'confirmed': event.confirmed}
                        for index, event in enumerate(timeline)],
                    'clues': [{'title': clue.title, 'description': clue.description} for clue in clues],
                    'timeline_sources': timeline_sources_raw,
                }
                repaired = _parse_json_response(await self._agenerate(
                    SYSTEM_TIME_SOURCES_REPAIR + '\n只返回有完整原文时间依据的映射；若不存在，不得编造。',
                    json.dumps(repair_context, ensure_ascii=False),
                    max_tokens=self._stage_budget('validate', difficulty),
                    stage='clues:provenance-repair',
                ))
                if not isinstance(repaired, dict):
                    raise CaseValidationError(['timeline provenance repair must return a JSON object'])
                repaired_sources = repaired.get('timeline_sources')
                if not isinstance(repaired_sources, list):
                    raise CaseValidationError(['timeline provenance repair requires a timeline_sources array'])
                timeline = self._bind_timeline_sources(repaired_sources, timeline, clues)

        # ── 事后验证：检查每个 relevant_site 是否有足够线索 ──
        import logging
        logger = logging.getLogger("case_generator")
        site_clue_counts: dict[str, int] = {s: 0 for s in relevant_sites}
        for c in clues:
            if c.tier >= 2:
                continue
            st = c.site_type.value
            if st in site_clue_counts:
                site_clue_counts[st] += 1
        empty_sites = [s for s, n in site_clue_counts.items() if n == 0]
        thin_sites = [s for s, n in site_clue_counts.items() if 0 < n < min_clues_per_site]
        if empty_sites:
            logger.error(
                f"CRITICAL: Sites with ZERO clues: {empty_sites}. "
                f"Total clues: {len(clues)}. Relevant sites: {relevant_sites}. "
                f"Case title: {skel.get('title', '?')}"
            )
        if thin_sites:
            logger.warning(
                f"Thin sites (<{min_clues_per_site} clues): {thin_sites} "
                f"({ {s: site_clue_counts[s] for s in thin_sites} }). "
                f"Case title: {skel.get('title', '?')}"
            )

        # ── 第5步：网站内容（只构建 relevant_sites 中的网站！按难度调整噪音比例） ──
        sites = await self._build_sites_parallel(
            skel, chars_data, [clue for clue in clues if clue.tier < 2], world_echoes, noise_ratio, relevant_sites, difficulty
        )

        # ── 归档补嵌：LLM 偶发遗漏，把未被任何站点块引用的线索
        #    补成对应站点的"归档记录"块，保证玩家可发现、validator 可通过 ──
        embedded_ids: set[str] = set()
        for site in sites:
            for block in site.content_blocks:
                embedded_ids.update(block.linked_clue_ids)
        missing = [c for c in clues if c.tier < 2 and c.id not in embedded_ids]
        if missing:
            for clue in missing:
                target = next((s for s in sites if s.site_type == clue.site_type), None)
                if target is None:
                    from src.models.case import SimulatedSite
                    target = SimulatedSite(
                        site_type=clue.site_type,
                        name=f"存档记录（{clue.site_type}）",
                        description="案件相关存档",
                        content_blocks=[],
                    )
                    sites.append(target)
                target.content_blocks.append(SiteContentBlock(
                    block_type="noise",
                    title=f"[案件档案] {clue.title}",
                    raw_content=clue.description,
                    linked_clue_ids=[clue.id],
                    metadata={"source": "案件归档补录", "archived": "true"},
                ))
            logger.info(f"归档补嵌 {len(missing)} 条遗漏线索: {[c.title for c in missing]}")

        # Every difficulty must pass the same semantic gate before publication.
        reachable = {clue.id for clue in clues if clue.tier < 2}
        while True:
            expanded = reachable | {rule.result_clue_id for rule in [*deductions, *questionings]
                                    if set(rule.requires) <= reachable}
            if expanded == reachable:
                break
            reachable = expanded
        full_case_for_validation = {
            "skeleton": skel,
            "characters": [c.model_dump() for c in characters],
            "timeline": [t.model_dump() for t in timeline],
            "clues": [c.model_dump() for c in clues],
            "sites": [s.model_dump() for s in sites],
            "deductions": [chain.model_dump() for chain in deductions],
            "questionings": [question.model_dump() for question in questionings],
            "mechanical_reachability": {
                "collectible_base_ids": [clue.id for clue in clues if clue.tier < 2],
                "eventually_reachable_ids": sorted(reachable),
                "unreachable_ids": sorted({clue.id for clue in clues} - reachable),
            },
        }
        raw_val = await self._agenerate(
            SYSTEM_VALIDATE, USER_VALIDATE.format(full_case_json=json.dumps(full_case_for_validation, ensure_ascii=False)),
            max_tokens=self._stage_budget('validate', difficulty), stage='validate')
        if isinstance(self.provenance_draft, dict):
            self.provenance_draft['story_review'] = raw_val
        review = self._parse_story_review(raw_val)

        # ── 组装最终 Case 对象 ──
        truth = skel.get("hidden_truth", {})
        perpetrator = self._canonical_character_reference(
            truth.get("perpetrator", ""),
            characters,
        )
        crime_type = self._resolve_crime_type(skel.get("crime_type"), crime_type)
        key_clue_ids = self._derive_key_clue_ids(clues)
        truth_graph = TruthGraph(
            perpetrator=perpetrator,
            motive=truth.get("motive", ""),
            method=truth.get("method", ""),
            key_clue_ids=key_clue_ids,
        )
        case = Case(
            title=skel.get("title", "Untitled Case"),
            crime_type=crime_type,
            difficulty=difficulty,
            location=skel.get("location", ""),
            time_period=skel.get("time_period", ""),
            briefing=skel.get("briefing", ""),
            victim=skel.get("victim", ""),
            visual_bible=skel.get("visual_bible") or {},
            scene_image_prompt=skel.get("scene_image_prompt") or "",
            characters=characters,
            timeline=timeline,
            clues=clues,
            sites=sites,
            solution=CaseSolution(
                perpetrator=perpetrator,
                motive=truth.get("motive", ""),
                method=truth.get("method", ""),
                key_clue_ids=key_clue_ids,
                full_explanation=f"作案动机：{truth.get('motive', '')}。作案经过：{truth.get('method', '')}",
                truth_graph=truth_graph,
            ),
            status="ready",
            deductions=deductions,
            questionings=questionings,
            generation_review=review,
        )
        refined_title = await self._refine_case_title(
            case,
            existing_titles=set(prev["titles"]),
            memory_context=avoid_hint,
        )
        if refined_title:
            case.title = refined_title

        # 标题精炼也属于本次案件生成，必须计入用量统计。
        totals = {
            "input_tokens": sum(u["input_tokens"] for u in self.stage_usage),
            "output_tokens": sum(u["output_tokens"] for u in self.stage_usage),
            "duration_ms": sum(u["duration_ms"] for u in self.stage_usage),
        }
        totals["total_tokens"] = totals["input_tokens"] + totals["output_tokens"]
        case.generation_usage = {"stages": self.stage_usage, "totals": totals}
        self.current_step = 'case_validation'
        validate_case(case, generated=True)
        return case

    # ── 构建辅助方法 ──

    def _load_avoidance_memory(self) -> tuple[str, set[str]]:
        """Load a bounded generation brief while keeping every stored title for exact checks."""
        try:
            records = self.memory_service.all_records()
            return (
                self.memory_service.render_avoidance_context(records[:8]),
                {record.title for record in records if record.title},
            )
        except Exception:
            return "", set()

    @staticmethod
    def _clean_title(raw_title: str) -> str:
        title = raw_title.strip().splitlines()[0] if raw_title.strip() else ""
        if title.startswith("标题：") or title.startswith("标题:"):
            title = title[3:].strip()
        return title.strip(" \t\"'“”‘’《》")

    @staticmethod
    def _normalized_title(title: str) -> str:
        return "".join(char.casefold() for char in title if char.isalnum())

    async def _refine_case_title(
        self,
        case: Case,
        *,
        existing_titles: set[str],
        memory_context: str,
    ) -> str | None:
        """Create one final title from the assembled case, retrying one invalid candidate."""
        case_summary = json.dumps({
            "crime_type": case.crime_type.value,
            "location": case.location,
            "time_period": case.time_period,
            "briefing": case.briefing,
            "characters": [
                {"name": character.name, "occupation": character.occupation}
                for character in case.characters
            ],
            "motive": case.solution.motive,
            "method": case.solution.method,
            "key_clues": [clue.title for clue in case.clues if not clue.is_red_herring][:6],
        }, ensure_ascii=False)
        normalized_existing = {
            self._normalized_title(title) for title in existing_titles if title.strip()
        }
        retry_instruction = ""
        for _ in range(2):
            try:
                raw_title = await self._agenerate(
                    SYSTEM_TITLE,
                    USER_TITLE.format(
                        working_title=case.title,
                        case_summary=case_summary,
                        memory_context=memory_context,
                        retry_instruction=retry_instruction,
                    ),
                    max_tokens=160,
                    stage="title",
                )
            except Exception:
                return None
            title = self._clean_title(raw_title)
            normalized_title = self._normalized_title(title)
            if 3 <= len(title) <= 24 and normalized_title and normalized_title not in normalized_existing:
                return title
            retry_instruction = "上一候选无效或与历史标题重复。必须更换核心意象后重新命名。"
        return None

    @staticmethod
    def _compact_characters(data: list[dict], fields: set[str]) -> list[dict]:
        """
        只保留指定字段的精简人物列表。

        生成流水线的不同阶段需要的角色信息不同：时间线不需要秘密与背景，
        站点内容不需要不在场证明。精简输入可以直接降低每阶段的输入 token。
        """
        compact = []
        for d in data:
            item = {k: v for k, v in d.items() if k in fields}
            if item.get("name"):
                compact.append(item)
        return compact

    def _build_characters(self, data: list[dict]) -> list[Character]:
        """
        从 LLM 原始数据构建 Character 对象列表。

        关键逻辑：
        - 真凶的 role_in_case 从 "perpetrator" 改为 "suspect"（隐藏身份）
        - 两轮处理：第一轮创建角色+建立 name→id 映射，第二轮解析人物关系
        """
        result = []
        name_to_id = {}
        role_aliases = {
            "investigator": "witness",
            "detective": "witness",
            "police": "witness",
            "officer": "witness",
            "受害者": "victim",
            "嫌疑人": "suspect",
            "证人": "witness",
            "真凶": "perpetrator",
            "凶手": "perpetrator",
            "旁观者": "bystander",
        }
        valid_roles = {role.value for role in CharacterRole}

        # 第一轮：创建角色
        for d in data:
            raw_role = str(d.get("role_in_case", "bystander")).strip().casefold()
            normalized_role = role_aliases.get(raw_role, raw_role)
            if normalized_role not in valid_roles:
                normalized_role = "bystander"
            # 真凶标记为嫌疑人，不暴露身份。
            if normalized_role == "perpetrator":
                normalized_role = "suspect"
            c = Character(
                name=d.get("name", "Unknown"),
                age=d.get("age", 0),
                occupation=d.get("occupation", ""),
                role_in_case=CharacterRole(normalized_role),
                personality=d.get("personality", ""),
                background=d.get("background", ""),
                secrets=d.get("secrets", []),
                alibi=d.get("alibi"),
                dialogue_facts=d.get("dialogue_facts", []),
                dialogue_status=d.get("dialogue_status"),
                dialogue_status_source=d.get("dialogue_status_source", ""),
                avatar_prompt=d.get("avatar_prompt", ""),
            )
            name_to_id[c.name] = c.id
            result.append(c)

        # 第二轮：解析人物关系（按姓名匹配到 ID）
        for i, d in enumerate(data):
            for rel in d.get("relationships", []):
                target_id = name_to_id.get(rel.get("target_name", ""))
                if target_id:
                    result[i].relationships.append(CharacterRelationship(
                        target_character_id=target_id,
                        relationship_type=rel.get("relationship_type", ""),
                        description=rel.get("description", ""),
                    ))
        return result

    def _build_timeline(self, data: list[dict]) -> list[TimelineEvent]:
        """从 LLM 数据构建 TimelineEvent 列表"""
        return [
            TimelineEvent(
                timestamp=d.get("timestamp", ""),
                description=d.get("description", ""),
                confirmed=d.get("confirmed", False),
                source_clue_id=d.get("source_clue_id"),
                source_excerpt=d.get("source_excerpt"),
            )
            for d in data
        ]

    def _build_clues(self, data: list[dict]) -> list[Clue]:
        """
        从 LLM 数据构建 Clue 列表。

        额外处理：通过 tags 交叉引用自动建立线索关联。
        两条线索如果有共同的 tag（如 "alibi", "motive"），则标记为相关联。
        """
        clues = []
        for d in data:
            site_type = d.get("site_type", "generic")
            try:
                site_type = SiteType(site_type)
            except ValueError:
                site_type = SiteType.GENERIC

            is_red_herring = bool(d.get("is_red_herring", False))
            supports_truth = self._normalize_truth_targets(
                d.get("supports_truth"),
                tags=d.get("tags", []),
                allow_tag_fallback=not is_red_herring,
            )

            clues.append(Clue(
                site_type=site_type,
                content_type=d.get("content_type", ""),
                title=d.get("title", ""),
                description=d.get("description", ""),
                analysis=d.get("analysis", ""),
                tags=d.get("tags", []),
                is_red_herring=is_red_herring,
                difficulty_to_find=d.get("difficulty_to_find", "medium"),
                supports_truth=supports_truth,
            ))

        # 通过 tags 建立线索关联（最多关联 5 条）
        for i, clue in enumerate(clues):
            related = [
                c.id for j, c in enumerate(clues)
                if j != i and set(clue.tags) & set(c.tags)
            ]
            clue.connects_to_clue_ids = related[:5]

        return clues

    @staticmethod
    def _bind_timeline_sources(raw: list[dict], timeline: list[TimelineEvent], clues: list[Clue]) -> list[TimelineEvent]:
        if not isinstance(raw, list):
            raise CaseValidationError(['timeline_sources must be a list'])
        if any(event.source_clue_id is not None or event.source_excerpt is not None for event in timeline):
            raise CaseValidationError(['generated sources must be assigned through timeline_sources'])
        bound = [event.model_copy(deep=True) for event in timeline]
        events = {f'event_{index + 1:03d}': event for index, event in enumerate(bound)}
        by_title = {clue.title.strip(): clue for clue in clues}
        issues = []
        seen = set()
        for index, item in enumerate(raw):
            path = f'timeline_sources[{index}]'
            if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key].strip()
                for key in ['event_key', 'source_title', 'source_excerpt']):
                issues.append(f'{path} requires event_key, source_title and source_excerpt strings')
                continue
            key = item['event_key']
            if key not in events:
                issues.append(f'{path}.event_key references an unknown event')
                continue
            if key in seen:
                issues.append(f'{path}: duplicate event_key {key}')
                continue
            seen.add(key)
            source = by_title.get(item['source_title'].strip())
            if source is None:
                issues.append(f'{path}.source_title references an unknown clue')
                continue
            events[key].source_clue_id = source.id
            events[key].source_excerpt = item['source_excerpt']
        issues.extend(timeline_source_issues(bound, clues))
        if issues:
            raise CaseValidationError(issues)
        return bound

    @staticmethod
    def _canonical_character_reference(
        raw_reference: object,
        characters: list[Character],
    ) -> str:
        """Map decorated model references such as ``name (culprit)`` to a name."""
        import re

        reference = str(raw_reference or "").strip()
        if not reference:
            return ""

        def normalize(value: str) -> str:
            return re.sub(r"[\s:：,，。;；()（）\[\]【】\"'‘’“”·\-_—]", "", value).casefold()

        normalized_reference = normalize(reference)
        for character in characters:
            normalized_name = normalize(character.name)
            if normalized_reference in {character.id.casefold(), normalized_name}:
                return character.name

        matches = [
            character for character in characters
            if normalize(character.name) and normalize(character.name) in normalized_reference
        ]
        if matches:
            return max(matches, key=lambda character: len(normalize(character.name))).name
        return reference

    @staticmethod
    def _normalize_site_linked_clues(
        raw_references: object,
        *,
        site_clues: list[Clue],
        all_clues: list[Clue],
        block_text: str = "",
    ) -> list[str]:
        """Keep site links inside the current case's clue ID namespace."""
        import re

        if isinstance(raw_references, str):
            references = [raw_references]
        elif isinstance(raw_references, (list, tuple, set)):
            references = list(raw_references)
        else:
            references = []

        by_id = {clue.id: clue.id for clue in all_clues}
        normalized_titles = {
            re.sub(r"\s+", "", clue.title).casefold(): clue.id
            for clue in site_clues if clue.title.strip()
        }
        normalized_block_text = re.sub(r"\s+", "", block_text).casefold()
        normalized: list[str] = []

        for raw_reference in references:
            if not isinstance(raw_reference, str):
                continue
            reference = raw_reference.strip()
            if not reference:
                continue

            clue_id = by_id.get(reference)
            if clue_id is None:
                clue_id = normalized_titles.get(re.sub(r"\s+", "", reference).casefold())
            if clue_id is None and normalized_block_text:
                for title, candidate_id in normalized_titles.items():
                    if len(title) >= 4 and title in normalized_block_text:
                        clue_id = candidate_id
                        break
            if clue_id is None and re.search(r"clue|evidence|线索", reference, re.IGNORECASE):
                number_match = re.findall(r"\d+", reference)
                if number_match:
                    index = int(number_match[-1]) - 1
                    if 0 <= index < len(site_clues):
                        clue_id = site_clues[index].id

            if clue_id is not None and clue_id not in normalized:
                normalized.append(clue_id)
        return normalized

    @staticmethod
    def _normalize_world_echo_metadata(
        raw_metadata: object,
        world_echoes: list[WorldEcho] | None,
    ) -> tuple[dict, bool]:
        """Accept only declared historical IDs and keep their blocks outside clue flow."""
        metadata = dict(raw_metadata) if isinstance(raw_metadata, dict) else {}
        marker = str(metadata.get("world_echo", "")).lower() == "true"
        allowed_states = {
            echo.case_id: echo.state for echo in (world_echoes or [])
        }
        case_id = str(metadata.get("referenced_case_id", ""))
        if not marker or case_id not in allowed_states:
            return metadata, False

        metadata.update({
            "world_echo": True,
            "referenced_case_id": case_id,
            "echo_state": allowed_states[case_id],
        })
        return metadata, True

    @staticmethod
    def _normalize_truth_targets(
        raw_targets: object,
        *,
        tags: object = None,
        allow_tag_fallback: bool = True,
    ) -> list[str]:
        """Normalize untrusted LLM labels into the fixed truth-node vocabulary."""
        aliases = {
            "perpetrator": "perpetrator",
            "culprit": "perpetrator",
            "suspect": "perpetrator",
            "identity": "perpetrator",
            "motive": "motive",
            "motivation": "motive",
            "incentive": "motive",
            "method": "method",
            "means": "method",
            "weapon": "method",
            "timeline": "timeline",
            "time": "timeline",
            "alibi": "timeline",
            "opportunity": "timeline",
            "身份": "perpetrator",
            "嫌疑人": "perpetrator",
            "作案动机": "motive",
            "作案手法": "method",
            "凶器": "method",
            "时间线": "timeline",
            "不在场证明": "timeline",
        }

        def values(value: object) -> list[str]:
            if isinstance(value, str):
                return [value]
            if isinstance(value, (list, tuple, set)):
                return [item for item in value if isinstance(item, str)]
            return []

        normalized: list[str] = []
        candidates = values(raw_targets)
        if not candidates and allow_tag_fallback:
            candidates = values(tags)

        for candidate in candidates:
            for token in candidate.lower().replace("-", "_").replace("/", " ").split():
                target = aliases.get(token.strip(" ,;:|"))
                if target and target not in normalized:
                    normalized.append(target)
        return normalized

    @staticmethod
    def _build_deductions(data: list[dict], clues: list[Clue], *, labels: list[str] | None = None) -> list[Deduction]:
        """Allocate every result, then resolve exact titles; never partially append."""
        if not isinstance(data, list):
            raise CaseValidationError(["deductions must be a list"])
        issues: list[str] = []
        title_to_clue: dict[str, Clue] = {}
        for index, clue in enumerate(clues):
            title = clue.title.strip()
            if not title:
                issues.append(f"clues[{index}].title must be nonempty")
            elif title in title_to_clue:
                issues.append(f"clues[{index}]: duplicate title {title!r}")
            title_to_clue[title] = clue

        pending: list[tuple[int, dict, Clue]] = []
        signatures: set[tuple[frozenset[str], str]] = set()
        for index, raw in enumerate(data):
            path = labels[index] if labels else f"deductions[{index}]"
            if not isinstance(raw, dict) or not isinstance(raw.get("result"), dict):
                issues.append(f"{path}.result must be an object")
                continue
            result_raw = raw["result"]
            title = result_raw.get("title")
            if not isinstance(title, str) or not title.strip():
                issues.append(f"{path}.result.title must be a nonempty string")
                continue
            title = title.strip()
            requires = raw.get("requires")
            if isinstance(requires, list) and all(isinstance(ref, str) for ref in requires):
                signature = (frozenset(ref.strip() for ref in requires), title)
                if signature in signatures:
                    issues.append(f"{path}: duplicate recipe for {title!r}")
                signatures.add(signature)
            if title in title_to_clue:
                issues.append(f"{path}.result: duplicate title {title!r}")
                continue
            try:
                tier = result_raw.get("tier", 2)
                if isinstance(tier, bool) or tier not in (2, 3, '2', '3'):
                    raise ValueError("tier must be 2 or 3")
                result = Clue(
                    site_type=SiteType(next((s.value for s in SiteType if s.value == result_raw.get("site_type")), "police_db")),
                    content_type="deduction", title=title,
                    description=result_raw.get("description", ""), analysis=result_raw.get("analysis", ""),
                    tags=result_raw.get("tags", []), is_red_herring=bool(result_raw.get("is_red_herring", False)),
                    difficulty_to_find="hidden", tier=int(tier),
                    supports_truth=CaseGenerator._normalize_truth_targets(result_raw.get("supports_truth"), allow_tag_fallback=False),
                )
            except (ValueError, TypeError) as error:
                issues.append(f"{path}.result: {error}")
                continue
            pending.append((index, raw, result))
            title_to_clue[title] = result
        if issues:
            raise CaseValidationError(issues)

        built: list[Deduction] = []
        for index, raw, result in pending:
            path = (labels[index] if labels else f"deductions[{index}]") + '.requires'
            references = raw.get("requires")
            if not isinstance(references, list):
                issues.append(f"{path} must be a list")
                continue
            if not all(isinstance(ref, str) and ref.strip() for ref in references):
                issues.append(f"{path}: each reference must be a nonempty string")
                continue
            titles = [ref.strip() for ref in references]
            if not 2 <= len(titles) <= 3 or len(set(titles)) != len(titles):
                issues.append(f"{path} requires 2-3 distinct titles")
                continue
            unknown = [title for title in titles if title not in title_to_clue]
            if unknown:
                issues.extend(f"{path}: unknown title {title!r}" for title in unknown)
                continue
            built.append(Deduction(requires=[title_to_clue[title].id for title in titles],
                                   result_clue_id=result.id, insight=str(raw.get("insight") or "")))
        blocked = blocked_by_cycles(built)
        if blocked:
            names = sorted(clue.title for clue in title_to_clue.values() if clue.id in blocked)
            issues.append(f"deductions contain a cycle or depend on a cycle: {names}")
        if issues:
            raise CaseValidationError(issues)
        clues.extend(result for _, _, result in pending)
        return built

    def _build_investigation_rules(self, deductions_raw: list[dict], questions_raw: list[dict],
                                   clues: list[Clue], characters: list[Character],
                                   relevant_sites: list[str]) -> tuple[list[Deduction], list[Questioning]]:
        """Compile both rule types together, keeping all result allocation atomic."""
        if not isinstance(deductions_raw, list) or not isinstance(questions_raw, list):
            raise CaseValidationError(['deductions and questionings must be lists'])
        issues = []
        for index, raw in enumerate(questions_raw):
            path = f'questionings[{index}]'
            if not isinstance(raw, dict):
                issues.append(f'{path} must be an object')
                continue
            for field in ['title', 'speaker', 'site_type', 'statement', 'response']:
                if not isinstance(raw.get(field), str) or not raw[field].strip():
                    issues.append(f'{path}.{field} must be a nonempty string')
            if sum(person.name == raw.get('speaker') for person in characters) != 1:
                issues.append(f'{path}.speaker must reference one character by exact name')
            elif any(person.name == raw.get('speaker') and person.dialogue_status not in {None, 'available'}
                     for person in characters):
                issues.append(f'{path}.speaker is unavailable for live testimony')
            if raw.get('site_type') not in relevant_sites:
                issues.append(f'{path}.site_type must reference an available site')
        if issues:
            raise CaseValidationError(issues)
        labels = [f'deductions[{i}]' for i in range(len(deductions_raw))]
        labels.extend(f'questionings[{i}]' for i in range(len(questions_raw)))
        working = list(clues)
        combined = self._build_deductions([*deductions_raw, *questions_raw], working, labels=labels)
        deductions = combined[:len(deductions_raw)]
        questions = [Questioning(
            id=chain.id, title=raw['title'].strip(), speaker=raw['speaker'], site_type=SiteType(raw['site_type']),
            statement=raw['statement'].strip(), response=raw['response'].strip(),
            requires=chain.requires, result_clue_id=chain.result_clue_id,
            dialogue_trigger_terms=raw.get('dialogue_trigger_terms', []),
        ) for raw, chain in zip(questions_raw, combined[len(deductions_raw):])]
        clues.extend(working[len(clues):])
        return deductions, questions

    @staticmethod
    def _derive_key_clue_ids(clues: list[Clue]) -> list[str]:
        """Build a small, explicit truth spine from the clue declarations."""
        selected: list[str] = []
        for target in ("perpetrator", "motive", "method"):
            match = next(
                (clue for clue in clues
                 if not clue.is_red_herring and target in clue.supports_truth),
                None,
            )
            if match and match.id not in selected:
                selected.append(match.id)
        return selected

    async def _build_sites_parallel(self, skel: dict, chars_data: list[dict],
                                     clues: list[Clue],
                                     world_echoes: list[WorldEcho] | None = None,
                                     noise_ratio: str = "40-50%",
                                     relevant_sites: list[str] | None = None,
                                     difficulty: Difficulty = Difficulty.MEDIUM) -> list[SimulatedSite]:
        """并行生成所有网站内容 — 只构建 relevant_sites 中的网站，按难度调整噪音比例"""
        if relevant_sites is None:
            relevant_sites = ["email", "chat", "social", "news", "police_db", "bank"]

        # 只使用骨架中指定的相关网站
        site_type_map = {
            "email": SiteType.EMAIL, "chat": SiteType.CHAT,
            "social": SiteType.SOCIAL, "news": SiteType.NEWS,
            "police_db": SiteType.POLICE_DB, "bank": SiteType.BANK,
        }
        site_types = [site_type_map[s] for s in relevant_sites if s in site_type_map]
        site_names = {
            SiteType.EMAIL: "QQ邮箱", SiteType.CHAT: "微信",
            SiteType.SOCIAL: "新浪微博", SiteType.NEWS: "热点新闻",
            SiteType.POLICE_DB: "市公安局案件管理系统", SiteType.BANK: "商业银行网上银行",
        }

        async def build_one(st: SiteType) -> SimulatedSite | None:
            site_clues = [c for c in clues if c.site_type == st and c.tier < 2]
            if not site_clues:
                # 即使没有线索，也生成噪音网站（保持沉浸感，但不误导玩家找线索）
                import logging
                logging.getLogger("case_generator").warning(
                    f"Site '{st.value}' has 0 clues — generating noise-only content. "
                    f"Case may be incomplete."
                )
                # Fall through to generate noise-only content instead of returning None
            is_chat = st == SiteType.CHAT
            is_news_or_social = st in (SiteType.NEWS, SiteType.SOCIAL)
            is_world_echo_site = is_news_or_social or is_chat
            is_social = st == SiteType.SOCIAL
            is_news = st == SiteType.NEWS

            # ── 内容量指令：社交/新闻网站需要大量噪音帖子和文章 ──
            if is_social:
                content_quantity = (
                    "## 数量要求（极其重要！）\n"
                    "微博是公开信息广场，必须生成大量内容才能显得真实。\n"
                    f"- 线索相关的微博帖子：{len(site_clues)} 条（必须全部嵌入）\n"
                    "- 误导性帖子（看似有关但无关）：2-4 条（block_type=noise，但有 linked_clue_ids 指向红鲱鱼线索）\n"
                    "- 纯噪音帖子（完全无关）：**至少 10-15 条**，从噪音类型池中多样化选择\n"
                    "- 总计：至少 16-25 个内容块\n"
                    "- 每条微博的发布时间要自然分布（不要都挤在同一时间）\n"
                    "- 点赞/评论/转发数随机变化（有的热门、有的冷清）\n"
                    "## ⚠️ 内容排列顺序（极其重要！）\n"
                    "线索帖子必须随机穿插在噪音帖子之间，绝不能把所有线索帖放在前面、噪音帖放在后面！\n"
                    "要像真实的微博时间线一样：一条线索帖 → 几条噪声帖 → 又一条线索 → 更多噪声 → 误导帖 → 噪声...\n"
                    "线索帖子之间的间隔随机为 2-5 条噪声帖。这样玩家需要仔细浏览才能发现线索。\n"
                )
            elif is_chat:
                content_quantity = (
                    "## 数量要求（极其重要！）\n"
                    "微信包含聊天对话和朋友圈两部分，都需要足够丰富。\n"
                    f"- 线索相关的内容块：{len(site_clues)} 条（必须全部嵌入，分布在聊天对话和朋友圈中）\n"
                    "- 纯噪音聊天对话（闲聊天气/吃饭/八卦）：至少 2-3 条\n"
                    "- 纯噪音朋友圈（日常晒图/转载/碎碎念）：至少 3-5 条\n"
                    "- 总计：至少 8-15 个内容块\n"
                    "- 聊天对话和朋友圈的比例大约 1:1\n"
                    "- 朋友圈的发布时间要分散（不要同一时间），模拟真实社交节奏\n"
                )
            elif is_news:
                content_quantity = (
                    "## 数量要求（极其重要！）\n"
                    "新闻门户每天发布大量报道，案件相关新闻只是其中一小部分。\n"
                    f"- 案件相关的新闻报道：{len(site_clues)} 篇（必须全部嵌入）\n"
                    "- 误导性报道（看似有关但无关）：2-3 篇（block_type=noise，有 linked_clue_ids 指向红鲱鱼线索）\n"
                    "- 纯噪音报道（完全无关）：**至少 8-12 篇**，从噪音类型池中多样化选择\n"
                    "- 总计：至少 14-20 个内容块\n"
                    "- 报道发布时间合理分布\n"
                    "- 头条/要闻位置放重要新闻，普通位置放一般新闻\n"
                    "## ⚠️ 内容排列顺序（极其重要！）\n"
                    "案件相关报道必须随机穿插在各类无关新闻之间，绝不能连续排列所有案件报道！\n"
                    "要像真实的新闻门户：一篇案件报道 → 几条体育/财经/科技 → 又一篇案件 → 天气/娱乐 → 案件...\n"
                    "案件报道之间的间隔随机为 3-6 条无关新闻。玩家需要翻阅才能找全所有线索。\n"
                )
            else:
                content_quantity = "请生成3-5个内容区块，确保所有线索都被嵌入。"

            # 受 WorldEchoService 过滤的历史世界事件，只能作为公共站点的无关噪音。
            world_echo_hint = ""
            if is_world_echo_site and world_echoes:
                world_echo_hint = (
                    "\n\n## 世界历史彩蛋（仅限无关噪音）\n"
                    "以下 JSON 是已按公开范围和虚拟时间线过滤的历史事件。可选择其中 0-2 条，"
                    "只在 block_type=noise 的新闻、微博或朋友圈中自然提及，绝不能作为本案线索或推理依据。\n"
                    "每个引用历史事件的内容块必须：linked_clue_ids=[]；metadata 包含 "
                    "world_echo=true、referenced_case_id 和 echo_state；不得补充 JSON 中没有的事实。\n"
                    + ("微信彩蛋必须是朋友圈动态（block_type=chat_log, has_moments=true），不得写入私聊或群聊。\n" if is_chat else "")
                    +
                    "ongoing 只能写公开讨论、猜测或等待官方消息，不能断言凶手、动机或手法；"
                    "resolved 只能使用提供的官方结论。发布时间必须晚于 source_time_period，"
                    "且不得与当前案件的虚拟时间冲突。\n"
                    f"world_echoes={WorldEchoService.render_for_prompt(world_echoes)}"
                )

            # ── 难度噪音指令 ──
            noise_instruction = f"\n\n## 噪音比例（根据案件难度）\n当前案件难度要求的噪音比例为 {noise_ratio}。请严格遵循此比例生成无关内容。难度越高，噪音越多，真相越被稀释。"

            user_site = USER_SITE_CONTENT.format(
                site_type=st.value, site_name=site_names[st],
                clues_for_this_site=json.dumps([c.model_dump() for c in site_clues], ensure_ascii=False),
                # 站点内容只需要人物的可公开面：秘密/背景/不在场证明不进入站点生成，
                # 既减少输入 token，也避免未发现的真相泄漏进玩家可见内容
                characters_json=json.dumps(self._compact_characters(chars_data, {
                    "name", "age", "occupation", "role_in_case", "personality",
                }), ensure_ascii=False),
                extra_instructions=(
                    ("重要：微信包含朋友圈功能。如果有朋友圈相关的线索（如人物发布私人动态、定位签到、配图），请生成至少1条朋友圈内容块（block_type=chat_log, has_moments=true）。" if is_chat else "")
                    + noise_instruction
                    + world_echo_hint
                ),
                content_quantity_instruction=content_quantity,
                moments_note=("必须包含至少1条朋友圈内容" if is_chat else ""),
            )
            raw_content = await self._agenerate(
                SYSTEM_SITE_CONTENT,
                user_site,
                max_tokens=self._stage_budget("site", difficulty),
                stage=f"site:{st.value}",
            )
            content_data = _parse_json_response(raw_content)
            if isinstance(content_data, dict):
                content_data = [content_data]
            blocks = []
            for block_data in content_data:
                if not isinstance(block_data, dict):
                    continue
                metadata, is_world_echo = self._normalize_world_echo_metadata(
                    block_data.get("metadata"), world_echoes if is_world_echo_site else None,
                )
                blocks.append(SiteContentBlock(
                    block_type="noise" if is_world_echo else block_data.get("block_type", ""),
                    title=block_data.get("title", ""),
                    raw_content=block_data.get("raw_content", ""),
                    rendered_html="",
                    linked_clue_ids=[] if is_world_echo else self._normalize_site_linked_clues(
                        block_data.get("linked_clue_ids", []),
                        site_clues=site_clues,
                        all_clues=clues,
                        block_text=f"{block_data.get('title', '')}\n{block_data.get('raw_content', '')}",
                    ),
                    metadata=metadata,
                ))
            return SimulatedSite(
                site_type=st, name=site_names[st],
                url_base=f"{st.value}.example.com", description=f"模拟{site_names[st]}",
                content_blocks=blocks,
            )

        async def monitored_site(st: SiteType):
            try:
                return await build_one(st)
            except Exception as error:
                error.add_note('generation_step=site:' + st.value)
                raise

        tasks = [asyncio.create_task(monitored_site(st)) for st in site_types]
        try:
            results = await asyncio.gather(*tasks)
        except BaseException:
            # No old attempt may keep writing usage while a retry starts.
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        return [r for r in results if r is not None]
