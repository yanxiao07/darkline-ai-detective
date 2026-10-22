"""Separate only explicit, whole-line media controls from readable record text."""
from copy import deepcopy
import json
import re


_BOOLEAN_FIELDS = {'has_image', 'has_photo'}
_TEXT_FIELDS = {'image_description', 'image_descriptions', 'image_prompt', 'negative_prompt'}
_ASSIGNMENT = re.compile(
    r'^\s*(has_image|has_photo|image_description|image_descriptions|image_prompt|negative_prompt)\s*[:=]\s*(.*?)\s*$'
)


def separate_media_fields(text: str, metadata: dict | None = None, *, strict: bool = True) -> tuple[str, dict]:
    """Never interpret inline mentions, quoted dialogue or arbitrary keys as controls.

    New authoring rejects conflicting/incomplete controls. Historical player views
    redact recognized private lines without changing the stored source document.
    """
    if not isinstance(text, str) or (metadata is not None and not isinstance(metadata, dict)):
        raise ValueError('media_fields: source text and metadata have invalid types')
    result = deepcopy(metadata or {})
    readable = []
    separated = False
    for line in text.splitlines(keepends=True):
        match = _ASSIGNMENT.fullmatch(line.rstrip('\r\n'))
        if not match:
            readable.append(line)
            continue
        key, value = match.groups()
        if value.startswith('"'):
            try:
                decoded = json.loads(value)
                if isinstance(decoded, str):
                    value = decoded
            except ValueError:
                if strict:
                    raise ValueError(f'media_fields: invalid quoted {key}') from None
        if key in _BOOLEAN_FIELDS:
            if value.lower() not in {'true', 'false'}:
                if strict:
                    raise ValueError(f'media_fields: invalid boolean {key}')
                readable.append(line)
                continue
            value = value.lower()
        elif key in _TEXT_FIELDS and not value.strip() and strict:
            raise ValueError(f'media_fields: empty {key}')
        existing = result.get(key)
        normalized = str(existing).lower() if isinstance(existing, bool) else existing
        if strict and key in result and normalized != value:
            raise ValueError(f'media_fields: conflicting {key}')
        result.setdefault(key, value)
        separated = True
    body = ''.join(readable)
    if strict and separated and not body.strip():
        raise ValueError('media_fields: missing readable source body')
    return body, result


def readable_media_text(text: str) -> str:
    """A non-mutating compatibility projection for already stored player records."""
    return separate_media_fields(text, strict=False)[0]
