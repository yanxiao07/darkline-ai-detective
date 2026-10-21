import hashlib
import json

import pytest

from src.services.author_revisions import apply_revision, value_hash
from tests.test_case_quality import readable_case


def source_and_plan():
    data = readable_case()
    payload = json.dumps(data).encode()
    plan = {'source_case_id': data['id'], 'source_sha256': hashlib.sha256(payload).hexdigest(),
            'revision_id': 'author-case-1-r1', 'review_items': [{'id': 'proof-gap', 'status': 'open'}],
            'edits': [{'path': ['clues', {'id': 'clue-1'}, 'analysis'],
                       'before_sha256': value_hash(''), 'value': 'The record warrants further verification.',
                       'reason': 'Remove unsupported certainty.'}]}
    return payload, plan


def test_edits_create_an_independent_unpublished_draft_and_keep_open_review_items():
    payload, plan = source_and_plan()
    copy, report = apply_revision(payload, plan)
    assert copy['id'] == 'author-case-1-r1'
    assert copy['status'] == 'draft'
    assert copy['clues'][0]['analysis'] == plan['edits'][0]['value']
    assert json.loads(payload)['clues'][0]['analysis'] == ''
    assert report['review_items'] == [{'id': 'proof-gap', 'status': 'open'}]
    assert not report['quality_approved']


@pytest.mark.parametrize('change', ['source_hash', 'field_hash', 'missing_id', 'same_identity'])
def test_changed_sources_or_bad_patch_preconditions_fail_without_partial_results(change):
    payload, plan = source_and_plan()
    if change == 'source_hash': plan['source_sha256'] = '0' * 64
    if change == 'field_hash': plan['edits'][0]['before_sha256'] = '0' * 64
    if change == 'missing_id': plan['edits'][0]['path'][1]['id'] = 'absent'
    if change == 'same_identity': plan['revision_id'] = plan['source_case_id']
    before = payload
    with pytest.raises(ValueError): apply_revision(payload, plan)
    assert payload == before


def test_old_mixed_source_block_cannot_leave_its_inferred_result_in_draft_source():
    payload, plan = source_and_plan()
    data = json.loads(payload)
    data['clues'].append({**data['clues'][0], 'id': 'result', 'tier': 2})
    data['deductions'] = [{'id': 'chain', 'requires': ['clue-1', 'clue-2'], 'result_clue_id': 'result'}]
    data['sites'][0]['content_blocks'][0]['linked_clue_ids'].append('result')
    data['sites'][0]['content_blocks'][0]['raw_content'] = 'PRIVATE_INFERRED_CONCLUSION'
    payload = json.dumps(data).encode()
    plan['source_sha256'] = hashlib.sha256(payload).hexdigest()
    copy, report = apply_revision(payload, plan)
    assert 'PRIVATE_INFERRED_CONCLUSION' not in json.dumps(copy['sites'])
    assert report['evaluation']['coverage']['missing_source_ids'] == []
    assert report['evaluation']['checks']['structure']['passed']


def test_author_command_materializes_private_copies_and_refuses_replays_or_source_changes(tmp_path, monkeypatch):
    from src.cli import author_revisions as command
    sources = tmp_path / 'cases'
    sources.mkdir()
    payload, plan = source_and_plan()
    source = sources / 'case-1.json'
    source.write_bytes(payload)
    manifest = tmp_path / 'reviewed.json'
    manifest.write_text(json.dumps({'schema_version': 1, 'revisions': [plan]}))
    private = tmp_path / 'private'
    monkeypatch.setattr(command, 'AUTHOR_ROOT', private)
    output = private / 'r1'
    args = ['--manifest', str(manifest), '--source-dir', str(sources), '--output-dir', str(output)]
    assert command.main(args) == 0
    draft = json.loads((output / 'cases' / 'author-case-1-r1.json').read_bytes())
    assert draft['status'] == 'draft'
    report = json.loads((output / 'revision-report.json').read_bytes())['revisions'][0]
    saved = (output / 'cases' / 'author-case-1-r1.json').read_bytes()
    assert report['evaluation']['input_sha256'] == hashlib.sha256(saved).hexdigest()
    assert source.read_bytes() == payload
    assert command.main(args) == 2  # No overwrite of an already edited draft.
    changed = payload + b' '
    source.write_bytes(changed)
    args[-1] = str(private / 'r2')
    assert command.main(args) == 2
    assert not (private / 'r2').exists()
    assert source.read_bytes() == changed


def test_author_command_rejects_outputs_in_player_or_public_directories(tmp_path, monkeypatch):
    from src.cli import author_revisions as command
    payload, plan = source_and_plan()
    (tmp_path / 'case-1.json').write_bytes(payload)
    manifest = tmp_path / 'reviewed.json'
    manifest.write_text(json.dumps({'schema_version': 1, 'revisions': [plan]}))
    monkeypatch.setattr(command, 'AUTHOR_ROOT', tmp_path / 'private')
    assert command.main(['--manifest', str(manifest), '--source-dir', str(tmp_path),
                         '--output-dir', str(tmp_path / 'public')]) == 2
    assert not (tmp_path / 'public').exists()
