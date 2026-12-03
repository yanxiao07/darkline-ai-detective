"""Player-facing projections; author-only facts never cross this boundary."""
from copy import deepcopy
import re
from src.models.case import Case, Character, CharacterRole, Clue, Deduction, SimulatedSite, SiteContentBlock
from src.models.investigation import InvestigationPhase, InvestigationProgress
from src.domain.character_availability import contact_unavailable_reason
from src.domain.media_fields import readable_media_text, separate_media_fields


INTERNAL_CLUE_TAGS = {
    "red_herring", "red-herring", "red herring", "redherring", "红鲱鱼", "误导",
    "perpetrator", "culprit", "key_clue", "真凶",
}

PRIVATE_IMAGE_FIELDS = {'image_description', 'image_descriptions', 'image_prompt', 'prompt', 'negative_prompt'}


def player_image_generation(job: dict) -> dict:
    public = {key: deepcopy(value) for key, value in job.items()
                if key in {'status', 'total', 'completed', 'failed', 'usage', 'revision'}}
    if 'tasks' in job:
        public['tasks'] = [{key: deepcopy(value) for key, value in task.items()
                           if key in {'id', 'kind', 'status', 'attempts', 'error', 'source', 'usage', 'duration_ms'}}
                          for task in job['tasks']]
    return public


def player_clue(clue: Clue, *, discovered: bool = True) -> dict:
    """Keep source facts readable before recording, withhold analysis and author annotations."""
    data = clue.model_dump(include={
        "id", "site_type", "site_url_path", "content_type", "title", "description",
        "difficulty_to_find", "tier",
    })
    return {
        **data,
        "description": readable_media_text(clue.description),
        "analysis": clue.analysis if discovered else "",
        "tags": [tag for tag in clue.tags if tag.strip().lower() not in INTERNAL_CLUE_TAGS],
        "discovered": discovered,
        "connects_to_clue_ids": [],
        "prerequisite_clue_ids": [],
    }


def player_character(character: Character) -> dict:
    data = character.model_dump(include={
        "id", "name", "age", "occupation", "role_in_case", "personality", "portrait_url",
    })
    if character.role_in_case == CharacterRole.PERPETRATOR:
        data["role_in_case"] = CharacterRole.SUSPECT.value
    return data


def player_deduction(chain: Deduction) -> dict:
    return chain.model_dump(include={'id', 'requires', 'result_clue_id', 'insight', 'relation'})


def player_timeline(case: Case, discovered_ids: set[str], *, solved: bool = False) -> list[dict]:
    """Only a discovered source can establish an investigation-time fact."""
    visible = []
    for event in case.timeline:
        if not solved and not (event.confirmed and event.source_clue_id in discovered_ids):
            continue
        data = event.model_dump(include={'id', 'timestamp', 'description', 'confirmed', 'source_clue_id'})
        if event.fact:
            data['time_kind'] = event.fact.kind
        if not solved and event.source_excerpt is not None:
            data['description'] = event.source_excerpt
        visible.append(data)
    return visible


# Keep the authored explanations tied to excerpts shared by original and upgraded saves.
_BUILT_IN_REFUTATIONS = {
    "short_001": (
        "出库账号能否证明林岚交接了相机？",
        "出库终端慢十分钟。把单据的18:10换算成标准时间18:20后，交接发生在林岚离馆之后。账号仍显示她的名字，只能说明终端当时使用了她的账号。",
        (
            ("short_clue_02", "标准时间18:30，终端显示18:20"),
            ("short_clue_03", "设备时间18:10，操作账号“林岚”"),
            ("short_clue_04", "林岚18:16从正门离馆，当晚未再进入"),
        ),
    ),
    "tutorial_001": (
        "张伟卖掉的可能是另一台电脑吗？",
        "现场登记与平台验机凭据都给出序列号SG14-2023-0816。平台记录的是实机验机编号，并登记张伟为实名卖家，因此这笔交易指向报失的那台电脑。",
        (
            ("tut_clue_05", "序列号SG14-2023-0816"),
            ("tut_clue_06", "订单：RC2403121720；实名卖家：张伟。"),
            ("tut_clue_06", "序列号来自实机核验，不只是卖家自行填写的商品描述。"),
        ),
    ),
}


def player_case_review(case: Case, discovered: set[str]) -> dict:
    """Project the sources already recorded by a successfully closed investigation."""
    clues = {clue.id: clue for clue in case.clues if clue.id in discovered}
    testimony = [
        {"result_clue_id": item.result_clue_id, "speaker": item.speaker, "requires": item.requires}
        for item in case.questionings
        if item.result_clue_id in clues and set(item.requires) <= clues.keys()
    ]
    refutations = []
    authored = _BUILT_IN_REFUTATIONS.get(case.id)
    if authored:
        hypothesis, explanation, citations = authored
        if all(clue_id in clues and excerpt in readable_media_text(clues[clue_id].description)
               for clue_id, excerpt in citations):
            refutations.append({
                "hypothesis": hypothesis,
                "explanation": explanation,
                "sources": [{"clue_id": clue_id, "excerpt": excerpt} for clue_id, excerpt in citations],
            })
    return {"testimony": testimony, "refutations": refutations}


