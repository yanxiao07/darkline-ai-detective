"""Validate explicit generated provenance; never infer a source from tags or time proximity."""
from datetime import datetime

from src.models.case import Clue, TimelineEvent


def _virtual_minute(value: str) -> datetime | None:
    for style in ('%Y-%m-%d %H:%M', '%Y年%m月%d日 %H:%M'):
        try:
            return datetime.strptime(value, style)
        except ValueError:
            continue
    return None


def timeline_fact_issues(timeline: list[TimelineEvent], *, required: bool = False) -> list[str]:
    if not required and not any(event.fact for event in timeline):
        return []
    issues = []
    actual_times: dict[str, datetime] = {}
    for index, event in enumerate(timeline):
        path = f'timeline[{index}]'
        fact = event.fact
        if fact is None:
            issues.append(f'{path} requires a timeline fact')
            continue
        if not 6 <= len(event.description.strip()) <= 100 or event.description.strip() != event.description:
            issues.append(f'{path} requires a 6–100 character event statement')
        minute = _virtual_minute(event.timestamp)
        if minute is None:
            issues.append(f'{path} requires a valid local date and minute')
        if event.confirmed != (fact.kind in {'actual', 'device_display'}):
            issues.append(f'{path} confirmation conflicts with fact kind {fact.kind}')
        if fact.kind == 'actual' and minute is not None:
            previous = actual_times.setdefault(fact.occurrence, minute)
            if previous != minute:
                issues.append(f'{path} occurrence {fact.occurrence} has conflicting actual times: '
                              f'{previous:%Y-%m-%d %H:%M} and {minute:%Y-%m-%d %H:%M}')
    if not any(event.confirmed and event.fact for event in timeline):
        issues.append('generated timeline requires at least one confirmed event or device reading')
    return issues


def matches_timeline_fact(event: TimelineEvent, text: str) -> bool:
    return bool(event.timestamp.strip() and event.timestamp in text
                and (event.fact is None or (event.description and event.description in text)))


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
        elif not matches_timeline_fact(event, event.source_excerpt):
            detail = 'timestamp and event statement' if event.fact else 'timestamp'
            issues.append(f'{path} {detail} must appear verbatim in the source excerpt')
    return issues
