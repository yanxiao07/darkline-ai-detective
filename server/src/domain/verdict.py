"""Deterministic verdicts from explicit authored rules and submitted evidence."""
from src.models.case import Case
from src.models.investigation import ClaimFeedback, Theory


def evaluate_verdict(case: Case, content: str, suspect_id: str,
                     evidence: dict[str, list[str]], discovered_ids: set[str]) -> Theory:
    claims = case.solution.verdict_claims
    person = next((person for person in case.characters if person.id == suspect_id), None)
    if person is None or not set(evidence) <= {claim.id for claim in claims}:
        raise ValueError("请选择案卷中的人物和主张。")
    known_ids = discovered_ids & {clue.id for clue in case.clues}
    for selected in evidence.values():
        if len(selected) > 3 or len(selected) != len(set(selected)) or not set(selected) <= known_ids:
            raise ValueError("每项主张最多选择三条不同的已记录证据。")
    feedback = [ClaimFeedback(
        id=claim.id, title=claim.title,
        satisfied=any(set(allowed) <= set(evidence.get(claim.id, [])) for allowed in claim.evidence_sets),
    ) for claim in claims]
    perpetrators = [candidate.id for candidate in case.characters
                    if case.solution.perpetrator in {candidate.id, candidate.name}]
    identity_correct = perpetrators == [person.id]
    solved = identity_correct and all(item.satisfied for item in feedback)
    if solved:
        for claim, item in zip(claims, feedback, strict=True):
            selected = set(evidence[claim.id])
            item.matched_sets = [group for group in claim.evidence_sets if set(group) <= selected]
    satisfied = sum(item.satisfied for item in feedback)
    # Incomplete evidence must not turn scores into a name-guessing oracle.
    score = 10 if solved else round(6 * satisfied / len(claims), 1)
    missing = "、".join(item.title for item in feedback if not item.satisfied)
    evaluation = ("人物判断与三类依据均已闭合。案件已结案，可查看完整时间线。" if solved else
                  "推理尚未闭合。" + (f"请补充：{missing}。" if missing else "")
                  + "请核对人物判断与证据是否能共同解释案情。")
    return Theory(content=content, score=score, ai_evaluation=evaluation,
                  case_solved=solved, verdict_mode="local", suspect_id=suspect_id,
                  claim_evidence=evidence, claim_feedback=feedback)
