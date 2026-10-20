"""Authored story contracts: identity, time, records and conservative conclusions."""
from tests.test_tutorial_case import load_tutorial


SERIAL = 'SG14-2023-0816'
ORDER = 'RC2403121720'


def records():
    case = load_tutorial()
    return case, {clue.id: clue for clue in case.clues}, {
        block.id: block for site in case.sites for block in site.content_blocks}


def test_stolen_device_and_resale_are_independently_identified_before_the_final_inference():
    case, clues, blocks = records()
    assert SERIAL in clues['tut_clue_05'].description
    assert SERIAL in blocks['tut_block_10'].raw_content
    assert SERIAL in clues['tut_clue_06'].description
    receipt = blocks['tut_block_11'].metadata.get('receipt_text', '')
    assert SERIAL in receipt and ORDER in receipt and '张伟' in receipt
    assert '验机' in receipt and '10000' in receipt
    assert ORDER in blocks['tut_block_11'].raw_content
    assert SERIAL in clues['tut_clue_09'].description  # The next inference keeps the identity fact.
    assert SERIAL in clues['tut_clue_10'].description


def test_recorded_money_is_a_traceable_payment_not_an_unexplained_cash_coincidence():
    _, clues, blocks = records()
    assert '现金存入' not in blocks['tut_block_11'].raw_content
    assert '平台结算' in blocks['tut_block_11'].raw_content
    assert '3月12日17:20' in clues['tut_clue_06'].description
    assert '3月13日09:18' in clues['tut_clue_06'].description


def test_exit_and_discovery_times_allow_the_same_device_to_be_resold_later():
    case, clues, blocks = records()
    assert '14:51' in clues['tut_clue_05'].description
    assert '14:51' in case.solution.full_explanation
    assert '14:40–14:50' in case.solution.method
    assert '去后厨时' not in case.solution.method
    assert '两点到四点' not in case.questionings[0].statement
    assert '14:47' in blocks['tut_block_10'].raw_content


def test_no_claim_of_backdoor_staging_or_data_destruction_without_evidence():
    case, clues, blocks = records()
    assert '旧痕' in blocks['tut_block_10'].raw_content
    assert '故意破坏后门' not in case.solution.method
    assert '销毁' not in case.solution.motive
    assert '不能' in clues['tut_clue_04'].analysis
    assert '离线不等于' in clues['tut_clue_09'].analysis


def test_each_verdict_route_connects_ownership_and_resale_without_requiring_a_confession():
    case, clues, _ = records()
    claims = {claim.id: claim for claim in case.solution.verdict_claims}
    assert ['tut_clue_10'] in claims['result'].evidence_sets
    assert {'tut_clue_09', 'tut_clue_06'} <= set(case.deductions[1].requires)
    assert SERIAL in clues['tut_clue_09'].description and SERIAL in clues['tut_clue_06'].description
    assert ['tut_clue_06', 'tut_clue_12'] in claims['result'].evidence_sets
    assert SERIAL in clues['tut_clue_12'].description
