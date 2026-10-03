"""
案件管理 API — 案件 CRUD + 生成
================================

提供以下端点：
- GET  /api/cases             列出所有案件
- POST /api/cases             生成新案件（调用 LangChain CaseGenerator）
- GET  /api/cases/{id}        获取案件详情（不含答案）
- DELETE /api/cases/{id}      删除案件
- POST /api/cases/{id}/investigate  开始调查该案件

注意：获取案件时会删除 solution 字段，防止玩家看到答案。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.engine import get_db
from src.domain.player_visibility import player_site
from src.services.case_service import case_service
from src.services.investigation_service import investigation_service
from src.agent.case_generator import CaseGenerator
from src.agent.case_generation_workflow import CaseGenerationWorkflow, GenerationStage
from src.models.case import Case, CharacterRole, Difficulty
from src.models.schemas import GenerateCaseRequest, CaseListResponse

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _player_clue_data(clue):
    data = clue.model_dump()
    data.pop("is_red_herring", None)
    return data


def _player_character_data(character):
    """Expose character facts without leaking the solution role."""
    data = character.model_dump()
    if data.get("role_in_case") == CharacterRole.PERPETRATOR.value:
        data["role_in_case"] = CharacterRole.SUSPECT.value
    return data


def build_case_generation_workflow() -> CaseGenerationWorkflow:
    return CaseGenerationWorkflow(
        generator=CaseGenerator(),
        publisher=case_service.save_case,
    )


def queue_case_image_generation(case: Case) -> bool:
    """Queue optional image enrichment after a case has been published."""
    from src.agent.image_generator import generate_case_images, is_image_llm_enabled, is_pexels_enabled
    from src.config import get_image_llm_config, get_llm_config, get_pexels_config, settings as app_settings
    import asyncio

    image_cfg = get_image_llm_config()
    stock_cfg = get_pexels_config()
    if not (is_pexels_enabled(stock_cfg) or is_image_llm_enabled(image_cfg)):
        return False
    asyncio.create_task(generate_case_images(
        case.model_dump(),
        image_cfg,
        app_settings.data_dir / "images",
        stock_cfg=stock_cfg,
        judge_cfg=get_llm_config(),
    ))
    return True


@router.get("", response_model=CaseListResponse)
async def list_cases(db: AsyncSession = Depends(get_db)):
    """列出所有已生成的案件，按生成时间倒序"""
    cases = await case_service.list_cases(db)
    return CaseListResponse(cases=cases)


@router.post("")
async def generate_case(req: GenerateCaseRequest, db: AsyncSession = Depends(get_db)):
    """
    生成新案件。

    调用 LangChain CaseGenerator 流水线：
    1. 生成案件骨架（标题、地点、简报、隐藏真相）
    2. 生成人物（6-8个角色、关系、秘密）
    3. 生成时间线（案发前后事件）
    4. 生成线索（分布在各个虚拟网站）
    5. 生成网站内容（嵌入线索的邮件/聊天/微博等）
    6. 验证审核

    返回案件 ID 和基本信息，前端重定向到调查页面。
    """
    workflow = build_case_generation_workflow()
    state = await workflow.run(
        difficulty=req.difficulty,
        crime_type=req.crime_type,
        db=db,
    )
    if state.get("stage") != GenerationStage.COMPLETED or not state.get("case"):
        raise HTTPException(
            status_code=502,
            detail={
                "stage": str(state.get("failed_stage", GenerationStage.GENERATING)),
                "message": state.get("error") or "Case generation failed",
            },
        )

    case = state["case"]

    # 图片生成在发布后异步运行，避免阻塞进入调查；进度写回案件 JSON。
    try:
        queue_case_image_generation(case)
    except Exception:
        pass

    return {
        "case_id": case.id,
        "title": case.title,
        "difficulty": case.difficulty.value,
        "crime_type": case.crime_type.value,
        "clue_count": len(case.clues),
        "character_count": len(case.characters),
        "briefing": case.briefing,
        "usage": case.generation_usage,
    }


@router.post("/{case_id}/images/retry")
async def retry_case_images(case_id: str):
    """Retry only image targets still missing from an existing case archive."""
    case = await case_service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if not queue_case_image_generation(case):
        raise HTTPException(status_code=409, detail="Image generation is not configured")
    return {"queued": True, "image_generation": case.image_generation}


@router.get("/{case_id}")
async def get_case(case_id: str, investigation_id: str | None = None,
                   db: AsyncSession = Depends(get_db)):
    """
    获取案件完整数据。

    重要安全措施：删除 solution 字段后再返回，
    防止玩家通过 API 直接查看答案。
    """
    case = await case_service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    discovered = set()
    if investigation_id:
        progress = await investigation_service.get(db, investigation_id)
        if not progress or progress.case_id != case_id:
            raise HTTPException(status_code=404, detail="Investigation not found for this case")
        discovered = set(progress.discovered_clue_ids)
    data = case.model_dump()
    del data["solution"]  # 隐藏答案
    data["total_clues"] = len(case.clues)
    data["deduction_count"] = len(case.deductions)
    data["clues"] = [clue for clue in data["clues"] if clue["tier"] < 2 or clue["id"] in discovered]
    data["deductions"] = [chain for chain in data["deductions"] if chain["result_clue_id"] in discovered]
    data["questionings"] = [{
        "id": item.id, "title": item.title, "speaker": item.speaker,
        "site_type": item.site_type, "statement": item.statement,
        "completed": item.result_clue_id in discovered,
        **({"response": item.response, "result_clue_id": item.result_clue_id}
           if item.result_clue_id in discovered else {}),
    } for item in case.questionings]
    data["sites"] = [player_site(case, site).model_dump() for site in case.sites]
    for character in data["characters"]:
        if character.get("role_in_case") == CharacterRole.PERPETRATOR.value:
            character["role_in_case"] = CharacterRole.SUSPECT.value
    for clue in data["clues"]:
        clue.pop("is_red_herring", None)
    return data


@router.delete("/{case_id}")
async def delete_case(case_id: str, db: AsyncSession = Depends(get_db)):
    """删除案件（JSON 文件 + 数据库记录）。教程案件不可删除。"""
    if case_id == "tutorial_001":
        raise HTTPException(status_code=403, detail="教程案件不可删除")
    success = await case_service.delete_case(db, case_id)
    if not success:
        raise HTTPException(status_code=404, detail="Case not found")
    return {"success": True}


@router.post("/{case_id}/investigate")
async def start_investigation(case_id: str, db: AsyncSession = Depends(get_db)):
    """
    开始调查指定案件。

    创建一个新的 InvestigationProgress 记录，
    返回调查 ID 和案件的基本信息供前端初始化。
    """
    case = await case_service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    inv = await investigation_service.create(db, case_id, case.title, len(case.clues))
    return {
        "investigation_id": inv.id,
        "case_id": case.id,
        "case_title": case.title,
        "briefing": case.briefing,
        "total_clues": len(case.clues),
        "characters": [
            {
                key: value
                for key, value in _player_character_data(c).items()
                if key in {"id", "name", "occupation", "role_in_case", "personality"}
            }
            for c in case.characters
        ],
        "time_period": case.time_period,
        "location": case.location,
    }
