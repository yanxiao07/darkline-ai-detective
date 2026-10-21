"""Apply reviewed field edits to independent author drafts, never player archives."""
from copy import deepcopy
import hashlib
import json
import re

from src.domain.source_records import compile_source_blocks
from src.models.case import Case
from src.services.case_quality import evaluate_case_bytes


def value_hash(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def serialize_draft(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')


def _select(value, part):
    if isinstance(part, str) and isinstance(value, dict) and part in value:
        return value[part]
    if isinstance(part, dict) and set(part) == {'id'} and isinstance(value, list):
        found = [row for row in value if isinstance(row, dict) and row.get('id') == part['id']]
        if len(found) == 1:
            return found[0]
    raise ValueError('Revision target missing or ambiguous')


def apply_revision(payload: bytes, plan: dict) -> tuple[dict, dict]:
    if hashlib.sha256(payload).hexdigest() != plan['source_sha256']:
        raise ValueError('Revision source changed')
    data = json.loads(payload)
    if data['id'] != plan['source_case_id'] or plan['revision_id'] == data['id'] or not re.fullmatch(
            r'[A-Za-z0-9_-]{1,80}', plan['revision_id']):
        raise ValueError('Revision requires an independent valid identity')
    copy = deepcopy(data)
    changes = []
    for edit in plan['edits']:
        path = edit['path']
        if not path or not isinstance(path[-1], str):
            raise ValueError('Invalid revision field path')
        target = copy
        for part in path[:-1]:
            target = _select(target, part)
        before = _select(target, path[-1])
        if value_hash(before) != edit['before_sha256']:
            raise ValueError('Revision field changed')
        target[path[-1]] = deepcopy(edit['value'])
        changes.append({'path': path, 'before_sha256': edit['before_sha256'],
                        'after_sha256': value_hash(edit['value']), 'reason': edit['reason']})

    # Legacy archives embedded inferred prose in source pages. Remove the whole
    # block, then restore any affected base records from the authored clue body.
    case = Case.model_validate(copy)
    inferred = {clue.id for clue in case.clues if clue.tier >= 2}
    removed = []
    for site in copy.get('sites', []):
        blocks = site['content_blocks']
        hidden = [block for block in blocks if inferred.intersection(block['linked_clue_ids'])]
        site['content_blocks'] = [block for block in blocks if block not in hidden]
        removed.extend(block['id'] for block in hidden)
        affected = {key for block in hidden for key in block['linked_clue_ids']} - inferred
        visible = {key for block in site['content_blocks'] for key in block['linked_clue_ids']}
        missing = [clue for clue in case.clues if clue.site_type == site['site_type'] and clue.id in affected - visible]
        for block in compile_source_blocks(missing, character_names=[person.name for person in case.characters]):
            block.id = 'author-source-' + value_hash(block.linked_clue_ids)[:12]
            site['content_blocks'].append(block.model_dump())
    copy.update(id=plan['revision_id'], status='draft')
    evaluation = evaluate_case_bytes(serialize_draft(copy), profile='legacy')
    return copy, {'source_case_id': data['id'], 'source_sha256': plan['source_sha256'],
                  'revision_id': plan['revision_id'], 'changes': changes,
                  'removed_inferred_source_blocks': sorted(removed), 'evaluation': evaluation,
                  'review_items': deepcopy(plan['review_items']), 'quality_approved': False}
