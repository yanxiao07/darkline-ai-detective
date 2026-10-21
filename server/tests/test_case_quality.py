from copy import deepcopy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import pytest

from src.services.case_quality import evaluate_case_bytes
from tests.test_case_validator import make_case


def readable_case():
    case = make_case()
    case.sites[0].content_blocks[0].raw_content = '\n'.join(clue.description for clue in case.clues)
    return case.model_dump()


def evaluate(data, profile='legacy'):
    return evaluate_case_bytes(json.dumps(data).encode(), profile=profile)


def test_good_structure_is_repeatable_but_never_certifies_story_quality():
    data = readable_case()
    original = deepcopy(data)
    first = evaluate(data)
    assert first == evaluate(data)
    assert data == original
    assert first['deterministic_passed'] is True
    assert first['semantic_review'] == 'required'
    assert first['quality_approved'] is False
    assert first['coverage']['missing_source_ids'] == []


def test_local_closure_is_distinguished_from_model_evaluation_and_can_be_required():
    data = readable_case()
    report = evaluate(data)
    assert report['closure']['mode'] == 'model'
    assert not report['closure']['deterministic_ready']
    strict = evaluate_case_bytes(json.dumps(data).encode(), profile='legacy', require_local_verdict=True)
    assert not strict['deterministic_passed']
    assert strict['checks']['closure']['issues'] == ['local_verdict_required']


def test_closure_coverage_tracks_actual_readable_sources_and_alternative_sets():
    from tests.test_hanjiang_candidate import CANDIDATE
    data = json.loads(CANDIDATE.read_bytes())
    complete = evaluate(data, 'generated')
    assert complete['closure']['deterministic_ready']
    # Without the medical record, both the direct and inferred result paths fail.
    police = next(site for site in data['sites'] if site['site_type'] == 'police_db')
    police['content_blocks'] = [b for b in police['content_blocks'] if 'hj_c07' not in b['linked_clue_ids']]
    broken = evaluate(data, 'generated')
    assert not broken['closure']['deterministic_ready']
    result = next(claim for claim in broken['closure']['claims'] if claim['id'] == 'result')
    assert result['reachable_evidence_sets'] == []
    assert result['unreachable_evidence_sets'] == [['hj_c06', 'hj_c07'], ['hj_c14']]
    assert 'unreachable_verdict_claim:result' in broken['checks']['closure']['issues']


def test_duplicate_or_incomplete_claims_never_report_offline_closure_ready():
    from tests.test_hanjiang_candidate import CANDIDATE
    data = json.loads(CANDIDATE.read_bytes())
    data['solution']['verdict_claims'] = data['solution']['verdict_claims'][:1] * 2
    report = evaluate(data)
    assert not report['closure']['deterministic_ready']
    assert report['closure']['missing_categories'] == ['opportunity', 'result']


def test_cli_explicitly_requires_local_closure_without_modifying_case(tmp_path):
    path = tmp_path / 'legacy.json'
    payload = json.dumps(readable_case()).encode()
    path.write_bytes(payload)
    result = subprocess.run([sys.executable, '-m', 'src.cli.case_quality', '--profile', 'legacy',
                             '--require-local-verdict', str(path)],
                            cwd=Path(__file__).parents[1], capture_output=True, timeout=15)
    assert result.returncode == 1
    assert json.loads(result.stdout)['cases'][0]['closure']['mode'] == 'model'
    assert path.read_bytes() == payload


def test_missing_actual_record_blocks_downstream_even_when_validator_assumes_base_available():
    data = readable_case()
    data['clues'].append({**data['clues'][0], 'id': 'result', 'tier': 2})
    data['deductions'] = [{'id': 'chain', 'requires': ['clue-1', 'clue-2'], 'result_clue_id': 'result'}]
    data['sites'][0]['content_blocks'][0]['linked_clue_ids'].remove('clue-2')
    report = evaluate(data)
    assert report['deterministic_passed'] is False
    assert report['coverage']['missing_source_ids'] == ['clue-2']
    assert report['coverage']['unreachable_result_ids'] == ['result']
    assert report['coverage']['blocked_chain_ids'] == ['chain']


def test_different_source_text_is_distinguished_from_a_missing_source():
    data = readable_case()
    data['sites'][0]['content_blocks'][0]['raw_content'] = 'A different record.'
    report = evaluate(data)
    assert report['coverage']['missing_source_ids'] == []
    assert 'clue-1' in report['coverage']['divergent_source_ids']
    # Authored legacy clues may summarize a longer original record. Literal
    # inequality is a review lead, not proof of a contradictory story.
    assert report['deterministic_passed'] is True
    assert report['review_notes']
    strict = evaluate(data, 'generated')
    assert not strict['checks']['sources']['passed']


def test_strict_profile_does_not_silently_downgrade_to_legacy_rules():
    data = readable_case()
    assert evaluate(data)['deterministic_passed']
    strict = evaluate(data, 'generated')
    assert not strict['deterministic_passed']
    assert strict['checks']['structure']['issues']


def test_malformed_model_data_returns_locations_without_echoing_values():
    payload = b'{"characters":"SECRET_PROVIDER_RESPONSE"}'
    report = evaluate_case_bytes(payload, profile='legacy')
    assert not report['deterministic_passed']
    assert report['input_sha256'] == hashlib.sha256(payload).hexdigest()
    assert 'SECRET_PROVIDER_RESPONSE' not in json.dumps(report)
    assert report['checks']['schema']['issues']


