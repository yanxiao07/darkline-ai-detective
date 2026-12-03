import asyncio
import json
import pytest
from types import SimpleNamespace

from src.agent.case_generator import CaseGenerator
from src.models.case import CharacterRole, CrimeType, Difficulty
from src.services.case_memory_service import CaseMemoryService
from src.services.world_echo_service import WorldEcho
from tests.test_case_validator import make_case
from src.domain.case_validator import CaseValidationError
from tests.test_generation_recipe_gate import with_raw_bases


def test_generation_keeps_inference_out_of_site_prompts_and_archive_fallback():
    generator = CaseGenerator.__new__(CaseGenerator)
    fixture = make_case()
    base = [clue.model_dump() for clue in fixture.clues]
    source_quote = '2026-10-19 18:20，扫描器记录了一次寄件。'
    base[0]['description'] += source_quote
    for index, clue in enumerate(base):
        clue["site_type"] = "email" if index < 3 else "bank"
    site_prompts = []

    async def no_history(*args, **kwargs):
        return []

    async def previous():
        return {"avoidance_context": "", "titles": []}

    async def generate(system, user, *, max_tokens=None, stage=""):
        if stage == "skeleton":
            return json.dumps({"title": "测试档案", "briefing": "请核实寄件记录。", "relevant_sites": ["email", "bank", "police_db"],
                               "hidden_truth": {"perpetrator": "Lin Mei", "motive": "Debt", "method": "Forgery"}})
        if stage == "characters":
            return json.dumps([person.model_dump() for person in fixture.characters])
        if stage == "timeline":
            return json.dumps([{'timestamp': '2026-10-19 18:20', 'description': '扫描器记录了一次寄件',
                'confirmed': True, 'fact': {'occurrence': 'parcel-handoff', 'kind': 'actual'}}])
        if stage.startswith("clues"):
            return json.dumps(with_raw_bases({"clues": base, "deductions": [{
                "requires": [base[0]["title"], base[1]["title"]],
                "result": {"title": "隐藏推理结论", "description": "只在联想之后出现", "site_type": "email", "tier": 2},
            }], 'questionings': [{'title': '核对记录', 'speaker': 'Lin Mei', 'site_type': 'email',
                'statement': '款项来自材料报销。', 'requires': ['隐藏推理结论', base[2]['title']],
                'response': '这段补充证词在核对资料之后才取得，原来的收款说法需要修正。',
                'result': {'title': '隐藏补充证词', 'description': '收款用途需要按记录重新核对。',
                    'site_type': 'email', 'tier': 2, 'supports_truth': ['method']}}],
                'timeline_sources': [{'event_key': 'event_001', 'source_title': base[0]['title'], 'source_excerpt': source_quote}],
                'verdict_claims': [
                    {'category': 'identity', 'evidence_sets': [[base[0]['title'], base[1]['title']]]},
                    {'category': 'opportunity', 'evidence_sets': [['隐藏推理结论']]},
                    {'category': 'result', 'evidence_sets': [['隐藏补充证词']]},
                ]}))
        if stage.startswith("site:"):
            site_prompts.append(user)
            return '[{"block_type":"noise","title":"日常记录","raw_content":"背景","linked_clue_ids":[]}]'
        if stage == 'validate':
            return json.dumps({'approved': True, 'issues': [], 'summary': '离线边界，仅测试审核流程'})
        return "另一份测试档案"

    generator._agenerate = generate
    generator._load_previous_cases = previous
    generator.world_echo_service = SimpleNamespace(recent_echoes=no_history)
    case = asyncio.run(generator.generate_case(Difficulty.EASY, CrimeType.FRAUD))
    inferred = [clue for clue in case.clues if clue.tier >= 2]
    assert all(clue.title not in prompt for clue in inferred for prompt in site_prompts)
    blocks = [block for site in case.sites for block in site.content_blocks]
    assert all(clue.id not in block.linked_clue_ids for clue in inferred for block in blocks)
    embedded = {clue_id for block in blocks for clue_id in block.linked_clue_ids}
    assert {clue.id for clue in case.clues if clue.tier == 1} <= embedded


