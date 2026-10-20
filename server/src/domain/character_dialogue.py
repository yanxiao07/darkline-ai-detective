"""Author-controlled knowledge and evidence gates, independent of model output."""
import unicodedata
import re

from src.models.case import Case, Character, Questioning


def _legacy_topic_matches(rule: Questioning, text: str) -> bool:
    """Conservative compatibility using the old public claim, never its answer.

    An evidence pair alone cannot unlock anything; require a topic overlap and
    an actual question/challenge. New authoring uses explicit synonym groups.
    """
    intent = any(term in text for term in ['?', '？', '为什么', '怎么', '是否', '解释', '矛盾', '核实', '核对', '哪', '说清'])
    generic = {'这个', '那个', '的是', '我在', '一直', '没有', '自己', '不是', '什么', '你们', '我们', '那天', '记录', '说法', '核对'}
    phrases = re.findall(r'[\u4e00-\u9fff]{2,}', rule.title + rule.statement)
    terms = {phrase[i:i+2] for phrase in phrases for i in range(len(phrase)-1)} - generic
    return intent and any(term in text for term in terms)


def triggered_testimony(case: Case, person: Character, message: str,
                        attachments: list[str], discovered: set[str]) -> Questioning | None:
    submitted = set(attachments)
    if len(submitted) != len(attachments) or not submitted <= discovered:
        return None
    text = unicodedata.normalize('NFKC', message).casefold()
    for rule in case.questionings:
        if (rule.speaker == person.name
                and submitted == set(rule.requires)
                and (all(any(term.casefold() in text for term in group) for group in rule.dialogue_trigger_terms)
                     if rule.dialogue_trigger_terms else _legacy_topic_matches(rule, text))):
            return rule
    return None


def dialogue_context(case: Case, person: Character, discovered: list[str],
                     attachments: list[str], history: list[dict]) -> dict:
    known = set(discovered)
    return {
        'person': {'name': person.name, 'occupation': person.occupation,
                   'personality': person.personality,
                   'allowed_facts': list(dict.fromkeys([
                       *person.dialogue_facts, *(q.statement for q in case.questionings if q.speaker == person.name),
                   ]))},
        'setting': {'location': case.location, 'time_period': case.time_period},
        'opened_testimony': [q.response for q in case.questionings
                             if q.speaker == person.name and q.result_clue_id in known],
        # Attachments are reported records, not automatically first-hand knowledge.
        'attached_records': [{'title': c.title, 'text': c.description}
                             for c in case.clues if c.id in attachments and c.id in known],
        'history': history[-12:],
    }