def test_cli_needs_no_model_credentials_and_never_overwrites_input(tmp_path):
    path = tmp_path / 'case.json'
    payload = json.dumps(readable_case()).encode()
    path.write_bytes(payload)
    args = [sys.executable, '-m', 'src.cli.case_quality', '--profile', 'legacy', str(path)]
    cwd = Path(__file__).resolve().parents[1]
    result = subprocess.run(args, cwd=cwd, capture_output=True, timeout=15, check=True)
    report = json.loads(result.stdout)
    assert report['summary'] == {'cases': 1, 'deterministic_passed': 1, 'semantic_review_required': 1}
    failed = subprocess.run([*args, '--output', str(path)], cwd=cwd, capture_output=True, timeout=15)
    assert failed.returncode == 2
    assert path.read_bytes() == payload


@pytest.mark.parametrize('path', ['data/cases/tutorial_001.json', 'seed/cases/short_001.json'])
def test_fixed_authored_positive_cases_do_not_fail_for_summarized_clue_text(path):
    report = evaluate_case_bytes((Path(__file__).resolve().parents[1] / path).read_bytes(), profile='legacy')
    assert report['deterministic_passed']
    assert report['quality_approved'] is False


@pytest.mark.parametrize('invalid_id', [None, '', '  '])
def test_missing_stable_ids_are_not_randomly_created_during_evaluation(invalid_id):
    data = readable_case()
    if invalid_id is None:
        del data['clues'][0]['id']
    else:
        data['clues'][0]['id'] = invalid_id
    report = evaluate(data)
    assert report == evaluate(data)
    assert not report['deterministic_passed']
    assert report['checks']['schema']['issues'] == [{'path': ['clues', 0, 'id'], 'type': 'missing_stable_id'}]


@pytest.mark.parametrize('mutation', ['missing_reference', 'cycle', 'wrong_site'])
def test_controlled_bad_cases_are_caught_by_distinct_checks(mutation):
    data = readable_case()
    if mutation == 'wrong_site':
        data['clues'][0]['site_type'] = 'bank'
    else:
        data['clues'].append({**data['clues'][0], 'id': 'result', 'tier': 2})
        required = ['clue-1', 'missing' if mutation == 'missing_reference' else 'result']
        data['deductions'] = [{'id': 'bad-chain', 'requires': required, 'result_clue_id': 'result'}]
    report = evaluate(data)
    assert not report['deterministic_passed']
    assert not report['checks']['structure']['passed']
    if mutation == 'wrong_site':
        assert report['coverage']['missing_source_ids'] == ['clue-1']
    else:
        assert report['coverage']['blocked_chain_ids'] == ['bad-chain']


@pytest.mark.parametrize('difficulty', ['easy', 'medium', 'hard'])
def test_current_generated_positive_corpus_and_time_source_counterexample(difficulty):
    from src.domain.source_records import compile_source_blocks
    from src.models.case import Difficulty
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case(Difficulty(difficulty))
    case.sites[0].content_blocks = compile_source_blocks(case.clues)
    report = evaluate(case.model_dump(), 'generated')
    assert report['deterministic_passed']
    assert report['coverage']['unlock_rounds'][-1] == ['testimony'] or difficulty != 'easy'
    case.timeline[0].source_excerpt = 'A timestamp absent from the original record.'
    invalid = evaluate(case.model_dump(), 'generated')
    assert not invalid['deterministic_passed']
    assert any('source' in item for item in invalid['checks']['structure']['issues'])


def test_unavailable_live_speaker_cannot_be_counted_as_a_reachable_testimony():
    from src.domain.source_records import compile_source_blocks
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.sites[0].content_blocks = compile_source_blocks(case.clues)
    case.characters[0].dialogue_status = 'missing'
    report = evaluate(case.model_dump())
    assert report['coverage']['blocked_chain_ids'] == ['question']
    assert report['coverage']['unreachable_result_ids'] == ['testimony']


def test_empty_clue_body_cannot_pass_by_matching_the_empty_substring_in_an_old_block():
    from src.domain.source_records import compile_source_blocks
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.sites[0].content_blocks = compile_source_blocks(case.clues)
    case.clues[1].description = '  '
    report = evaluate(case.model_dump(), 'generated')
    assert not report['deterministic_passed']
    assert not report['checks']['structure']['passed']
    assert any('nonempty title and description' in issue for issue in report['checks']['structure']['issues'])


def test_evaluation_reports_missing_basis_coverage_separately_from_story_approval():
    from src.domain.source_records import compile_source_blocks
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.sites[0].content_blocks = compile_source_blocks(case.clues)
    report = evaluate(case.model_dump(), 'generated')
    assert report['evaluator_version'] == '3'
    assert report['evidence']['missing_rule_ids'] == []
    assert report['checks']['evidence_basis']['passed']
    case.deductions[0].evidence_basis = None
    strict = evaluate(case.model_dump(), 'generated')
    assert strict['evidence']['missing_rule_ids'] == ['first']
    assert not strict['checks']['evidence_basis']['passed']
    assert not strict['quality_approved']
    legacy = evaluate(case.model_dump(), 'legacy')
    assert legacy['checks']['evidence_basis']['passed']
    assert legacy['evidence']['missing_rule_ids'] == ['first']


def test_legacy_summary_quotes_are_explicitly_distinguished_from_readable_source_quotes():
    from tests.test_deduction_validation import make_generated_case
    case = make_generated_case()
    case.sites[0].content_blocks[0].raw_content = '这是另一段资料，不含任何被引用的原文。'
    legacy = evaluate(case.model_dump(), 'legacy')
    assert legacy['evidence']['source_unverified_rule_ids'] == ['first', 'question']
    assert any('unverified_evidence_source' in note for note in legacy['review_notes'])
    strict = evaluate(case.model_dump(), 'generated')
    assert not strict['checks']['evidence_basis']['passed']
