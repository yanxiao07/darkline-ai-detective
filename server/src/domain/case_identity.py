"""Keep newly authored identities separate from every existing case's cast."""
import re
import unicodedata


def name_key(value: str) -> str:
    return ''.join(unicodedata.normalize('NFKC', value).split()).casefold()


def historical_name_issues(payload: object, reserved_names: list[str]) -> list[str]:
    reserved = {name_key(name) for name in reserved_names if name.strip()}
    issues = []

    def visit(value: object, path: str, field: str = '') -> None:
        if isinstance(value, str):
            normalized = name_key(value)
            if any(old == normalized or len(old) > 1 and old in normalized for old in reserved):
                issues.append(f'{path} reuses a historical character name')
            elif field in {'name', 'victim', 'perpetrator', 'reporter', 'author', 'sender', 'recipient'}:
                # Avoid superficial one-character renames such as 苏婉清 → 苏婉晴.
                if re.fullmatch(r'[\u4e00-\u9fff]{3}', normalized) and any(
                    re.fullmatch(r'[\u4e00-\u9fff]{3}', old) and normalized[:2] == old[:2] for old in reserved
                ):
                    issues.append(f'{path} is too similar to a historical character name')
        elif isinstance(value, dict):
            if value.get('referenced_case_id') or str(value.get('world_echo', '')).lower() == 'true':
                issues.append(f'{path} contains an unauthorized historical case reference')
            for key, item in value.items():
                visit(item, f'{path}.{key}', str(key))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, f'{path}[{index}]', field)

    visit(payload, 'draft')
    return issues[:12]
