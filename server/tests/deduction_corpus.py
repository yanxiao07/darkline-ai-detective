"""Variable author outputs through the real compiler; all model IO is offline."""
import json

from src.models.case import Difficulty
from tests.test_generation_recipe_gate import offline_generator, with_raw_bases


LONG_SOURCE_TITLE = '长标题来源' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' * 8
LONG_RESULT_TITLE = '跨来源判断' + 'ZYXWVUTSRQPONMLKJIHGFEDCBA9876543210' * 6


async def deduction_corpus_case(difficulty: Difficulty):
    generator, _, _ = offline_generator(difficulty)
    original = generator._agenerate

    async def varied(system, user, **kwargs):
        response = await original(system, user, **kwargs)
        if not kwargs.get('stage', '').startswith('clues'):
            return response
        payload = json.loads(response)
        rename = {payload['clues'][0]['title']: LONG_SOURCE_TITLE, '机会判断': LONG_RESULT_TITLE}
        for clue in payload['clues']:
            clue['title'] = rename.get(clue['title'], clue['title'])
        for rule in [*payload['deductions'], *payload['questionings']]:
            rule['requires'] = [rename.get(title, title) for title in rule['requires']]
            rule['result']['title'] = rename.get(rule['result']['title'], rule['result']['title'])
        for source in payload['timeline_sources']:
            source['source_title'] = rename.get(source['source_title'], source['source_title'])
        for claim in payload['verdict_claims']:
            claim['evidence_sets'] = [[rename.get(title, title) for title in evidence] for evidence in claim['evidence_sets']]
        first = next(rule for rule in payload['deductions'] if rule['result']['title'] == LONG_RESULT_TITLE)
        first['requires'].append(payload['clues'][5]['title'])
        first['relation'] = 'explains'
        payload = with_raw_bases(payload)
        # Preserve short authentic excerpts, while testing much longer readable
        # bodies. Quotes must still match these records after site compilation.
        payload['clues'][0]['description'] += '\n' + '长记录正文需要完整可读。' * 240 + '\n长记录末尾核对标记'
        return json.dumps(payload)

    generator._agenerate = varied
    case = await generator.generate_case(difficulty)
    case.id = f'test_deduction_{difficulty.value}'
    case.title = f'独立联想边界夹具 {difficulty.value}'
    return case
