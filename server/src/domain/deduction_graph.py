"""Dependency checks shared by raw recipe compilation and authored case validation."""
from collections import deque

from src.models.case import Deduction, Questioning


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
