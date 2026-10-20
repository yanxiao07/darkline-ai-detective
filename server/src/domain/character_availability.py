"""Contact eligibility comes from public case facts, never model improvisation."""
import re

from src.models.case import Case, Character


def contact_status(case: Case, person: Character) -> str:
    victim_name = re.split(r'[（(，,：:\s]', case.victim.strip(), maxsplit=1)[0]
    victim = person.role_in_case == 'victim' or person.name == victim_name
    if victim and case.crime_type == 'murder':
        return 'deceased'
    if person.dialogue_status:
        return person.dialogue_status
    if victim and case.crime_type in {'missing_person', 'kidnapping'}:
        return 'missing'
    if victim and case.crime_type in {'accident', 'arson'} and any(
            word in case.briefing for word in ['死亡', '遇难', '身亡', '遇害']):
        return 'deceased'
    return 'available'


def contact_unavailable_reason(case: Case, person: Character) -> str:
    return {'deceased': '对方已故，仅可查看历史资料。',
            'missing': '目前无法联系此人，请从已有资料继续调查。',
            'unavailable': '目前无法联系此人，仅可查看历史资料。'}.get(contact_status(case, person), '')