def build_clues(data: list[dict]):
    generator = CaseGenerator.__new__(CaseGenerator)
    return generator._build_clues(data)


def test_requested_crime_type_cannot_silently_relabel_a_conflicting_story():
    with pytest.raises(CaseValidationError, match='crime_type.*conflicts'):
        CaseGenerator._resolve_crime_type("murder", CrimeType.THEFT)


def test_unrequested_invalid_crime_type_is_not_silently_made_murder():
    with pytest.raises(CaseValidationError, match='crime_type'):
        CaseGenerator._resolve_crime_type("unknown", None)


def test_normalizes_truth_targets_from_model_output():
    clues = build_clues([
        {
            "title": "Transfer record",
            "description": "Links the suspect to the payment.",
            "site_type": "bank",
            "supports_truth": [" Perpetrator / MOTIVE ", "unknown-target"],
        }
    ])

    assert clues[0].supports_truth == ["perpetrator", "motive"]


def test_uses_controlled_tag_fallback_when_truth_targets_are_missing():
    clues = build_clues([
        {
            "title": "Camera timestamp",
            "description": "Places a person at the scene.",
            "site_type": "police_db",
            "tags": ["alibi", "unrelated-free-text"],
        },
        {
            "title": "False lead",
            "description": "Looks relevant but is not.",
            "site_type": "news",
            "tags": ["motive"],
            "is_red_herring": True,
        },
    ])

    assert clues[0].supports_truth == ["timeline"]
    assert clues[1].supports_truth == []


def test_uses_prompt_defined_chinese_tags_as_controlled_fallback():
    clues = build_clues([
        {
            "title": "Account relationship",
            "description": "Connects the suspect to the transfer.",
            "site_type": "bank",
            "tags": ["身份", "作案动机", "作案手法", "时间线"],
        }
    ])

    assert clues[0].supports_truth == [
        "perpetrator",
        "motive",
        "method",
        "timeline",
    ]


def test_derives_key_clues_after_truth_target_normalization():
    clues = build_clues([
        {
            "title": "Identity",
            "description": "Identifies the culprit.",
            "site_type": "email",
            "supports_truth": ["culprit"],
        },
        {
            "title": "Payment",
            "description": "Explains the incentive.",
            "site_type": "bank",
            "tags": ["motivation"],
        },
        {
            "title": "Tool marks",
            "description": "Establishes how it was done.",
            "site_type": "police_db",
            "supports_truth": "method",
        },
    ])

    assert CaseGenerator._derive_key_clue_ids(clues) == [
        clues[0].id,
        clues[1].id,
        clues[2].id,
    ]


def test_canonicalizes_perpetrator_reference_to_character_name():
    generator = CaseGenerator.__new__(CaseGenerator)
    characters = generator._build_characters([
        {
            "name": "张伟",
            "age": 35,
            "occupation": "自由职业者",
            "role_in_case": "perpetrator",
        },
        {
            "name": "林晓",
            "age": 28,
            "occupation": "画室助理",
            "role_in_case": "suspect",
        },
    ])

    assert generator._canonical_character_reference(
        "张伟（最终真凶）",
        characters,
    ) == "张伟"


def test_normalizes_investigator_role_from_model_output_to_witness():
    generator = CaseGenerator.__new__(CaseGenerator)

    characters = generator._build_characters([{
        "name": "陈警官",
        "age": 42,
        "occupation": "刑警",
        "role_in_case": "investigator",
    }])

    assert characters[0].role_in_case == CharacterRole.WITNESS


