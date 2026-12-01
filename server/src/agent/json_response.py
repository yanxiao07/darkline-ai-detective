"""Extract a complete JSON root without promoting one of its nested values."""
import json
import re


CLUE_REASONING_SECTIONS = ('deductions', 'questionings', 'timeline_sources', 'verdict_claims')


def read_completed_clue_array(text: str) -> list[dict] | None:
    """Read the first root field of a truncated response for a separate repair call."""
    prefix = re.match(r'[^\[\]{}`]{0,1000}?(?:```(?:(?i:json))?\s*)?\{\s*"clues"\s*:\s*', text)
    if not prefix:
        return None
    try:
        rows, end = json.JSONDecoder().raw_decode(text, prefix.end())
    except json.JSONDecodeError:
        return None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return None
    tail = text[end:].strip()
    if not tail:
        return rows
    if tail.startswith(','):
        next_member = tail[1:].lstrip()
        for key in CLUE_REASONING_SECTIONS:
            field = f'"{key}"'
            if field.startswith(next_member) or re.match(rf'^{field}\s*:', next_member):
                return rows
    return None


class ModelJSONError(ValueError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__('model_output_json:' + reason)


def repair_redundant_closers(text: str) -> str | None:
    """Remove at most two mismatched closers from an otherwise complete root.

    Never insert delimiters, recover truncated content or change string tokens.
    The caller still must validate the entire repaired object against its domain.
    """
    stack = []
    quoted = escaped = False
    removed = []
    for index, char in enumerate(text):
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            stack.append(']' if char == '[' else '}')
        elif char in ']}':
            if stack and stack[-1] == char:
                stack.pop()
            else:
                removed.append(index)
                if len(removed) > 2:
                    return None
    if not removed or stack or quoted:
        return None
    positions = set(removed)
    repaired = ''.join(char for index, char in enumerate(text) if index not in positions)
    try:
        value = json.loads(repaired)
    except json.JSONDecodeError:
        return None
    return repaired if isinstance(value, (dict, list)) else None


def parse_json_response(text: str) -> dict | list:
    text = text.strip()
    def container(value):
        if not isinstance(value, (dict, list)):
            raise ModelJSONError('unexpected_scalar')
        return value
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        pass
    else:
        return container(value)

    cursor = 0
    while match := re.search(r'[\[{]', text[cursor:]):
        start = cursor + match.start()
        stack = []
        quoted = escaped = False
        end = None
        for index in range(start, len(text)):
            char = text[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == '\\':
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char in '[{':
                stack.append(']' if char == '[' else '}')
            elif char in ']}':
                if not stack or stack.pop() != char:
                    raise ModelJSONError('invalid_json')
                if not stack:
                    end = index + 1
                    break
        if end is None:
            # A complete inner clues array is never a substitute for a missing
            # closing outer object or missing deductions/questionings sections.
            raise ModelJSONError('incomplete_json')
        try:
            value = json.loads(text[start:end])
        except json.JSONDecodeError:
            # Skip a balanced prose annotation as a whole, including its nested
            # brackets; never search inside a rejected candidate for fragments.
            cursor = end
            continue
        return container(value)
    raise ModelJSONError('invalid_json')
