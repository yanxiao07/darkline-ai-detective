"""Merge only media deltas into a current archive; never replay its source facts."""
from copy import deepcopy

from src.domain.image_brief import case_image_context


class ImageArchiveChanged(RuntimeError):
    """The archive was deleted or a newer image job owns its progress."""


def _key(row: dict):
    return row.get('id') or row.get('name')


def _set_asset(current: dict, before: dict, desired: dict, key: str, *, source: bool = False):
    value = desired.get(key)
    if not value or value == before.get(key):
        return
    if current.get(key) and current.get(key) not in (before.get(key), value):
        return  # A newer completed asset wins over a delayed callback.
    current[key] = deepcopy(value)
    if source and desired.get('image_source'):
        current['image_source'] = deepcopy(desired['image_source'])


def _block_frame(block: dict):
    meta = block.get('metadata') or {}
    fallback = f"{block.get('title') or '内容配图'}：{str(block.get('raw_content') or '')[:220]}"
    return (block.get('title'), block.get('raw_content'), meta.get('image_description') or fallback,
            meta.get('image_descriptions'))


def merge_image_fields(current: dict, before: dict, desired: dict) -> set[str]:
    """Mutate current media fields and report generated targets whose source changed."""
    rejected = set()
    context_changed = case_image_context(current) != case_image_context(before)
    people = {_key(row): row for row in current.get('characters') or []}
    old_people = {_key(row): row for row in before.get('characters') or []}
    portrait_facts = ('name', 'age', 'occupation', 'personality', 'avatar_prompt')
    for person in desired.get('characters') or []:
        old, target = old_people.get(_key(person)), people.get(_key(person))
        if old is None or not person.get('portrait_url') or person['portrait_url'] == old.get('portrait_url'):
            continue
        if target is not None and target.get('portrait_url') == person['portrait_url']:
            continue  # Already accepted by an earlier callback in this same job.
        if context_changed or target is None or any(target.get(key) != old.get(key) for key in portrait_facts):
            rejected.add('character_' + str(old.get('name', '')))
        else:
            _set_asset(target, old, person, 'portrait_url')

    def blocks(case):
        return {(site.get('id') or site.get('site_type'), block.get('id', index)): (site, block)
                for site in case.get('sites') or [] for index, block in enumerate(site.get('content_blocks') or [])}
    old_blocks, targets = blocks(before), blocks(current)
    for key, (site, block) in blocks(desired).items():
        if key not in old_blocks:
            continue
        old = old_blocks[key][1]
        wanted = block.get('metadata') or {}
        if not wanted.get('image_url') or wanted['image_url'] == (old.get('metadata') or {}).get('image_url'):
            continue
        target = targets.get(key)
        if target is not None and (target[1].get('metadata') or {}).get('image_url') == wanted['image_url']:
            continue
        if context_changed or target is None or _block_frame(target[1]) != _block_frame(old):
            rejected.add(f"{site.get('site_type')}_{key[1]}")
            continue
        meta = target[1].setdefault('metadata', {})
        _set_asset(meta, old.get('metadata') or {}, wanted, 'image_url', source=True)
        if not meta.get('image_description') and wanted.get('image_description'):
            meta['image_description'] = wanted['image_description']

    old_scenes = before.get('scene_images') or []
    scenes = current.setdefault('scene_images', [])
    for index, scene in enumerate(desired.get('scene_images') or []):
        old = old_scenes[index] if index < len(old_scenes) else {}
        if not scene.get('url') or scene.get('url') == old.get('url'):
            continue
        if index < len(scenes) and scenes[index].get('url') == scene['url']:
            continue
        facts = ('briefing', 'scene_image_prompt')
        if context_changed or any(current.get(key) != before.get(key) for key in facts):
            rejected.add('scene_main')
            continue
        if index < len(scenes):
            target = scenes[index]
            previous_url = target.get('url')
            _set_asset(target, old, scene, 'url')
            if target.get('url') == scene['url'] and previous_url != scene['url']:
                for field in ('source', 'caption'):
                    if field in scene and target.get(field) == old.get(field):
                        target[field] = deepcopy(scene[field])
        elif not any(item.get('url') for item in scenes):
            scenes.append(deepcopy(scene))
    return rejected
