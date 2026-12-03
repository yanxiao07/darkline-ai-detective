"""Contact eligibility comes from public case facts, never model improvisation."""
import re

from src.models.case import Case, Character


def contact_status(case: Case, person: Character) -> str:
    return resolve_contact_status(case.briefing, person)


def resolve_contact_status(briefing: str, person: Character) -> str:
    # Classification and victimhood do not establish life or contact status.
    fact = public_contact_fact(briefing, person.name)
    return fact[0] if fact else person.dialogue_status or 'available'


def public_contact_fact(briefing: str, name: str) -> tuple[str, str] | None:
    """Conservative legacy compatibility for explicit named public statements.

    This is not a general story-understanding model. Do not use private truth,
    rumours, conditional death, another person's death, or death-related nouns.
    New blocked states additionally carry a literal source excerpt.
    """
    facts = []
    markers = re.compile(r'送医后不治(?:身亡)?|离世|去世|身亡|死亡|遇害|遇难|死于|失踪|失联|下落不明|被绑架|遭绑架|已获救|平安归来|恢复联系')
    uncertain = re.compile(r'如果|假如|一旦|可能|疑似|怀疑|传言|传闻|据说|尚未证实|未确认|并未|没有|未曾|濒临|险些')
    # A short medical outcome immediately after an injury can omit its subject.
    medical_outcome = re.compile(r'送医后不治(?:身亡)?|(?:经(?:送医)?抢救无效|因伤势过重)(?:死亡|身亡|去世)')
    named_injury_tail = re.compile(r'(?:被发现)?(?:坠落|摔落|跌落|倒下|受伤)(?:受伤|[在于至到][^砸撞发现目睹与和及同]{1,32})?')
    parts = re.split(r'([，,。！？!?；;\n])', briefing)
    for index in range(0, len(parts), 2):
        clause = parts[index]
        if name not in clause and index >= 2 and parts[index - 1] in {'，', ','}:
            previous = parts[index - 2]
            if (medical_outcome.fullmatch(clause.strip()) and not uncertain.search(previous)
                    and name in previous and named_injury_tail.fullmatch(previous.split(name, 1)[1].strip())):
                facts.append(('deceased', (previous + parts[index - 1] + clause).strip()))
        if name not in clause or uncertain.search(clause):
            continue
        tail = clause.split(name, 1)[1]
        match = markers.search(tail)
        if not match or match.start() > 40:
            continue
        gap = tail[:match.start()].replace('被发现', '').replace('被确认', '')
        if gap.startswith('的') or re.search(r'发现|得知|听说|目睹|担心|调查|举报|关于', gap):
            continue
        if re.match(r'(?:证明|报告|传闻|风险|原因|时间)', tail[match.end():]):
            continue
        marker = match.group()
        status = ('available' if marker in {'已获救', '平安归来', '恢复联系'} else
                  'missing' if marker in {'失踪', '失联', '下落不明', '被绑架', '遭绑架'} else 'deceased')
        facts.append((status, clause.strip()))
    return facts[-1] if facts else None


def character_state_issues(briefing: str, people: list[Character]) -> list[str]:
    issues = []
    for person in people:
        fact = public_contact_fact(briefing, person.name)
        if fact and person.dialogue_status and fact[0] != person.dialogue_status:
            issues.append(f'character {person.name} dialogue_status contradicts public briefing')
        if person.dialogue_status not in {None, 'available'}:
            excerpt = person.dialogue_status_source
            if not excerpt or excerpt not in briefing or person.name not in excerpt:
                issues.append(f'character {person.name} dialogue_status requires a literal named public source')
            elif person.dialogue_status in {'deceased', 'missing'}:
                source_fact = public_contact_fact(excerpt, person.name)
                if not source_fact or source_fact[0] != person.dialogue_status:
                    issues.append(f'character {person.name} source does not establish dialogue_status')
    return issues


def contact_unavailable_reason(case: Case, person: Character) -> str:
    return {'deceased': '对方已故，仅可查看历史资料。',
            'missing': '目前无法联系此人，请从已有资料继续调查。',
            'unavailable': '目前无法联系此人，仅可查看历史资料。'}.get(contact_status(case, person), '')
