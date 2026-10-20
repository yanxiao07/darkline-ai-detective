"""Keep newly authored identities separate from every existing case's cast."""
import re
import unicodedata
import random


def name_key(value: str) -> str:
    return ''.join(unicodedata.normalize('NFKC', value).split()).casefold()


def historical_name_issues(payload: object, reserved_names: list[str]) -> list[str]:
    reserved = {name_key(name) for name in reserved_names if name.strip()}
    issues = []

    def visit(value: object, path: str, field: str = '') -> None:
        if isinstance(value, str):
            normalized = name_key(value)
            repeated = sorted(old for old in reserved if old == normalized or len(old) > 1 and old in normalized)
            if repeated:
                issues.append(f'{path} reuses a historical character name: {", ".join(repeated)}')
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


def unused_character_names(reserved_names: list[str], *, count: int = 24) -> list[str]:
    """Offer ordinary unused names before story authoring, never rename a finished case."""
    surnames = '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦马苗方俞任袁柳唐罗胡高林徐郭董萧程邓梁宋孟杜贺陆江邱顾曾廖叶段丁姚崔钟谭卢汪戴田邵邢熊石侯白毛薛顾龙尹黎易常武乔贾龚庄文莫康严牛温汤'
    given_names = ('建平 志恒 惠敏 立诚 思宁 春兰 文斌 嘉禾 伟诚 晓彤 慧芳 继成 秋华 文昊 安然'
                   ' 静怡 海峰 国良 晓丹 宏伟 瑞芳 启航 佳宁 维成 雪松 翠芬 书成 佩兰 思源'
                   ' 志强 雅琴 长林 俊杰 美英 少华 启荣 慧玲 子恒 文娟 亦凡 海燕 宏宇 丽华').split()
    candidates = [surname + given for surname in dict.fromkeys(surnames) for given in given_names]
    random.SystemRandom().shuffle(candidates)
    selected = []
    for name in candidates:
        if not historical_name_issues({'name': name}, [*reserved_names, *selected]):
            selected.append(name)
            if len(selected) == count:
                return selected
    raise ValueError('Not enough unused character names for this story')
