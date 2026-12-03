"""Investigation lifecycle API.

Submitting a theory is the only player-facing evaluation and case-closing
flow.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.investigation_agent import InvestigationAgent
from src.domain.player_visibility import player_clue, player_timeline, player_case_review
from src.domain.case_validator import CaseValidationError, validate_case
from src.domain.character_availability import contact_unavailable_reason
from src.domain.verdict import evaluate_verdict
from src.db.engine import get_db
from src.models.investigation import InvestigationPhase
from src.models.case import DeductionRelation
from src.models.schemas import (
    HintRequest,
    ParallelAnalysisResponse,
    SaveWorkspaceRequest,
    SubmitTheoryRequest,
)
from src.services.case_service import case_service
from src.services.investigation_service import investigation_service
class DeduceRequest(BaseModel):
    clue_ids: list[str] = []
    relation: DeductionRelation | None = None


class QuestioningRequest(BaseModel):
    clue_ids: list[str] = []

router = APIRouter(prefix="/api/investigations", tags=["investigations"])


async def _add_clue_or_conflict(db: AsyncSession, inv_id: str, clue_id: str):
    try:
        return await investigation_service.add_clue(db, inv_id, clue_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail='Investigation not found') from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail='Investigation already closed') from exc


def _deduction_evidence(case, chain, clue, discovered: set[str]) -> dict:
    return {
        'clue': player_clue(clue), 'insight': chain.insight, 'deduction_id': chain.id,
        'requires': chain.requires, 'relation': chain.relation,
        'remaining': sum(other.result_clue_id not in discovered for other in case.deductions),
        'total_chains': len(case.deductions), 'timeline': player_timeline(case, discovered),
    }


async def _get_open_investigation_or_404(db: AsyncSession, inv_id: str):
    try:
        return await investigation_service.require_open_investigation(db, inv_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail="Investigation already closed") from exc


@router.get("/{inv_id}")
async def get_investigation(inv_id: str, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    return inv.model_dump()


@router.get("")
async def list_investigations(db: AsyncSession = Depends(get_db)):
    return await investigation_service.list_investigations(db)


@router.put("/{inv_id}/workspace")
async def save_workspace(inv_id: str, req: SaveWorkspaceRequest,
                         db: AsyncSession = Depends(get_db)):
    await _get_open_investigation_or_404(db, inv_id)
    try:
        await investigation_service.save_workspace(
            db,
            inv_id,
            open_site_types=req.open_site_types,
            active_site_type=req.active_site_type,
            active_site_type_provided="active_site_type" in req.model_fields_set,
            board_clues=req.board_clues,
            board_connections=req.board_connections,
            reasoning_deadline=req.reasoning_deadline,
            elapsed_seconds=req.elapsed_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail='Investigation not found') from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail='Investigation already closed') from exc
    return {"success": True}


@router.post("/{inv_id}/clues")
async def discover_clue(inv_id: str, clue_id: str,
                        db: AsyncSession = Depends(get_db), analyze: bool = True):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    clue = next((clue for clue in case.clues if clue.id == clue_id), None)
    if not clue:
        raise HTTPException(status_code=404, detail="Clue not found")
    if clue.tier >= 2:
        raise HTTPException(status_code=409, detail="This clue must be unlocked through deduction")

    discovered_ids = await _add_clue_or_conflict(db, inv_id, clue_id)
    discovered_clues = [
        item for item in case.clues
        if item.id in discovered_ids and item.id != clue_id
    ]
    # Recording must not depend on an optional model call completing.
    analysis = (await InvestigationAgent().analyze_clue(case, clue, discovered_clues)
                if analyze else clue.analysis)
    await investigation_service.update_phase(db, inv_id, InvestigationPhase.EXPLORATION)
    return {
        "clue": player_clue(clue),
        "analysis": analysis,
        "discovered_count": len(discovered_ids),
        "total_clues": len(case.clues),
        "timeline": player_timeline(case, set(discovered_ids)),
    }


@router.post("/{inv_id}/theory")
async def submit_theory(inv_id: str, req: SubmitTheoryRequest,
                        db: AsyncSession = Depends(get_db)):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    if case.solution.verdict_claims:
        if req.suspect_id is None or req.claim_evidence is None:
            raise HTTPException(status_code=422, detail="本案需要选择人物，并为结案主张举证。")
        try:
            validate_case(case)
        except CaseValidationError as exc:
            raise HTTPException(status_code=409, detail="案卷结案规则暂不可用。") from exc
        try:
            theory = evaluate_verdict(case, req.content, req.suspect_id, req.claim_evidence,
                                      set(inv.discovered_clue_ids))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        case_solved = theory.case_solved is True
    else:
        if req.suspect_id is not None or req.claim_evidence is not None:
            raise HTTPException(status_code=409, detail="这份旧案使用文本评估，请提交推理叙述。")
        try:
            theory = await InvestigationAgent().evaluate_theory(
                case, req.content,
                [clue for clue in case.clues if clue.id in inv.discovered_clue_ids],
            )
        except (ValueError, OverflowError) as exc:
            raise HTTPException(502, "评分格式无效，请重新提交推理。") from exc
        case_solved = theory.score is not None and theory.score >= 7
        theory.case_solved = case_solved
        theory.verdict_mode = "model"
    try:
        await investigation_service.record_verdict(db, inv_id, theory, req.elapsed_seconds)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail="Investigation already closed") from exc
    return {
        **theory.model_dump(), "case_solved": case_solved,
        **({
            "timeline": player_timeline(case, set(), solved=True),
            "review": player_case_review(case, set(inv.discovered_clue_ids)),
        } if case_solved else {}),
    }


@router.post("/{inv_id}/hint")
async def request_hint(inv_id: str, req: HintRequest,
                       db: AsyncSession = Depends(get_db)):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    try:
        hint, count = await investigation_service.add_hint(db, inv_id, case, req.area)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"hint": hint, "hints_used": count}


@router.post("/{inv_id}/assist")
async def assist_player(inv_id: str, question: str = "",
                        db: AsyncSession = Depends(get_db)):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if not question.strip():
        return {"answer": "你想问什么？说清楚一点。"}
    answer = await InvestigationAgent().assist_player(case, inv.discovered_clue_ids, question.strip())
    return {"answer": answer}


@router.post("/{inv_id}/deduce")
async def deduce_clues(inv_id: str, req: DeduceRequest, db: AsyncSession = Depends(get_db)):
    """
    线索联想（孙美琪式）：把 2-3 条已发现的线索串联推理。

    命中案件的联想链时，解锁对应的高等级推理线索（加入已发现列表）。
    未命中返回提示，不消耗任何资源——鼓励玩家自由组合尝试。
    """
    progress = await _get_open_investigation_or_404(db, inv_id)

    case = await case_service.get_case(progress.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    submitted = set(req.clue_ids)
    discovered = set(progress.discovered_clue_ids)
    if not 2 <= len(req.clue_ids) <= 3 or len(submitted) != len(req.clue_ids):
        return {"hit": False, "message": "请选择两到三条不同的已发现线索展开联想。"}
    if not submitted <= discovered:
        return {"hit": False, "message": "请先记录所选线索，再展开联想。"}

    known_chain = None
    wrong_relation = False
    for chain in case.deductions:
        required = set(chain.requires)
        if required != submitted or len(required) != len(chain.requires):
            continue
        if req.relation is not None and chain.relation is not None and req.relation != chain.relation:
            wrong_relation = True
            continue
        result_clue = next((c for c in case.clues if c.id == chain.result_clue_id and c.tier >= 2), None)
        if not result_clue:
            continue
        if chain.result_clue_id in discovered:
            known_chain = (chain, result_clue)
        else:
            discovered_now = set(await _add_clue_or_conflict(db, inv_id, chain.result_clue_id))
            return {'hit': True, **_deduction_evidence(case, chain, result_clue, discovered_now)}

    if known_chain:
        chain, clue = known_chain
        return {"hit": False, "already_discovered": True, "deduction_id": chain.id,
                'deduction': _deduction_evidence(case, chain, clue, discovered),
                "message": "这个组合已有结论，可以回看已保存的推理链。"}
    if wrong_relation:
        return {"hit": False, "message": "这些记录尚不能支持你选择的关系。重新核对它们是在印证、冲突，还是解释原因。"}
    return {
        "hit": False,
        "message": "把这些线索放在一起暂时推不出新的东西，也许还缺少关键一环。",
    }

@router.post("/{inv_id}/questionings/{question_id}")
async def question_witness(inv_id: str, question_id: str, req: QuestioningRequest,
                           db: AsyncSession = Depends(get_db)):
    """Check authored testimony with 2-3 discovered clues; save its reward once."""
    progress = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(progress.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    question = next((q for q in case.questionings if q.id == question_id), None)
    if not question:
        raise HTTPException(status_code=404, detail="Questioning not found")
    speaker = next((p for p in case.characters if p.name == question.speaker), None)
    if speaker and (reason := contact_unavailable_reason(case, speaker)):
        raise HTTPException(status_code=409, detail=reason)
    submitted = set(req.clue_ids)
    if (not 2 <= len(req.clue_ids) <= 3 or len(submitted) != len(req.clue_ids)
            or not submitted <= set(progress.discovered_clue_ids)):
        return {"hit": False, "message": "请选择两到三条不同的已发现证据。"}
    if submitted != set(question.requires):
        return {"hit": False, "message": "这些记录尚不足以核对这段说法，再看看时间和现场记录。"}
    clue = next((c for c in case.clues if c.id == question.result_clue_id and c.tier >= 2), None)
    if not clue:
        raise HTTPException(status_code=409, detail="Questioning evidence is unavailable")
    discovered_ids = await _add_clue_or_conflict(db, inv_id, clue.id)
    return {"hit": True, "questioning_id": question.id,
            "response": question.response, "clue": player_clue(clue),
            "timeline": player_timeline(case, set(discovered_ids))}


@router.post("/{inv_id}/analyze-connections")
async def analyze_connections(inv_id: str, db: AsyncSession = Depends(get_db)):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return await InvestigationAgent().analyze_connections(case, inv.discovered_clue_ids)


@router.post("/{inv_id}/parallel-analysis", response_model=ParallelAnalysisResponse)
async def parallel_analysis(inv_id: str, db: AsyncSession = Depends(get_db)):
    inv = await _get_open_investigation_or_404(db, inv_id)
    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return await InvestigationAgent().parallel_investigation_briefing(
        case, inv.discovered_clue_ids
    )
