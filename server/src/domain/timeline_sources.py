"""Validate explicit generated provenance; never infer a source from tags or time proximity."""
from src.models.case import Clue, TimelineEvent


def timeline_source_issues(timeline: list[TimelineEvent], clues: list[Clue]) -> list[str]:
    by_id = {clue.id: clue for clue in clues}
    issues = []
    if not any(event.source_clue_id for event in timeline):
        issues.append('generated timeline requires at least one explicit source')
    for index, event in enumerate(timeline):
        path = f'timeline[{index}]'
        if not event.source_clue_id:
            if event.source_excerpt is not None:
                issues.append(f'{path} has an excerpt without a source')
            continue
        source = by_id.get(event.source_clue_id)
        if source is None:
            issues.append(f'{path} references an unknown source clue')
            continue
        if source.tier >= 2:
            issues.append(f'{path} source must be a base record, not an inferred result')
        if not event.confirmed:
            issues.append(f'{path} source facts must be confirmed')
        if not event.source_excerpt or event.source_excerpt not in source.description:
            issues.append(f'{path} excerpt must appear verbatim in source description')
        elif not event.timestamp.strip() or event.timestamp not in event.source_excerpt:
            issues.append(f'{path} timestamp must appear verbatim in the source excerpt')
    return issues
