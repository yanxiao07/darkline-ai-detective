"""Dependency checks shared by raw recipe compilation and authored case validation."""
from collections import deque
from collections.abc import Sequence

from src.models.case import Clue, Deduction, Difficulty, Questioning


def blocked_by_cycles(chains: list[Deduction | Questioning]) -> list[str]:
    """Return nodes in, or downstream of, a cycle without recursive traversal."""
    outgoing: dict[str, set[str]] = {}
    incoming: dict[str, set[str]] = {}
    for chain in chains:
        incoming.setdefault(chain.result_clue_id, set()).update(chain.requires)
        for required in chain.requires:
            incoming.setdefault(required, set())
            outgoing.setdefault(required, set()).add(chain.result_clue_id)
    ready = deque(node for node, inputs in incoming.items() if not inputs)
    while ready:
        node = ready.popleft()
        for result in outgoing.get(node, ()):
            incoming[result].discard(node)
            if not incoming[result]:
                ready.append(result)
    return sorted(node for node, inputs in incoming.items() if inputs)


def deduction_budget_issues(clues: list[Clue], chains: list[Deduction], difficulty: Difficulty,
                           *, questionings: Sequence[Questioning] = ()) -> list[str]:
    """Check actual earliest unlock rounds, rather than trusting tier labels."""
    minimum = {Difficulty.EASY: 1, Difficulty.MEDIUM: 2, Difficulty.HARD: 3}[difficulty]
    issues = []
    if len(chains) < minimum:
        issues.append(f"difficulty {difficulty.value} requires at least {minimum} deduction recipes, got {len(chains)}")
    unlocks = [*chains, *questionings]
    depths = {clue.id: 0 for clue in clues if clue.tier < 2}
    while True:
        updated = dict(depths)
        for chain in unlocks:
            if chain.requires and all(required in depths for required in chain.requires):
                depth = 1 + max(depths[required] for required in chain.requires)
                updated[chain.result_clue_id] = min(updated.get(chain.result_clue_id, depth), depth)
        if updated == depths:
            break
        depths = updated
    # A two-round core must depend on a judgment, not merely another mislabeled core.
    through_judgment = {clue.id for clue in clues if clue.tier == 2}
    while True:
        updated = through_judgment | {chain.result_clue_id for chain in unlocks if set(chain.requires) & through_judgment}
        if updated == through_judgment:
            break
        through_judgment = updated
    if difficulty == Difficulty.EASY:
        if not any(depths.get(clue.id, 0) >= 1 for clue in clues if clue.tier >= 2):
            issues.append("difficulty easy requires a reachable one-round deduction result")
    elif not any(depths.get(clue.id, 0) >= 2 and clue.id in through_judgment for clue in clues if clue.tier >= 3):
        issues.append(f"difficulty {difficulty.value} requires a reachable two-round judgment-to-core deduction path")
    return issues
