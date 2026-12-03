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
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.ext.asyncio import AsyncSession
from src.services.generation_diagnostics import public_failure_code

from src.seed_manifest import FIXED_CASE_IDS
from src.services.case_archive import CaseArchive, ArchiveBusy
from src.db.engine import get_db
from src.domain.player_visibility import player_case, player_character, player_image_generation
from src.services.case_service import case_service
from src.services.investigation_service import investigation_service
from src.agent.llm_client import UnsupportedChatModel
from src.agent.case_generator import CaseGenerator
from src.agent.case_generation_workflow import CaseGenerationWorkflow, GenerationStage
from src.models.case import Case, Difficulty
from src.models.schemas import GenerateCaseRequest, CaseListResponse, GenerationRunSummary
from src.services.generation_runs import build_generation_run_store, GenerationRunConflict
from src.services.image_jobs import image_jobs

router = APIRouter(prefix="/api/cases", tags=["cases"])
CaseId = Annotated[str, Path(pattern=r'^[A-Za-z0-9_-]{1,80}$')]


def build_case_generation_workflow() -> CaseGenerationWorkflow:
    from src.config import settings
    from src.services.generation_diagnostics import GenerationJournal
    return CaseGenerationWorkflow(
        generator=CaseGenerator(),
        publisher=case_service.save_case,
        journal=GenerationJournal(settings.data_dir / 'generation_runs'),
        run_store=build_generation_run_store(),
    )


async def queue_case_image_generation(case: Case) -> bool:
    """Queue optional image enrichment after a case has been published."""
    from src.agent.image_generator import generate_case_images, is_image_llm_enabled, is_pexels_enabled
    from src.config import get_image_llm_config, get_llm_config, get_pexels_config, settings as app_settings

    image_cfg = get_image_llm_config()
    stock_cfg = get_pexels_config()
    if not (is_pexels_enabled(stock_cfg) or is_image_llm_enabled(image_cfg)):
        return False
    key = str(case_service.archive.path(case.id).resolve())
    try:
        job = image_jobs.submit(key, lambda started: generate_case_images(
            case.model_dump(), image_cfg, app_settings.data_dir / 'images',
            stock_cfg=stock_cfg, judge_cfg=get_llm_config(), require_archive=True, on_started=started))
    except RuntimeError:
        raise HTTPException(status_code=503, detail='图片服务正在关闭，请稍后重试。') from None
    # Respond once progress is durable. The image provider continues in the
    # background; polling cannot see an old failed state and stop prematurely.
    await job.started.wait()
    if not job.ready:
        raise HTTPException(status_code=503, detail='图片任务未能保存，请检查本地数据目录。')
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
    return await _execute_generation(req, db)


@router.post('/generation-runs/{run_id}/resume')
async def resume_generation(run_id: str, db: AsyncSession = Depends(get_db)):
    store = build_generation_run_store()
    try:
        request = store.read(run_id)['request']
    except (GenerationRunConflict, FileNotFoundError):
        raise HTTPException(404, '找不到生成记录') from None
    return await _execute_generation(GenerateCaseRequest(**request, run_id=run_id), db, resume=True)


async def _execute_generation(req: GenerateCaseRequest, db: AsyncSession, *, resume: bool = False):
    try:
        workflow = build_case_generation_workflow()
        options = {"run_id": req.run_id, "resume": resume} if req.run_id else {}
        state = await workflow.run(difficulty=req.difficulty, crime_type=req.crime_type, db=db, **options)
    except UnsupportedChatModel as exc:
        raise HTTPException(422, str(exc)) from exc
    except GenerationRunConflict:
        raise HTTPException(status_code=409, detail='生成任务正在执行，或此记录无法用于本次操作。') from None
    except OSError:
        raise HTTPException(status_code=503, detail='无法保存生成运行记录，请检查本地数据目录。') from None
    if state.get("stage") != GenerationStage.COMPLETED or not state.get("case"):
        failure_code = public_failure_code(state)
        raise HTTPException(
            status_code=502,
            detail={
                "stage": str(state.get("failed_stage", GenerationStage.GENERATING)),
                "message": "案件生成未完成，请根据运行记录检查失败阶段。",
                **({'failure_code': failure_code} if failure_code else {}),
                **{key: state[key] for key in ['run_id', 'failed_step', 'usage'] if state.get(key) is not None},
            },
        )

    case = state["case"]

    # 图片生成在发布后异步运行，避免阻塞进入调查；进度写回案件 JSON。
    try:
        await queue_case_image_generation(case)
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
        "run_id": state.get('run_id'),
    }


@router.get('/generation-runs/{run_id}', response_model=GenerationRunSummary)
async def get_generation_run_status(run_id: str):
    """Read-only progress and cost summary. Author artifacts remain private."""
    try:
        store = build_generation_run_store()
        summary = store.summary(run_id)
        if summary['status'] == 'running':
            try:
                with CaseArchive(store.directory).try_lease(run_id):
                    pass
            except ArchiveBusy:
                summary['writer_active'] = True
        return summary
    except (GenerationRunConflict, FileNotFoundError):
        raise HTTPException(status_code=404, detail='Generation run not found') from None
    except (OSError, ValueError, KeyError):
        raise HTTPException(status_code=503, detail='Generation record unavailable') from None


@router.post("/{case_id}/images/retry")
async def retry_case_images(case_id: CaseId):
    """Retry only image targets still missing from an existing case archive."""
    case = await case_service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if not await queue_case_image_generation(case):
        raise HTTPException(status_code=409, detail="Image generation is not configured")
    latest = await case_service.get_case(case_id)
    if latest is None:
        raise HTTPException(status_code=404, detail='Case not found')
    return {"queued": True, "image_generation": player_image_generation(latest.image_generation)}


@router.get("/{case_id}")
async def get_case(case_id: CaseId, investigation_id: str | None = None,
                   db: AsyncSession = Depends(get_db)):
    """
    获取案件完整数据。

    重要安全措施：删除 solution 字段后再返回，
    防止玩家通过 API 直接查看答案。
    """
    case = await case_service.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    progress = None
    if investigation_id:
        progress = await investigation_service.get(db, investigation_id)
        if not progress or progress.case_id != case_id:
            raise HTTPException(status_code=404, detail="Investigation not found for this case")
    return player_case(case, progress)


@router.delete("/{case_id}")
async def delete_case(case_id: CaseId, db: AsyncSession = Depends(get_db)):
    """删除案件（JSON 文件 + 数据库记录）。教程案件不可删除。"""
    if case_id in ("tutorial_001", *FIXED_CASE_IDS):
        raise HTTPException(status_code=403, detail="内置案件不可删除")
    try:
        success = await case_service.delete_case(db, case_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    await image_jobs.cancel(str(case_service.archive.path(case_id).resolve()))
    if not success:
        raise HTTPException(status_code=404, detail="Case not found")
    return {"success": True}


@router.post("/{case_id}/investigate")
async def start_investigation(case_id: CaseId, db: AsyncSession = Depends(get_db)):
    """
    开始调查指定案件。

    创建一个新的 InvestigationProgress 记录，
    返回调查 ID 和案件的基本信息供前端初始化。
    """
    async with case_service.archive.lease(case_id):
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
                for key, value in player_character(c).items()
                if key in {"id", "name", "occupation", "role_in_case", "personality"}
            }
            for c in case.characters
        ],
        "time_period": case.time_period,
        "location": case.location,
    }
