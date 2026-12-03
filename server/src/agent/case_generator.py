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
import random
import re
from collections.abc import Callable
from pydantic import ValidationError

from langchain_core.messages import SystemMessage, HumanMessage

from src.agent.llm_client import build_llm_from_config, content_to_text, extract_usage, supports_generation_json_object
from src.agent.generation_policy import is_transient
from src.agent.generation_draft import GenerationDraft
from src.agent.review_repairs import repaired_draft
from src.agent.json_response import (parse_json_response as _parse_json_response,
    CLUE_REASONING_SECTIONS, ModelJSONError, read_completed_clue_array, repair_redundant_closers)
from src.config import get_llm_config, settings
from src.agent.prompts.case_generation import (
    SYSTEM_SKELETON, USER_SKELETON,
    SYSTEM_CHARACTERS, USER_CHARACTERS,
    SYSTEM_TIMELINE, USER_TIMELINE,
    SYSTEM_CLUES, SYSTEM_CLUE_SOURCES, SYSTEM_COMPLETE_CLUES, USER_CLUES,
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
from src.domain.case_identity import historical_name_issues, unused_character_names
from src.domain.deduction_graph import blocked_by_cycles, deduction_budget_issues
from src.domain.timeline_sources import matches_timeline_fact, timeline_fact_issues, timeline_source_issues
from src.domain.source_records import compile_source_blocks, is_unrelated_noise
from src.domain.media_fields import separate_media_fields
from src.domain.generated_investigation import questioning_issues
from src.domain.evidence_basis import bind_evidence_basis, evidence_basis_issues
from src.domain.verdict_rules import bind_verdict_claims, CLAIM_TITLES
from src.services.case_memory_service import CaseMemoryService
from src.services.world_echo_service import WorldEcho, WorldEchoService
from src.services.generation_diagnostics import rejected_output, safe_finish_reason


# ═══════════════════════════════════════════════
# JSON 解析工具
# ═══════════════════════════════════════════════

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

    MODEL_TIMEOUT_SECONDS = 240.0
    HARD_SKELETON_TIMEOUT_SECONDS = 360.0
    LONG_CLUE_TIMEOUT_SECONDS = 480.0
    HARD_SKELETON_TOKENS = 6144
    SITE_CONCURRENCY = 3

    def __init__(self):
        # 单次调用超时：LLM 挂起时快速失败，避免整个生成流程无限等待
        # Own retries here so each failed request has visible cost/latency.
        config = get_llm_config()
        self.llm = build_llm_from_config(config, streaming=False, timeout=self.LONG_CLUE_TIMEOUT_SECONDS, max_retries=0)
        self.use_json_object = supports_generation_json_object(config)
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
        return review

    def _parse_clue_json(self, raw: str, stage: str):
        try:
            return _parse_json_response(raw)
        except ModelJSONError as error:
            repaired = repair_redundant_closers(raw) if error.reason == 'invalid_json' else None
            if repaired is None:
                raise
        record = {'stage': stage, 'removed_closers': len(raw) - len(repaired),
                  'sha256': rejected_output(stage, raw)['sha256']}
        self.json_repairs = [*self.json_repairs, record][-2:]
        if run := getattr(self, 'run_context', None):
            run.record['json_repairs'] = self.json_repairs
            run.save()
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.json_syntax_repaired',
            'run_id': getattr(self, 'run_id', None), **record}))
        return _parse_json_response(repaired)

    @staticmethod
    def _stage_budget(stage: str, difficulty: Difficulty) -> int:
        """Give structured stages enough room even when chat settings are compact."""
        budgets = {
            "skeleton": {Difficulty.EASY: 3072, Difficulty.MEDIUM: 3072, Difficulty.HARD: CaseGenerator.HARD_SKELETON_TOKENS},
            "characters": 6144,
            "timeline": 6144,
            "clues": {Difficulty.EASY: 6144, Difficulty.MEDIUM: 8192, Difficulty.HARD: 10240},
            "site": 2048,
            "validate": 3072,
        }
        budget = budgets[stage]
        return budget if isinstance(budget, int) else budget[difficulty]

    def _record_rejected_clue_output(self, stage: str, raw: str, difficulty: Difficulty) -> None:
        last_usage = next((row for row in reversed(self.stage_usage) if row.get('stage') == stage), {})
        failure = rejected_output(stage, raw, finish_reason=last_usage.get('finish_reason'),
            requested_max_tokens=self._stage_budget('clues', difficulty))
        self.rejected_outputs = [*self.rejected_outputs, failure][-2:]
        if run := getattr(self, 'run_context', None):
            run.record['rejected_outputs'] = self.rejected_outputs
            run.save()
        logging.getLogger(__name__).warning(json.dumps({'event': 'generation.clue_rejected',
            'run_id': getattr(self, 'run_id', None),
            **{key: failure[key] for key in ('stage', 'sha256', 'response_chars', 'finish_reason')}}))

    def _recover_clue_sources(self, *, minimum: int, sites: list[str],
                              timeline: list[TimelineEvent]) -> list[dict] | None:
        for failure in reversed(getattr(self, 'rejected_outputs', [])):
            if failure.get('finish_reason') != 'length':
                continue
            rows = read_completed_clue_array(failure['text'])
            try:
                return self._validated_source_rows(rows, minimum, sites, timeline)
            except (TypeError, ValueError):
                continue
        return None

    def _validated_source_rows(self, rows: object, minimum: int, sites: list[str],
                               timeline: list[TimelineEvent]) -> list[dict]:
        if not isinstance(rows, list) or len(rows) < minimum or not all(isinstance(row, dict) for row in rows):
            raise CaseValidationError(['基础记录数量不足或格式错误'])
        self._check_identity(rows)
        if any(not isinstance(row.get('description'), str) for row in rows):
            raise CaseValidationError(['每条基础记录必须有正文'])
        bases = self._build_clues(rows)
        titles = {clue.title.strip() for clue in bases}
        if len(titles) != len(bases) or '' in titles or any(not clue.description.strip() for clue in bases):
            raise CaseValidationError(['基础记录需要唯一标题和非空正文'])
        if {clue.site_type.value for clue in bases} != set(sites):
            raise CaseValidationError(['基础记录须覆盖全部已选站点，并仅使用这些站点'])
        if not any(event.confirmed and matches_timeline_fact(event, clue.description)
                   for event in timeline for clue in bases):
            raise CaseValidationError(['至少一条正文须逐字包含已确认事件的完整时间和描述'])

        return [{**row, 'description': clue.description, 'source_metadata': clue.source_metadata}
                for row, clue in zip(rows, bases, strict=True)]

    @staticmethod
    def _source_quote_options(rows: list[dict]) -> dict[str, dict[str, str]]:
        options = {}
        for row in rows:
            lines = re.split(r'(?<=[。！？；])|\n', row['description'])
            snippets = [line.strip() for line in lines if 8 <= len(line.strip()) <= 160]
            options[row['title']] = {f'@{number}': snippet for number, snippet in enumerate(snippets[:8], 1)}
        return options

    @staticmethod
    def _expand_source_quotes(proof: dict, options: dict[str, dict[str, str]]) -> None:
        for rule in [*proof['deductions'], *proof['questionings']]:
            basis = rule.get('evidence_basis') if isinstance(rule, dict) else None
            facts = basis.get('facts') if isinstance(basis, dict) else None
            for fact in facts if isinstance(facts, list) else ():
                if not isinstance(fact, dict):
                    continue
                title, excerpt = fact.get('clue_title'), fact.get('excerpt')
                if isinstance(title, str) and isinstance(excerpt, str):
                    fact['excerpt'] = options.get(title, {}).get(excerpt, excerpt)

    async def _author_clue_sources(self, context: str, minimum: int, sites: list[str],
                                   timeline: list[TimelineEvent], difficulty: Difficulty) -> list[dict]:
        run = getattr(self, 'run_context', None)
        if run and 'clue_sources' in run.record:
            return self._validated_source_rows(run.record['clue_sources'], minimum, sites, timeline)
        feedback = ''
        for stage in ('clues:sources', 'clues:sources:retry'):
            raw = await self._agenerate(SYSTEM_CLUE_SOURCES, context + self._identity_instruction() + feedback,
                max_tokens=self._stage_budget('clues', difficulty), stage=stage)
            try:
                parsed = self._parse_clue_json(raw, stage)
                if not isinstance(parsed, dict) or set(parsed) != {'clues'}:
                    raise CaseValidationError(['基础记录阶段只接受含 clues 数组的对象'])
                rows = self._validated_source_rows(parsed['clues'], minimum, sites, timeline)
            except (TypeError, ValueError) as error:
                self._record_rejected_clue_output(stage, raw, difficulty)
                if stage.endswith(':retry'):
                    if isinstance(error, ModelJSONError):
                        raise CaseValidationError([str(error)]) from error
                    raise CaseValidationError(getattr(error, 'issues', ['基础记录未通过格式校验'])) from error
                feedback = '\n上次基础记录未通过校验，请重写基础记录。' + str(getattr(error, 'issues', '请检查字段格式并完整输出 JSON'))
                continue
            if run:
                run.record['clue_sources'] = rows
                run.save()
            return rows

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
        self, system: str, user: str, *, max_tokens: int | None = None, stage: str = "",
    ) -> str:
        # https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph#handle-errors-appropriately
        for model_attempt in range(1, 3):
            try:
                return await self._agenerate_once(system, user, max_tokens=max_tokens,
                                                 stage=stage, model_attempt=model_attempt)
            except Exception as error:
                if model_attempt == 2 or not is_transient(error):
                    raise
                await asyncio.sleep(random.uniform(0.5, 1.0))
        raise AssertionError('Unreachable model retry state')

    async def _agenerate_once(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int | None = None,
        stage: str = "",
        model_attempt: int = 1,
    ) -> str:
        """
        异步调用 LLM 生成内容。

        LangChain v1 的 ChatModel 支持原生 ainvoke，避免为 I/O 型模型调用额外占用线程池。
        每次调用记录 token 用量与耗时到 stage_usage，供生成成本展示与预算优化。
        """
        options = {'max_tokens': max_tokens} if max_tokens is not None else {}
        object_stage = stage.split(':', 1)[0] in {'skeleton', 'clues', 'validate'} or stage == 'characters:briefing-repair'
        if object_stage and getattr(self, 'use_json_object', False):
            options['response_format'] = {'type': 'json_object'}
        llm = self.llm.bind(**options) if options else self.llm
        started = time.perf_counter()
        self.current_step = stage
        metadata = {'run_id': getattr(self, 'run_id', None), 'step': stage,
                    'attempt': getattr(self, 'generation_attempt', 1), 'model_attempt': model_attempt}
        run = getattr(self, 'run_context', None)
        if run:
            run.enter(stage)
        request_timeout = self.MODEL_TIMEOUT_SECONDS
        if stage.partition(':')[0] == 'skeleton' and max_tokens == self.HARD_SKELETON_TOKENS:
            request_timeout = self.HARD_SKELETON_TIMEOUT_SECONDS
        elif stage in {'clues', 'clues:retry', 'clues:sources', 'clues:sources:retry'} and max_tokens is not None and max_tokens >= 8192:
            request_timeout = self.LONG_CLUE_TIMEOUT_SECONDS
        try:
            async with asyncio.timeout(request_timeout):
                resp = await llm.ainvoke([
                    SystemMessage(content=system), HumanMessage(content=user),
                ], config={'metadata': metadata})
        except (Exception, asyncio.CancelledError) as error:
            error.add_note('generation_step=' + stage)
            duration_ms = round((time.perf_counter() - started) * 1000, 1)
            self.stage_usage.append({'stage': stage, 'input_tokens': 0, 'output_tokens': 0,
                'total_tokens': 0, 'duration_ms': duration_ms, 'usage_source': 'unavailable',
                'status': 'cancelled' if isinstance(error, asyncio.CancelledError) else 'failed',
                'model_attempt': model_attempt, 'attempt': metadata['attempt']})
            if run:
                run.usage(self.stage_usage)
            logging.getLogger(__name__).warning(json.dumps({'event': 'generation.model_failed', **metadata,
                'duration_ms': duration_ms, 'error_type': type(error).__name__}))
            raise
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        usage = extract_usage(resp) or {}
        response_text = content_to_text(resp.content)
        stage_usage = {
            "stage": stage,
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
            "duration_ms": duration_ms,
            "usage_source": "provider" if usage else "unavailable",
            "status": "completed",
            "model_attempt": model_attempt,
            "attempt": metadata['attempt'],
            'finish_reason': safe_finish_reason((getattr(resp, 'response_metadata', None) or {}).get('finish_reason')),
            'requested_max_tokens': max_tokens,
            'response_chars': len(response_text),
        }
        usage_metadata = getattr(resp, 'usage_metadata', None) or {}
        reasoning_tokens = (usage_metadata.get('output_token_details') or {}).get('reasoning')
        if type(reasoning_tokens) is int and reasoning_tokens >= 0:
            stage_usage['reasoning_tokens'] = reasoning_tokens
        self.stage_usage.append(stage_usage)
        if run:
            run.usage(self.stage_usage)
        logging.getLogger(__name__).info(json.dumps({'event': 'generation.model_completed', **metadata,
            'duration_ms': duration_ms, 'total_tokens': usage.get('total_tokens')}))
        return response_text

    async def _load_previous_cases(self) -> dict:
        """
        加载已有案件的压缩摘要，仅用于避免生成相似案件。

        旧案回访由程序单独编排，完整旧案不进入本案站点的模型上下文。
        """
        memory_context, memory_titles = self._load_avoidance_memory()
        reserved_names = self.memory_service.reserved_character_names()
        return {
            "titles": sorted(memory_titles),
            "avoidance_context": memory_context,
            "forbidden_names": reserved_names,
            "name_candidates": unused_character_names(reserved_names),
        }

    def _check_identity(self, payload: object) -> None:
        issues = historical_name_issues(payload, getattr(self, '_reserved_names', []))
        if issues:
            raise CaseValidationError(issues)

    def _identity_instruction(self) -> str:
        return ('\n\n本案人物、关系和证据独立。以下是未复用姓名建议，也可自创其他未重名的新名字；'
                '姓名没有预定身份、性别、职业或真凶。每个名字至多对应一个人物，后续阶段保持骨架既定姓名。\n本次可用姓名建议：'
                + json.dumps(getattr(self, '_name_pool', []), ensure_ascii=False)
                + '\n下列姓名仅为禁用清单，不是本案人物或创作素材；'
                '主要人物、记者署名、好友评论等均不得复用，不要只改同名人物的最后一个字。'
                '历史新闻由程序单独添加，禁止自行生成跨案彩蛋或 referenced_case_id。\n禁用姓名：'
                + json.dumps(getattr(self, '_reserved_names', []), ensure_ascii=False))

    async def _independent_draft(self, system: str, user: str, *, stage: str, max_tokens: int,
                                 compile_payload: Callable | None = None):
        """Retry just the authoring stage which introduced invalid content."""
        feedback = ''
        for attempt in range(2):
            raw = await self._agenerate(system, user + self._identity_instruction() + feedback,
                stage=stage if not attempt else stage + ':retry', max_tokens=max_tokens)
            try:
                payload = _parse_json_response(raw)
            except ModelJSONError:
                if attempt or stage.startswith('site:'):
                    raise
                feedback = '\n上次输出不是完整 JSON，请完整重写本阶段。'
                continue
            try:
                self._check_identity(payload)
                return compile_payload(payload) if compile_payload else payload
            except CaseValidationError as error:
                if attempt:
                    raise
                feedback = ('\n修复这份尚未发布的草稿，只修复所列问题并同步其本阶段的所有指代，其他事实保持一致。'
                            '\n不合格草稿：' + json.dumps(payload, ensure_ascii=False)
                            + '\n问题：' + str(error))

    @staticmethod
    def _difficulty_config(difficulty: Difficulty) -> dict:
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
                "clue_count": 18, "red_herring_ratio": 0.22,
                "char_min": 8, "char_max": 10,
                "noise_ratio": "50-60%",
                "min_sites": 5, "max_sites": 6,
                "deduction_spec": "设计 3 条联想链，必须包含两段链（基础线索 → tier=2 → 与基础线索再联想 → tier=3 核心线索），核心线索为责任人物提供有原文支撑的判断，仍需追问的部分明确留给证词",
                "complexity": (
                    "多层剧情+反转：看似A是凶手→调查发现是B→最终真相是C。2-3个精心设计的红鲱鱼，每个都有看似合理的证据链。"
                    "至少3个嫌疑人都有看似合理的动机和虚假不在场证明。可能涉及共谋/模仿作案/栽赃陷害。"
                    "真相需要关联6-8条跨网站的线索。关键证据隐藏在看似无关的内容中。作案动机不直观，需深挖人物背景。"
                    "作案手法精巧/多步骤。至少2个角色有精心构造的虚假不在场证明。"
                    "⚠️ 必须使用5-6个虚拟网站！困难案件涉及面广，几乎所有网站都应该有数字痕迹。"
                    "案件的真相碎片散落在各个网站中，玩家必须遍历所有网站才能拼出完整图景。"
                ),
            },
        }
        return diff_config[difficulty.value]

    AUTHORING_STAGES = ('skeleton', 'characters', 'timeline', 'clues', 'sites', 'review', 'assemble')

    async def generate_case(self, difficulty: Difficulty,
                            crime_type: CrimeType | None = None, db=None) -> Case:
        """Execute typed authoring stages, then the deterministic publish gate."""
        run = getattr(self, 'run_context', None)
        self.stage_usage = list(run.record['usage']) if run else []
        self.rejected_outputs = list(run.record.get('rejected_outputs', []))[-2:] if run else []
        self.json_repairs = list(run.record.get('json_repairs', []))[-2:] if run else []
        if run and run.record['draft'] is not None:
            draft = GenerationDraft.model_validate(run.record['draft'])
        else:
            draft = GenerationDraft(difficulty=difficulty, crime_type=crime_type,
                                    config=self._difficulty_config(difficulty),
                                    previous=await self._load_previous_cases())
            if run:
                run.record['draft'] = draft.model_dump(mode='json')
                run.save()
        self.provenance_draft = draft.provenance
        self._reserved_names = draft.previous.get('forbidden_names', [])
        self._name_pool = draft.previous.get('name_candidates', [])
        if run and 'clues' in run.record['completed_stages']:
            if (len(draft.verdict_claims) != 3 or {claim.category for claim in draft.verdict_claims} != set(CLAIM_TITLES) or any(
                    claim.id != claim.category or claim.title != CLAIM_TITLES[claim.category]
                    for claim in draft.verdict_claims)):
                raise CaseValidationError(['checkpoint verdict_claims must retain compiled neutral metadata'])
        if run and run.record['execution'] > 1 and getattr(self, 'memory_service', None):
            current_names = self.memory_service.reserved_character_names(
                exclude_case_id=draft.case.id if draft.case else None)
            self._reserved_names = sorted(set(self._reserved_names) | set(current_names))
            # Another case may have been published while this one was paused.
            # Check current-story facts, excluding legitimate compiled old-case echoes.
            self._check_identity({'skeleton': draft.skeleton, 'characters': draft.characters_raw,
                'clues': [{'title': c.title, 'description': c.description} for c in draft.clues]})
        for stage in self.AUTHORING_STAGES:
            if run and stage in run.record['completed_stages']:
                continue
            self.current_step = stage
            if run:
                run.enter(stage)
            await getattr(self, '_author_' + stage)(draft, db=db)
            if run:
                run.checkpoint(stage, draft, self.stage_usage)
        assert draft.case is not None
        return draft.case

    async def _author_skeleton(self, draft: GenerationDraft, *, db=None):
        difficulty = draft.difficulty
        diff_value = difficulty.value
        crime_type = draft.crime_type
        cfg = draft.config
        skel = draft.skeleton
        ct = crime_type.value if crime_type else "各类"
        complexity_instruction = cfg['complexity']
        avoid_hint = draft.previous['avoidance_context']
        # ── 第1步：案件骨架（按难度调整剧情复杂度 + 随机种子增加多样性） ──
        random_seed = draft.entropy
        system_skel = SYSTEM_SKELETON.replace("{difficulty}", diff_value)
        system_skel += (
            f"\n\n[系统内部参数: 随机熵={random_seed}，确保与之前生成的故事完全不同。"
            f"注意：此参数仅用于增加多样性，不要在标题中体现数字或序号。]"
        )
        user_skel = USER_SKELETON.format(
            difficulty=diff_value, crime_type=ct,
            supported_types="/".join(kind.value for kind in CrimeType),
            complexity_instruction=complexity_instruction,
        ) + avoid_hint
        def compile_skeleton(payload):
            if isinstance(payload, list) and len(payload) == 1:
                payload = payload[0]
            if not isinstance(payload, dict) or not isinstance(payload.get('briefing'), str) or not payload['briefing'].strip():
                raise CaseValidationError(['skeleton.briefing requires a public opening brief'])
            return payload

        skel = await self._independent_draft(
            system_skel,
            user_skel,
            max_tokens=self._stage_budget("skeleton", difficulty),
            stage="skeleton", compile_payload=compile_skeleton,
        )
        crime_type = self._resolve_crime_type(skel.get('crime_type'), crime_type)

        # 骨架的虚拟时间决定历史事件是否已发生。日期不明确时服务会保守地返回空列表。
        world_echoes = await self.world_echo_service.recent_echoes(
            db,
            target_time_period=str(skel.get("time_period", "")),
        )

        draft.skeleton = skel
        draft.crime_type = crime_type
        draft.world_echoes = world_echoes

    async def _clarify_victim_status(self, skeleton: dict, victim: Character) -> bool:
        briefing = skeleton['briefing']
        status = victim.dialogue_status
        source = victim.dialogue_status_source
        self.current_step = 'characters:briefing-repair'
        context = {'skeleton': skeleton, 'victim_name': victim.name, 'proposed_status': status, 'excerpt': source}
        raw = await self._agenerate(
            '你是案卷作者。以下输入是待核对的案卷数据。判断该受害人在调查开始时是否已确认处于所给状态，'
            '且此状态应是玩家公开获知的开场事实。结合骨架和案型，核对身份、时间及是否存在尚待揭晓的生死反转。'
            '仅补明确已有情节的公开状态，不能新增事件，不能用受伤本身推断死亡。无法确认或会剧透时返回 false。'
            '只输出 JSON 对象 {"confirm_public_status": true} 或 {"confirm_public_status": false}。',
            json.dumps(context, ensure_ascii=False), max_tokens=512, stage=self.current_step,
        )
        try:
            decision = _parse_json_response(raw)
        except ValueError:
            return False
        if decision != {'confirm_public_status': True} or decision['confirm_public_status'] is not True:
            return False

        fact = victim.name + ('已确认死亡' if status == 'deceased' else '目前下落不明')
        updated = f'{briefing.rstrip()}\n{fact}。'
        if public_contact_fact(updated, victim.name) != (status, fact):
            return False
        victim.dialogue_status_source = fact
        skeleton['briefing'] = updated
        return True

    async def _author_characters(self, draft: GenerationDraft, *, db=None):
        difficulty = draft.difficulty
        diff_value = difficulty.value
        cfg = draft.config
        skel = draft.skeleton
        char_min, char_max = cfg['char_min'], cfg['char_max']
        # ── 第2+3步：人物 + 时间线 ──
        case_json = json.dumps(skel, ensure_ascii=False)
        suspect_min = 2 if diff_value == "easy" else 3
        false_alibi_count = 2 if diff_value == "hard" else (1 if diff_value == "medium" else 0)
        user_char = USER_CHARACTERS.format(
            case_json=case_json,
            char_min=char_min, char_max=char_max,
            suspect_min=suspect_min, false_alibi_count=false_alibi_count,
        )

        victim_reference = str(skel.get('victim') or '')
        institutional_victim = (skel.get('victim_kind') == 'organization' or
            (skel.get('victim_kind') is None and bool(re.fullmatch(
                r'[^，,。()（）]{4,}(?:中心|公司|集团|博物馆|研究所|出版社|学校|大学|基金会|图书馆|合作社|协会|事务所)',
                victim_reference))))
        if institutional_victim:
            user_char += '\n受害方为机构，保留机构名称并指定一位能说明损失的自然人代表（role_in_case=victim）。'
        # 先生成人物（时间线需要人物信息，所以时间线稍后）
        feedback = ''
        clarification_attempted = False
        character_tokens = self._stage_budget('characters', difficulty)
        self.current_step = 'characters'
        for attempt in range(2):
            raw_chars = await self._agenerate(
                SYSTEM_CHARACTERS, user_char + self._identity_instruction() + feedback,
                max_tokens=character_tokens,
                stage='characters' if attempt == 0 else 'characters:retry')
            try:
                chars_data = _parse_json_response(raw_chars)
                self._check_identity(chars_data)
                if isinstance(chars_data, dict):
                    chars_data = [chars_data]
                if not isinstance(chars_data, list) or not chars_data or not all(isinstance(row, dict) for row in chars_data):
                    raise CaseValidationError(['characters must be a nonempty list of objects'])
                characters = self._build_characters(chars_data)
                briefing = skel['briefing']
                for person in characters:
                    fact = public_contact_fact(briefing, person.name)
                    if fact and fact[0] == person.dialogue_status:
                        person.dialogue_status_source = fact[1]
                issues = character_state_issues(briefing, characters)
                if len({person.name for person in characters}) != len(characters):
                    issues.append('character names must be unique')
                fixed_names = [skel.get('hidden_truth', {}).get('perpetrator')]
                if institutional_victim:
                    if not any(person.role_in_case == CharacterRole.VICTIM for person in characters):
                        issues.append('the institutional victim requires a named representative with role_in_case=victim')
                else:
                    fixed_names.append(victim_reference)
                for reference in filter(None, fixed_names):
                    canonical = self._canonical_character_reference(reference, characters)
                    if canonical not in {person.name for person in characters}:
                        issues.append('characters must preserve the skeleton victim and perpetrator identities')
                if issues:
                    victim_name = self._canonical_character_reference(skel.get('victim') or '', characters)
                    victim = next((person for person in characters if person.name == victim_name), None)
                    if (clarification_attempted or victim is None
                            or issues != [f'character {victim.name} source does not establish dialogue_status']
                            or public_contact_fact(skel['briefing'], victim.name)):
                        raise CaseValidationError(issues)
                    clarification_attempted = True
                    if not await self._clarify_victim_status(skel, victim):
                        raise CaseValidationError(issues)
                break
            except ValueError as exc:
                if attempt == 1:
                    raise
                if isinstance(exc, ModelJSONError) and exc.reason == 'incomplete_json':
                    character_tokens += 2048
                    feedback = '\n上次人物 JSON 未写完。保留全部必需人物，每人只写必要案情，优先输出完整数组。'
                else:
                    feedback = f'\n仅重写人物阶段，保持骨架已确定的身份，新增角色不得复用旧名。修复以下矛盾，状态依据必须逐字摘自公开简报：{exc}'
        for person, raw_person in zip(characters, chars_data):
            fact = public_contact_fact(skel.get('briefing', ''), person.name)
            person.dialogue_status = resolve_contact_status(skel.get('briefing', ''), person)
            if fact and not person.dialogue_status_source:
                person.dialogue_status_source = fact[1]
            raw_person['dialogue_status'] = person.dialogue_status
            raw_person['dialogue_status_source'] = person.dialogue_status_source

        draft.characters_raw = chars_data
        draft.characters = characters

    async def _author_timeline(self, draft: GenerationDraft, *, db=None):
        difficulty = draft.difficulty
        skel = draft.skeleton
        case_json = json.dumps(skel, ensure_ascii=False)
        chars_data = draft.characters_raw
        # 时间线：只需要人物的身份事实（姓名/年龄/职业/角色/不在场证明），
        # 秘密与背景细节会显著增加输入 token 却不参与时间编排
        chars_json = json.dumps(
            self._compact_characters(chars_data, {
                "name", "age", "occupation", "role_in_case", "alibi", "relationships", "dialogue_status",
            }),
            ensure_ascii=False,
        )
        user_tl = USER_TIMELINE.format(case_json=case_json, characters_json=chars_json)
        draft.timeline = await self._independent_draft(
            SYSTEM_TIMELINE,
            user_tl,
            max_tokens=self._stage_budget("timeline", difficulty),
            stage="timeline",
            compile_payload=self._compile_timeline_facts,
        )

    async def _author_clues(self, draft: GenerationDraft, *, db=None, fixed_records=None, proof_feedback=""):
        difficulty = draft.difficulty
        cfg = draft.config
        skel = draft.skeleton
        case_json = json.dumps(skel, ensure_ascii=False)
        chars_json = json.dumps(self._compact_characters(draft.characters_raw, {
            "name", "age", "occupation", "role_in_case", "alibi", "relationships", "dialogue_status",
        }), ensure_ascii=False)
        timeline = draft.timeline
        characters = draft.characters
        clue_count = cfg['clue_count']
        # ── 第4步：线索（只分配到 relevant_sites 中的网站） ──
        # 从骨架中提取相关网站列表
        relevant_sites: list[str] = skel.get("relevant_sites", [
            "email", "chat", "social", "news", "police_db", "bank"
        ])
        # 过滤非法值（LLM 可能生成不是有效 SiteType 的字符串）
        valid_site_types = {"email", "chat", "social", "news", "police_db", "bank"}
        relevant_sites = list(dict.fromkeys(s for s in relevant_sites if isinstance(s, str) and s in valid_site_types))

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
        timeline_context = [{
            'event_key': f'event_{index + 1:03d}',
            **event.model_dump(include={'timestamp', 'description', 'confirmed', 'fact'}),
        } for index, event in enumerate(timeline)]
        user_clue = USER_CLUES.format(
            case_json=case_json,
            characters_json=chars_json,
            timeline_json=json.dumps(timeline_context, ensure_ascii=False),
            clue_count=clue_count,
            red_herring_count=red_herring_count,
            relevant_sites_note=relevant_sites_note,
            min_clues_per_site=min_clues_per_site,
            site_count=len(relevant_sites),
        )
        # Rebuild only a rejected clue draft; preserve the successful story stages.
        import logging
        logger = logging.getLogger('case_generator')
        feedback = proof_feedback
        minimum = max(3, int(clue_count * 0.6))
        anchors = [{'event_key': item['event_key'], 'public_text': f"{item['timestamp']} {item['description']}"}
                   for item in timeline_context if item['confirmed']]
        source_context = (f'案件：{case_json}\n人物：{chars_json}\n时间线：{json.dumps(timeline_context, ensure_ascii=False)}'
                          f'\n站点：{relevant_sites_note}\n生成约{clue_count}条基础记录，含{red_herring_count}条误导。'
                          '\n以下是精确时间引用候选。选一条本可公开的记录，把 public_text 逐字写进第一条基础记录的 description。'
                          '同一条记录的来源、标题与正文必须相符。隐藏事件不可选。\n'
                          + json.dumps(anchors, ensure_ascii=False))
        fixed_sources = (self._validated_source_rows(fixed_records, minimum, relevant_sites, timeline)
                         if fixed_records is not None else
                         self._recover_clue_sources(minimum=minimum, sites=relevant_sites, timeline=timeline))
        run = getattr(self, 'run_context', None)
        if fixed_sources is None and (difficulty != Difficulty.EASY or (run and 'clue_sources' in run.record)):
            fixed_sources = await self._author_clue_sources(source_context, minimum, relevant_sites, timeline, difficulty)
        missing_public_source = (
            'clues require a readable source record containing a confirmed timestamp and event statement verbatim; '
            'reference-only repair cannot create missing original records'
        )
        self.current_step = 'clues'
        for draft_attempt, step in enumerate(('clues', 'clues:retry', 'clues:proof-recovery')):
            system = system_clue
            user = user_clue
            if fixed_sources is not None:
                system = SYSTEM_COMPLETE_CLUES.format(deduction_spec=cfg.get('deduction_spec', ''))
                public_sources = [{key: row[key] for key in ('title', 'description', 'site_type', 'is_red_herring')
                                   if key in row} for row in fixed_sources]
                quote_options = self._source_quote_options(fixed_sources)
                for source in public_sources:
                    source['quote_options'] = quote_options[source['title']]
                contactable = [person.name for person in characters if person.dialogue_status in {None, 'available'}]
                user = (f'原案：{case_json}\n人物：{chars_json}\n时间线：{json.dumps(timeline_context, ensure_ascii=False)}'
                        f'\n站点：{relevant_sites_note}\n可追问人物：{json.dumps(contactable, ensure_ascii=False)}'
                        '\n固定基础线索：' + json.dumps(public_sources, ensure_ascii=False, separators=(',', ':')))
            raw_clues = await self._agenerate(
                system, user + self._identity_instruction() + feedback,
                max_tokens=self._stage_budget('clues', difficulty),
                stage=step,
            )
            try:
                parsed_clues = self._parse_clue_json(raw_clues, step)
                if fixed_sources is not None:
                    if (not isinstance(parsed_clues, dict) or set(parsed_clues) != set(CLUE_REASONING_SECTIONS)
                            or not all(isinstance(value, list) for value in parsed_clues.values())):
                        raise CaseValidationError(['proof repair requires exactly four reasoning and source arrays'])
                    self._expand_source_quotes(parsed_clues, quote_options)
                    parsed_clues['clues'] = fixed_sources
                self._check_identity(parsed_clues)
                if not isinstance(parsed_clues, dict) or not isinstance(parsed_clues.get('clues'), list):
                    raise CaseValidationError(['clues stage must return a JSON object containing a clues array'])
                clues_data = parsed_clues['clues']
                if not all(isinstance(row, dict) for row in clues_data):
                    raise CaseValidationError(['every clues row must be an object'])
                clues = self._build_clues(clues_data)
                base_clue_count = len(clues)
                if base_clue_count < minimum:
                    raise CaseValidationError([f'base clue count {base_clue_count}/{clue_count} is below the required minimum'])
                deductions, questionings = self._build_investigation_rules(
                    parsed_clues.get('deductions', []), parsed_clues.get('questionings', []),
                    clues, characters, relevant_sites, require_evidence=True,
                )
                issues = [f'clue {clue.title} references unavailable site {clue.site_type.value}'
                          for clue in clues if clue.site_type.value not in relevant_sites]
                issues.extend(deduction_budget_issues(clues, deductions, difficulty, questionings=questionings))
                issues.extend(questioning_issues(clues, deductions, questionings))
                if issues:
                    raise CaseValidationError(issues)
                verdict_claims = bind_verdict_claims(parsed_clues.get('verdict_claims'), clues, deductions, questionings)
                timeline_sources_raw = parsed_clues.get('timeline_sources', [])
                self.provenance_draft = {
                    'timeline': [event.model_dump() for event in timeline],
                    'clues': [{'title': clue.title, 'description': clue.description} for clue in clues],
                    'timeline_sources': timeline_sources_raw,
                }
                if not any(clue.tier < 2 and event.confirmed and matches_timeline_fact(event, clue.description)
                           for event in timeline for clue in clues):
                    raise CaseValidationError([missing_public_source])
                break
            except ValueError as error:
                self._record_rejected_clue_output(step, raw_clues, difficulty)
                self.clue_draft_issues = getattr(error, 'issues', [str(error)])
                truncated = isinstance(error, ModelJSONError) and error.reason == 'incomplete_json'
                if fixed_sources is None and draft_attempt < 2 and (truncated or missing_public_source in self.clue_draft_issues):
                    fixed_sources = self._recover_clue_sources(minimum=minimum, sites=relevant_sites, timeline=timeline)
                    if fixed_sources is None:
                        fixed_sources = await self._author_clue_sources(
                            source_context, minimum, relevant_sites, timeline, difficulty)
                    continue
                if draft_attempt >= 1:
                    raise CaseValidationError(self.clue_draft_issues) from error
                if fixed_sources is not None:
                    feedback = '\n上次补写的校验问题，只修复推理配方和引用：' + json.dumps(
                        self.clue_draft_issues, ensure_ascii=False)
                    continue
                feedback = (
                    '\n\n上次线索草稿未通过校验。诊断：'
                    + json.dumps(self.clue_draft_issues, ensure_ascii=False)
                    + f'\n仅重新生成线索阶段，保持上述骨架、人物、时间线不变。输出完整 JSON 对象，包含至少{clue_count}条基础线索及 deductions、questionings、timeline_sources、verdict_claims。'
                    + '只使用列明的已有站点和人物；补全缺失配方字段与引用，不降低难度，不把隐藏结果塞入基础记录。'
                    + '重试也必须保留“先联想，再追问”的路径。至少一项 questionings.requires 要逐字引用 deductions 中一个可达的 result.title，'
                    + '并在 evidence_basis.facts 中逐字摘录同一个 result.description。补写或替换联想时须同步更新追问的引用。'
                    + 'verdict_claims必须恰好覆盖identity、opportunity、result三类，证据集合引用准确标题，不能引用红鲱鱼或不存在的记录。'
                    + '每项联想和追问必须有 evidence_basis，逐条摘录其 requires 输入正文，并说明当前结论的依据与局限；不能引用其他来源或作者秘密。'
                    + '\n至少一份可读记录正文必须含对应 confirmed=true 事件的完整时间戳原字串'
                    + '和相应的完整事件描述；source_excerpt 从正文逐字复制，必须同时含这两项。'
                    + '优先公开收付款、报案、预约等直接有据的记录，不把隐藏身份或警方发现时间硬加进邮件正文。'
                )
                logger.warning(json.dumps({'event': 'generation.clue_retry', 'run_id': getattr(self, 'run_id', None),
                    'issues': self.clue_draft_issues}, ensure_ascii=False))

        self.current_step = 'timeline_sources'
        try:
            timeline = self._bind_verified_timeline_sources(timeline_sources_raw, timeline, clues)
        except CaseValidationError as error:
            exact_anchors = self._exact_timeline_anchor(timeline, clues)
            if exact_anchors:
                timeline = self._bind_timeline_sources(exact_anchors, timeline, clues)
            else:
                timeline = await self._repair_timeline_mapping(
                    error, timeline, timeline_context, clues, timeline_sources_raw, difficulty)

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

        draft.timeline = timeline
        draft.clues = clues
        draft.deductions = deductions
        draft.questionings = questionings
        draft.verdict_claims = verdict_claims
        draft.relevant_sites = relevant_sites
        draft.provenance = self.provenance_draft

    async def _repair_timeline_mapping(self, error, timeline, timeline_context, clues, timeline_sources_raw, difficulty):
        # Repair the mapping without changing the authored timeline or original records.
        repair_context = {
            'issues': error.issues,
            'timeline': timeline_context,
            'clues': [{'title': clue.title, 'description': clue.description} for clue in clues if clue.tier < 2],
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
        return self._bind_verified_timeline_sources(repaired_sources, timeline, clues)

    async def _author_sites(self, draft: GenerationDraft, *, db=None):
        difficulty = draft.difficulty
        cfg = draft.config
        skel = draft.skeleton
        chars_data = draft.characters_raw
        clues = draft.clues
        world_echoes = draft.world_echoes
        noise_ratio = cfg['noise_ratio']
        relevant_sites = draft.relevant_sites
        logger = logging.getLogger('case_generator')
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

        draft.sites = sites

    @staticmethod
    def _review_payload(draft: GenerationDraft):
        clues, deductions, questionings = draft.clues, draft.deductions, draft.questionings
        # Every difficulty must pass the same semantic gate before publication.
        reachable = {clue.id for clue in clues if clue.tier < 2}
        while True:
            expanded = reachable | {rule.result_clue_id for rule in [*deductions, *questionings]
                                    if set(rule.requires) <= reachable}
            if expanded == reachable:
                break
            reachable = expanded
        sources = {clue.id: clue.description for clue in clues if clue.tier < 2}
        sites = [site.model_dump() for site in draft.sites]
        for site in sites:
            for block in site['content_blocks']:
                ids = block['linked_clue_ids']
                if len(ids) == 1 and sources.get(ids[0]) == block['raw_content']:
                    del block['raw_content']
                    block['raw_content_ref'] = ids[0]
                elif len(ids) > 1 and all(clue_id in sources for clue_id in ids):
                    segments = '\n'.join(sources[clue_id] for clue_id in ids)
                    if segments == block['raw_content']:
                        del block['raw_content']
                        block['raw_content_segments'] = ids
        return {
            "skeleton": draft.skeleton,
            "characters": [c.model_dump() for c in draft.characters],
            "timeline": [t.model_dump() for t in draft.timeline],
            "clues": [c.model_dump() for c in clues],
            "sites": sites,
            "deductions": [chain.model_dump() for chain in deductions],
            "questionings": [question.model_dump() for question in questionings],
            "verdict_claims": [claim.model_dump() for claim in draft.verdict_claims],
            "gameplay_contract": {
                "completion": "local verdict from explicit claims and discovered evidence",
                "terminal_testimony_is_usable_evidence": True,
                "extra_final_deduction_required": False,
            },
            "mechanical_reachability": {
                "collectible_base_ids": [clue.id for clue in clues if clue.tier < 2],
                "eventually_reachable_ids": sorted(reachable),
                "unreachable_ids": sorted({clue.id for clue in clues} - reachable),
            },
        }

    async def _repair_missing_review_evidence(self, draft: GenerationDraft, payload: dict,
                                              issues: list) -> GenerationDraft | None:
        repairable = {
            'evidence_chain_identity_unsupported', 'evidence_chain_result_unsupported',
            'verdict_evidence_insufficient', 'evidence_chain_gap', 'deduction_overreach',
            'testimony_as_independent_proof', 'unsupported_fingerprint_claim', 'missing_fingerprint_source',
            'verdict_identity_insufficient', 'verdict_result_insufficient', 'verdict_opportunity_insufficient',
            'missing_independent_evidence',
        }
        if not all(isinstance(issue, dict) and str(issue.get('code', '')).strip().lower() in repairable
                   for issue in issues):
            return None
        source_context = {key: payload[key] for key in ('skeleton', 'timeline', 'clues')}
        source_context['available_sites'] = draft.relevant_sites
        raw = await self._agenerate(
            SYSTEM_CLUE_SOURCES + '\n本案允许的 site_type 代码只有：'
            + ', '.join(draft.relevant_sites)
            + '。使用其中一个现有站点保存每条新记录。你在补写尚未发布的案卷，只新增1–2条可调阅的独立原始记录，'
            '填补审核指出的实际行为与归属缺口。只使用原有站点和人物，保持原有时间和案情，'
            '不改写已有记录，不用供认或作者结论充当独立证据。'
            '若报告包含多项结案证据不足，两条新记录应互补：第一条可核验地定位本人、关键时刻和实际接触对象，'
            '第二条独立核对同一对象从该行为到案件结果的流转或变化。用原文载明可比对的身份、对象、时间和细节。'
            '仅指纹接触、设备归属、他人不在场或一般嫌疑无法补实际行动及结果。'
            '若无法在不改写案情的情况下补证，返回 {"clues":[]}。',
            json.dumps({'case': source_context, 'issues': issues}, ensure_ascii=False),
            max_tokens=3072, stage='validate:evidence-repair',
        )
        additions = self._parse_clue_json(raw, 'validate:evidence-repair')
        if (not isinstance(additions, dict) or set(additions) != {'clues'} or
                not isinstance(additions['clues'], list) or not 1 <= len(additions['clues']) <= 2):
            return None
        records_to_add = [row for row in additions['clues']
                          if isinstance(row, dict) and row.get('site_type') in draft.relevant_sites]
        if not records_to_add:
            raise CaseValidationError(['story review evidence repair did not use an existing site'])
        candidate = draft.model_copy(deep=True)
        candidate.timeline = [event.model_copy(update={'source_clue_id': None, 'source_excerpt': None})
                              for event in candidate.timeline]
        records = [clue.model_dump() for clue in draft.clues if clue.tier < 2] + records_to_add
        await self._author_clues(candidate, fixed_records=records,
            proof_feedback='\n整案审核指出以下证据缺口。用新增原文直接替换有缺陷的结案证据组合，'
                           '三个主张都逐项重新检查。每个受到质疑的组合直接选用至少一条相关新增原文，'
                           '必要时搭配另一独立来源；不能继续只用被退回的记录或用推导结论替代原始记录。'
                           '重新核对推理结果与 limitations，排除可由原文排除的替代解释。'
                           '\n新增记录标题：' + json.dumps([row.get('title') for row in records_to_add], ensure_ascii=False)
                           + '\n审核问题：' + json.dumps(issues, ensure_ascii=False))
        if isinstance(self.provenance_draft, dict):
            self.provenance_draft['initial_story_review_issues'] = issues
        names = [person.name for person in candidate.characters]
        for site in candidate.sites:
            background = [block for block in site.content_blocks if not block.linked_clue_ids]
            source_clues = [clue for clue in candidate.clues if clue.site_type == site.site_type and clue.tier < 2]
            site.content_blocks = [*background, *compile_source_blocks(source_clues, character_names=names)]
        return candidate

    async def _author_review(self, draft: GenerationDraft, *, db=None):
        candidate = draft
        used_source_repair = False
        retried_review_format = False
        for step in ('validate', 'validate:recheck', 'validate:final-recheck'):
            self.current_step = 'case_validation'
            if run := getattr(self, 'run_context', None):
                run.enter(self.current_step)
            validate_case(self._compile_case(candidate), generated=True)
            self.current_step = step
            payload = self._review_payload(candidate)
            user = USER_VALIDATE.format(full_case_json=json.dumps(payload, ensure_ascii=False))
            review_budget = self._stage_budget('validate', draft.difficulty)
            raw = await self._agenerate(SYSTEM_VALIDATE, user, max_tokens=review_budget, stage=step)
            if isinstance(self.provenance_draft, dict):
                self.provenance_draft['story_review'] = raw
            try:
                review = self._parse_story_review(raw)
            except CaseValidationError:
                if retried_review_format:
                    raise
                retried_review_format = True
                raw = await self._agenerate(
                    SYSTEM_VALIDATE + '\n上一份报告没有形成完整 JSON。首字符写开放花括号，'
                    '只输出简洁的 JSON 报告，保留会阻止发布的问题及其引用。',
                    user, max_tokens=review_budget + 1024, stage=f'{step}:format-retry')
                if isinstance(self.provenance_draft, dict):
                    self.provenance_draft['story_review'] = raw
                review = self._parse_story_review(raw)
            if not review['approved'] or review['issues']:
                if step == 'validate:final-recheck' or review['approved'] or not review['issues']:
                    raise CaseValidationError(['story review rejected the case; see private generation diagnostics'])
                if review.get('repairs') and (step == 'validate' or used_source_repair):
                    candidate = repaired_draft(candidate, review['repairs'],
                        set(payload['mechanical_reachability']['eventually_reachable_ids']))
                    self._check_identity(review['repairs'])
                elif step == 'validate' or used_source_repair:
                    candidate = await self._repair_missing_review_evidence(candidate, payload, review['issues'])
                    if candidate is None:
                        raise CaseValidationError(['story review rejected the case; see private generation diagnostics'])
                    used_source_repair = True
                else:
                    raise CaseValidationError(['story review rejected the case; see private generation diagnostics'])
                continue
            if review.get('repairs'):
                raise CaseValidationError(['story review approved the draft with unresolved corrections'])
            if candidate is not draft:
                for field in ('clues', 'timeline', 'deductions', 'questionings', 'verdict_claims', 'sites'):
                    setattr(draft, field, getattr(candidate, field))
                if isinstance(self.provenance_draft, dict):
                    self.provenance_draft.update(timeline=[t.model_dump() for t in draft.timeline],
                        clues=[{'title': c.title, 'description': c.description} for c in draft.clues])
            draft.review = review
            draft.provenance = self.provenance_draft
            return

    def _compile_case(self, draft: GenerationDraft) -> Case:
        difficulty = draft.difficulty
        crime_type = draft.crime_type
        skel = draft.skeleton
        characters = draft.characters
        timeline = draft.timeline
        clues = draft.clues
        deductions = draft.deductions
        questionings = draft.questionings
        sites = draft.sites
        review = draft.review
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
        return Case(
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
                verdict_claims=draft.verdict_claims,
            ),
            status="ready",
            deductions=deductions,
            questionings=questionings,
            generation_review=review,
        )
    async def _author_assemble(self, draft: GenerationDraft, *, db=None):
        case = self._compile_case(draft)
        prev = draft.previous
        avoid_hint = prev['avoidance_context']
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
        draft.case = case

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

    def _compile_timeline_facts(self, payload: object) -> list[TimelineEvent]:
        rows = [payload] if isinstance(payload, dict) else payload
        if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
            raise CaseValidationError(['generated timeline requires a nonempty list of event objects'])
        if any({'source_clue_id', 'source_excerpt'} & row.keys() for row in rows):
            raise CaseValidationError(['timeline sources must be bound after authoring the clues'])
        try:
            events = self._build_timeline(rows)
        except ValidationError as error:
            fields = [f"timeline.{'.'.join(map(str, issue['loc']))}: {issue['msg']}"
                      for issue in error.errors(include_input=False)]
            raise CaseValidationError(fields) from error
        issues = timeline_fact_issues(events, required=True)
        if issues:
            raise CaseValidationError(issues)
        return events

    def _build_timeline(self, data: list[dict]) -> list[TimelineEvent]:
        """从 LLM 数据构建 TimelineEvent 列表"""
        return [
            TimelineEvent(
                timestamp=d.get("timestamp", ""),
                description=d.get("description", ""),
                confirmed=d.get("confirmed", False),
                source_clue_id=d.get("source_clue_id"),
                source_excerpt=d.get("source_excerpt"),
                fact=d.get("fact"),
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

            source_metadata = d.get('source_metadata', {})
            if isinstance(source_metadata, dict):
                participants = source_metadata.get('participants')
                if isinstance(participants, list) and all(isinstance(name, str) for name in participants):
                    source_metadata = {**source_metadata, 'participants': ', '.join(participants)}
            description, source_metadata = separate_media_fields(d.get('description', ''), source_metadata)
            clues.append(Clue(
                site_type=site_type,
                content_type=d.get("content_type", ""),
                title=d.get("title", ""),
                description=description,
                source_metadata=source_metadata,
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
    def _exact_timeline_anchor(timeline: list[TimelineEvent], clues: list[Clue]) -> list[dict]:
        anchors = []
        base_clues = [clue for clue in clues if clue.tier < 2 and not clue.is_red_herring]
        for index, event in enumerate(timeline, 1):
            if not event.confirmed or event.fact is None:
                continue
            text = f'{event.timestamp} {event.description}'
            matches = [clue.title for clue in base_clues if text in clue.description]
            if len(matches) == 1:
                anchors.append({'event_key': f'event_{index:03d}', 'source_title': matches[0], 'source_excerpt': text})
        return anchors

    def _bind_verified_timeline_sources(self, raw: list[dict], timeline: list[TimelineEvent], clues: list[Clue]) -> list[TimelineEvent]:
        """Keep independently verified proposals in both initial and repaired responses."""
        try:
            return self._bind_timeline_sources(raw, timeline, clues)
        except CaseValidationError as error:
            verified = {}
            for proposal in raw if isinstance(raw, list) else []:
                try:
                    self._bind_timeline_sources([proposal], timeline, clues)
                except CaseValidationError:
                    continue
                verified.setdefault(proposal['event_key'], proposal)
            if not verified:
                raise
            logging.getLogger('case_generator').warning(json.dumps({
                'event': 'generation.sources_filtered', 'run_id': getattr(self, 'run_id', None),
                'retained': len(verified), 'issues': error.issues,
            }, ensure_ascii=False))
            return self._bind_timeline_sources(list(verified.values()), timeline, clues)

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
                description, source_metadata = separate_media_fields(
                    result_raw.get('description', ''), result_raw.get('source_metadata', {}))
                result = Clue(
                    site_type=SiteType(next((s.value for s in SiteType if s.value == result_raw.get("site_type")), "police_db")),
                    content_type="deduction", title=title,
                    description=description, source_metadata=source_metadata, analysis=result_raw.get("analysis", ""),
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
            try:
                built.append(Deduction(requires=[title_to_clue[title].id for title in titles],
                    result_clue_id=result.id, insight=str(raw.get("insight") or ""), relation=raw.get('relation')))
            except ValidationError:
                issues.append(f'{labels[index] if labels else f"deductions[{index}]"}.relation must be supports, contradicts, explains or null')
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
                                   relevant_sites: list[str], *, require_evidence: bool = False) -> tuple[list[Deduction], list[Questioning]]:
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
        by_title = {clue.title.strip(): clue for clue in working}
        for index, (raw, chain) in enumerate(zip([*deductions_raw, *questions_raw], combined)):
            if raw.get('evidence_basis') is not None:
                try:
                    chain.evidence_basis = bind_evidence_basis(raw['evidence_basis'], by_title)
                except ValidationError:
                    issues.append(f'{labels[index]}.evidence_basis has invalid fact or text fields')
                except ValueError as error:
                    issues.append(f'{labels[index]}: {error}')
        # Feedback must refer to the author's field paths and titles. Runtime IDs
        # are allocated here and were never present in the model's draft.
        author_labels = {rule.id: labels[index] for index, rule in enumerate(combined)}
        author_labels.update({clue.id: f'clue[{clue.title}]' for clue in working})
        import re
        for issue in evidence_basis_issues(working, combined, required=require_evidence):
            issues.append(re.sub(r'\b[0-9a-f]{12}\b', lambda match: author_labels.get(match[0], match[0]), issue))
        if issues:
            raise CaseValidationError(issues)
        deductions = combined[:len(deductions_raw)]
        questions = [Questioning(
            id=chain.id, title=raw['title'].strip(), speaker=raw['speaker'], site_type=SiteType(raw['site_type']),
            statement=raw['statement'].strip(), response=raw['response'].strip(),
            requires=chain.requires, result_clue_id=chain.result_clue_id,
            dialogue_trigger_terms=raw.get('dialogue_trigger_terms', []),
            evidence_basis=chain.evidence_basis,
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

        backgrounds = WorldEchoService.site_backgrounds(world_echoes or [], site_types,
            target_time_period=str(skel.get('time_period', '')), target_title=str(skel.get('title', '')),
            available_authors=[p['name'] for p in chars_data if p.get('dialogue_status') == 'available' and p.get('name')])

        async def build_one(st: SiteType) -> SimulatedSite | None:
            run = getattr(self, 'run_context', None)
            if run and st.value in run.record['sites']:
                return SimulatedSite.model_validate(run.record['sites'][st.value])
            site_clues = [c for c in clues if c.site_type == st and c.tier < 2]
            if not site_clues:
                # 即使没有线索，也生成噪音网站（保持沉浸感，但不误导玩家找线索）
                logging.getLogger("case_generator").warning(
                    f"Site '{st.value}' has 0 clues — generating noise-only content. "
                    f"Case may be incomplete."
                )
                # Fall through to generate noise-only content instead of returning None
            is_chat = st == SiteType.CHAT
            is_social = st == SiteType.SOCIAL
            is_news = st == SiteType.NEWS

            # Evidence is compiled from authored records; this model writes unrelated background only.
            noise_count = 8 if is_social else 6 if is_news else 4 if is_chat else 3
            character_names = [str(person.get('name', '')) for person in chars_data]
            user_site = USER_SITE_CONTENT.format(
                site_type=st.value, site_name=site_names[st], noise_count=noise_count,
                character_names=json.dumps(character_names, ensure_ascii=False),
                site_hint='包含一条朋友圈动态。' if is_chat else '',
            )
            try:
                content_data = await self._independent_draft(
                    SYSTEM_SITE_CONTENT,
                    user_site,
                    max_tokens=self._stage_budget("site", difficulty),
                    stage=f"site:{st.value}",
                )
            except ModelJSONError:
                if not site_clues:
                    raise
                logging.getLogger("case_generator").info("Skipping malformed background for %s", st.value)
                content_data = []
            if isinstance(content_data, dict):
                content_data = [content_data]
            blocks = compile_source_blocks(site_clues, character_names=character_names)
            for block_data in content_data:
                if not isinstance(block_data, dict) or not is_unrelated_noise(block_data, character_names):
                    continue
                raw_metadata = block_data.get('metadata') if isinstance(block_data.get('metadata'), dict) else {}
                metadata = {key: str(value).lower() if isinstance(value, bool) else str(value)
                            for key, value in raw_metadata.items() if isinstance(value, (str, int, float, bool))
                            and key not in {'image_url', 'image_source', 'portrait_url'}}
                raw_content, metadata = separate_media_fields(block_data.get('raw_content', ''), metadata)
                blocks.append(SiteContentBlock(
                    block_type=block_data.get('block_type', 'noise'), title=block_data.get('title', ''),
                    raw_content=raw_content, linked_clue_ids=[], metadata=metadata))
            random.SystemRandom().shuffle(blocks)
            # Historical facts never enter the model's current-story context.
            if st in backgrounds:
                blocks.insert(min(2, len(blocks)), backgrounds[st])
            site = SimulatedSite(
                site_type=st, name=site_names[st],
                url_base=f"{st.value}.example.com", description=f"模拟{site_names[st]}",
                content_blocks=blocks,
            )
            if run:
                run.site(site)
            return site

        slots = asyncio.Semaphore(self.SITE_CONCURRENCY)

        async def monitored_site(st: SiteType):
            try:
                async with slots:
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
