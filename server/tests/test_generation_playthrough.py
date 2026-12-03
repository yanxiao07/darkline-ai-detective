"""Exercise the real publish, site, investigation and verdict API with an offline model."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


def checked(response):
    assert response.is_success, (response.request.url.path, response.status_code, response.text)
    return response.json()


def play_case(client, case):
    case_url = f'/api/cases/{case.id}'
    assert case.id in {row['id'] for row in checked(client.get('/api/cases'))['cases']}
    inv = checked(client.post(case_url + '/investigate'))['investigation_id']
    url = f'/api/investigations/{inv}'
    public = checked(client.get(case_url, params={'investigation_id': inv}))
    assert 'solution' not in public and 'review' not in public
    visible = set()
    for site in case.sites:
        payload = checked(client.get(f'/api/sites/{inv}/{site.site_type.value}'))
        for block in payload['content_blocks']:
            visible.update(block['linked_clue_ids'])
    assert visible == {clue.id for clue in case.clues if clue.tier < 2}
    known = set(visible)
    for clue_id in visible:
        checked(client.post(url + '/clues', params={'clue_id': clue_id, 'analyze': 'false'}))
    rules = [(rule, '/deduce') for rule in case.deductions]
    rules.extend((rule, f'/questionings/{rule.id}') for rule in case.questionings)
    while True:
        ready = next(((rule, path) for rule, path in rules
                      if rule.result_clue_id not in known and set(rule.requires) <= known), None)
        if ready is None:
            break
        rule, path = ready
        reply = checked(client.post(url + path, json={'clue_ids': rule.requires}))
        assert reply['hit']
        known.add(rule.result_clue_id)
    assert known == {clue.id for clue in case.clues}
    suspect = next(person.id for person in case.characters if person.name == case.solution.perpetrator)
    verdict = checked(client.post(url + '/theory', json={
        'content': '核对原始记录与证词',
        'suspect_id': suspect,
        'claim_evidence': {claim.id: claim.evidence_sets[0] for claim in case.solution.verdict_claims},
    }))
    assert verdict['case_solved'] and verdict['timeline'] and verdict['review']['testimony']
    assert checked(client.get(url))['outcome']['solved']
    restored = checked(client.get(case_url, params={'investigation_id': inv}))
    assert restored['review'] == verdict['review']
    return len(known), len(rules)


def run_fixture(difficulty):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from src.config import settings
    from src.main import app
    from src.models.case import Case, Difficulty
    from src.routes import cases
    from tests.test_generation_recipe_gate import offline_generator

    generator, _, _ = offline_generator(Difficulty(difficulty))
    cases.CaseGenerator = lambda: generator
    run_id = uuid4().hex
    with TestClient(app) as client:
        case_id = checked(client.post('/api/cases', json={'run_id': run_id, 'difficulty': difficulty}))['case_id']
        run = checked(client.get(f'/api/cases/generation-runs/{run_id}'))
        assert run['status'] == 'completed'
        assert run['completed_stages'] == list(generator.AUTHORING_STAGES)
        case = Case.model_validate_json((settings.cases_dir / f'{case_id}.json').read_bytes())
        play_case(client, case)


@pytest.mark.parametrize('difficulty', ['easy', 'medium', 'hard'])
def test_complete_generated_case_lifecycle(difficulty, tmp_path):
    result = subprocess.run(
        [sys.executable, '-m', 'tests.test_generation_playthrough', difficulty],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, 'DARKLINE_DATA_DIR': str(tmp_path)},
        capture_output=True, text=True, encoding='utf8', errors='replace', timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr


if __name__ == '__main__':
    run_fixture(sys.argv[1])