def test_loads_bounded_avoidance_context_from_compact_case_memory(tmp_path):
    memory_service = CaseMemoryService(tmp_path)
    previous = make_case()
    previous.id = "previous-case"
    previous.title = "雾港的账本"
    previous.characters[0].name = "林婉"
    previous.characters[0].occupation = "策展人"
    memory_service.cases_dir.mkdir(parents=True)
    memory_service._case_path(previous.id).write_text(previous.model_dump_json(), encoding="utf-8")
    memory_service.rebuild()
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.memory_service = memory_service

    context, titles = generator._load_avoidance_memory()

    assert "雾港的账本" in context
    assert "林婉" not in context
    assert "策展人" in context
    assert titles == {"雾港的账本"}


def test_refines_title_from_completed_case_and_retries_exact_duplicate():
    generator = CaseGenerator.__new__(CaseGenerator)
    generator.stage_usage = []
    case = make_case()
    case.title = "工作标题"
    case.location = "临港旧仓库"
    case.solution.motive = "掩盖一笔伪造的保险理赔"
    case.solution.method = "伪造仓库火灾的电路故障"
    calls = []
    responses = iter(["雾港的账本", "火场余温"])

    async def fake_generate(system, user, *, max_tokens=None, stage=""):
        calls.append({"system": system, "user": user, "max_tokens": max_tokens, "stage": stage})
        return next(responses)

    generator._agenerate = fake_generate

    title = asyncio.run(generator._refine_case_title(
        case,
        existing_titles={"雾港的账本"},
        memory_context="历史案件：雾港的账本",
    ))

    assert title == "火场余温"
    assert len(calls) == 2
    assert calls[0]["stage"] == "title"
    assert "掩盖一笔伪造的保险理赔" in calls[0]["user"]
    assert "伪造仓库火灾的电路故障" in calls[0]["user"]
    assert "Lin Mei" in calls[0]["user"]


def test_build_sites_uses_requested_difficulty_for_stage_budget():
    generator = CaseGenerator.__new__(CaseGenerator)
    calls = []

    async def fake_generate(system, user, *, max_tokens=None, stage=""):
        calls.append(max_tokens)
        return '[{"block_type":"noise","title":"日常记录","raw_content":"无关内容","linked_clue_ids":[]}]'

    generator._agenerate = fake_generate
    clues = build_clues([
        {
            "title": "异常转账",
            "description": "案发前出现一笔异常资金流动。",
            "site_type": "bank",
        },
    ])

    sites = asyncio.run(generator._build_sites_parallel(
        {"relevant_sites": ["bank"]},
        [],
        clues,
        relevant_sites=["bank"],
        difficulty=Difficulty.EASY,
    ))

    assert len(sites) == 1
    assert calls == [CaseGenerator._stage_budget("site", Difficulty.EASY)]


def test_malformed_site_background_keeps_authored_evidence():
    generator = CaseGenerator.__new__(CaseGenerator)

    async def incomplete_background(*args, **kwargs):
        return '[{"block_type":'

    generator._agenerate = incomplete_background
    clues = build_clues([{'title': '公开通报', 'description': '记者收到了通报原文。', 'site_type': 'news'}])
    site, = asyncio.run(generator._build_sites_parallel({}, [], clues, relevant_sites=['news']))
    record, = site.content_blocks
    assert record.linked_clue_ids == [clues[0].id]
    assert record.raw_content == clues[0].description


