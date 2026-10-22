"""Extract a complete JSON root without promoting one of its nested values."""
import json
import re


class ModelJSONError(ValueError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__('model_output_json:' + reason)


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