def player_case(case: Case, progress: InvestigationProgress | None = None) -> dict:
    """Project preview, active/unlocked and successfully archived investigation states."""
    discovered = set(progress.discovered_clue_ids) if progress else set()
    solved = bool(progress and progress.phase == InvestigationPhase.CASE_CLOSED and (
        progress.outcome.solved if progress.outcome else
        any(theory.case_solved if theory.case_solved is not None else
            theory.score is not None and theory.score >= 7 for theory in progress.theories)
    ))
    data = case.model_dump(include={
        "id", "title", "crime_type", "difficulty", "location", "time_period", "briefing",
        "victim", "generated_at", "status", "is_tutorial", "scene_images", "generation_usage",
        "image_generation",
    })
    return {
        **data,
        'scene_images': [{key: deepcopy(value) for key, value in image.items()
                          if key in {'url', 'caption', 'source'}} for image in case.scene_images],
        'image_generation': player_image_generation(case.image_generation),
        "total_clues": len(case.clues),
        "deduction_count": len(case.deductions),
        "has_character_dialogue": bool(case.characters),
        "has_chat_testimony": bool(case.questionings),
        "verdict": {
            "mode": "local" if case.solution.verdict_claims else "model",
            "claims": [{"id": claim.id, "title": claim.title} for claim in case.solution.verdict_claims],
        },
        "characters": [{**player_character(character),
                        "can_chat": not bool(contact_unavailable_reason(case, character)),
                        "chat_unavailable_reason": contact_unavailable_reason(case, character)}
                       for character in case.characters],
        "timeline": player_timeline(case, discovered, solved=solved),
        **({"review": player_case_review(case, discovered)} if solved else {}),
        "clues": [player_clue(clue, discovered=clue.id in discovered)
                  for clue in case.clues if clue.tier < 2 or clue.id in discovered],
        "deductions": [player_deduction(chain)
                       for chain in case.deductions if chain.result_clue_id in discovered
                       and set(chain.requires) <= discovered],
        "questionings": [{
            "id": item.id, "title": item.title, "speaker": item.speaker,
            "site_type": item.site_type, "statement": item.statement,
            "completed": item.result_clue_id in discovered,
            **({"response": item.response, "result_clue_id": item.result_clue_id}
               if item.result_clue_id in discovered else {}),
        } for item in case.questionings if item.result_clue_id in discovered],
        "sites": [site.model_dump() for site in player_sites(case)],
    }


def player_sites(case: Case) -> list[SimulatedSite]:
    sites = [player_site(case, site) for site in case.sites]
    if case.characters and not any(site.site_type == 'chat' for site in sites):
        sites.append(SimulatedSite(id=f'contacts-{case.id}', site_type='chat', name='微信', url_base='https://wx.qq.com/'))
    return sites


def player_site(case: Case, site: SimulatedSite) -> SimulatedSite:
    inferred_ids = {clue.id for clue in case.clues if clue.tier >= 2}
    hidden = [block for block in site.content_blocks if inferred_ids.intersection(block.linked_clue_ids)]
    blocks = [block for block in site.content_blocks if not inferred_ids.intersection(block.linked_clue_ids)]
    visible_ids = {clue_id for block in blocks for clue_id in block.linked_clue_ids}
    removed_ids = {clue_id for block in hidden for clue_id in block.linked_clue_ids}
    # Older generators sometimes combined a base record with its inferred result.
    # Preserve the base fact as an explicit archive record, never the inferred prose.
    for clue in case.clues:
        if clue.tier < 2 and clue.site_type == site.site_type and clue.id in removed_ids - visible_ids:
            blocks.append(SiteContentBlock(
                id=f"legacy-source-{clue.id}", block_type="noise", title=clue.title,
                raw_content=clue.description, linked_clue_ids=[clue.id],
                metadata={"source": "旧案卷基础记录", "archived": "true"},
            ))
    public_blocks = []
    for block in blocks:
        raw_content, metadata = separate_media_fields(block.raw_content, block.metadata, strict=False)
        descriptions = metadata.get('image_descriptions')
        if metadata.get('image_description') or descriptions or metadata.get('image_url'):
            metadata.setdefault('has_image', 'true')
        if isinstance(descriptions, str):
            metadata['image_count'] = str(min(9, len([item for item in re.split(r'\|\||\n', descriptions) if item.strip()])))
        for field in PRIVATE_IMAGE_FIELDS:
            metadata.pop(field, None)
        public_blocks.append(block.model_copy(deep=True, update={'metadata': metadata, 'raw_content': raw_content}))
    return site.model_copy(update={"content_blocks": public_blocks})