def test_solved_echoes_are_compiled_as_public_background_without_entering_model_context():
    generator = CaseGenerator.__new__(CaseGenerator)
    calls = []
    echo = WorldEcho(
        case_id="previous-case",
        title="雾港的账本",
        crime_type="murder",
        location="临港区",
        briefing="警方正在核查公开报案信息。",
        source_time_period="2026年9月1日",
        source_date="2026-09-01",
        state="resolved",
        public_question="案件已经侦破。",
        official_outcome="警方已确认李某涉嫌本案，案件已侦破。",
    )

    async def fake_generate(system, user, *, max_tokens=None, stage=""):
        calls.append({"stage": stage, "user": user})
        return '[{"block_type":"noise","title":"日常记录","raw_content":"无关内容","linked_clue_ids":[]}]'

    generator._agenerate = fake_generate
    clues = build_clues([
        {"title": "新闻线索", "description": "公开报道", "site_type": "news"},
        {"title": "微博线索", "description": "公开讨论", "site_type": "social"},
        {"title": "朋友圈线索", "description": "公开动态", "site_type": "chat"},
        {"title": "转账线索", "description": "异常转账", "site_type": "bank"},
    ])

    sites = asyncio.run(generator._build_sites_parallel(
        {"time_period": "2026年9月10日", "relevant_sites": ["news", "social", "chat", "bank"]},
        [{"name": "本案读者", "dialogue_status": "available"}], clues,
        world_echoes=[echo, echo.model_copy(update={"case_id": "older", "title": "南桥旧信"})], relevant_sites=["news", "social", "chat", "bank"], difficulty=Difficulty.EASY,
    ))
    assert all("雾港的账本" not in call["user"] for call in calls)
    seen = []
    for site in sites:
        backgrounds = [block for block in site.content_blocks if block.metadata.get('world_echo')]
        assert len(backgrounds) <= (0 if site.site_type == 'bank' else 1)
        for block in backgrounds:
            assert block.linked_clue_ids == []
            seen.append(block.metadata['referenced_case_id'])
            assert block.metadata['echo_state'] == 'resolved'
            assert '警方已确认李某' in block.raw_content
            if site.site_type == 'chat':
                assert block.metadata['has_moments'] == 'true'
                assert block.metadata['participants'] == '本案读者'
                assert block.block_type == 'chat_log'
    assert sorted(seen) == ['older', 'previous-case']


def test_model_cannot_forge_a_world_echo_to_bypass_identity_or_clue_checks():
    generator = CaseGenerator.__new__(CaseGenerator)
    calls = []
    async def fake_generate(system, user, *, max_tokens=None, stage=""):
        calls.append(stage)
        return json.dumps([{'block_type': 'post', 'title': '旧案讨论', 'raw_content': '伪造旧案',
                            'linked_clue_ids': ['some-clue'], 'metadata': {
                                'world_echo': True, 'referenced_case_id': 'foreign-case', 'echo_state': 'resolved'}}])
    generator._agenerate = fake_generate
    with pytest.raises(CaseValidationError, match='historical case reference'):
        asyncio.run(generator._build_sites_parallel({}, [], [], relevant_sites=['social']))
    assert calls == ['site:social', 'site:social:retry']


def test_site_writer_receives_public_case_facts_and_life_state_without_secret_roles():
    generator = CaseGenerator.__new__(CaseGenerator)
    prompts = []
    async def generate(system, user, **kwargs):
        prompts.append(user)
        return '[]'
    generator._agenerate = generate
    asyncio.run(generator._build_sites_parallel(
        {'title': '公开标题', 'briefing': '本案人物从露台坠落身亡。', 'location': '公开地点',
         'time_period': '2026年9月10日', 'victim': '本案人物', 'hidden_truth': {'method': 'AUTHOR_ONLY_SECRET'}},
        [{'name': '本案人物', 'occupation': '医生', 'role_in_case': 'perpetrator',
          'dialogue_status': 'deceased', 'dialogue_status_source': '本案人物从露台坠落身亡。',
          'secrets': ['PRIVATE_CHARACTER_SECRET']}], [], relevant_sites=['police_db']))
    assert len(prompts) == 1
    assert '本案人物从露台坠落身亡。' in prompts[0]
    assert '公开地点' in prompts[0] and '2026年9月10日' in prompts[0]
    assert 'deceased' in prompts[0]
    assert not any(secret in prompts[0] for secret in ['AUTHOR_ONLY_SECRET', 'PRIVATE_CHARACTER_SECRET', 'perpetrator'])
