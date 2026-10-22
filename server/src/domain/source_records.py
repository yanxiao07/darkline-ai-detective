"""Compile authored source facts without a second model rewriting their contents."""
from collections.abc import Sequence
import re

from src.models.case import Clue, SiteContentBlock, SiteType
from src.domain.media_fields import separate_media_fields


def compile_source_blocks(clues: list[Clue], *, character_names: Sequence[str] = ()) -> list[SiteContentBlock]:
    blocks = []
    chats = {}
    source_fields = {'sender', 'recipient', 'timestamp', 'has_attachment', 'account_owner', 'participants',
        'start_date', 'last_time', 'has_moments', 'sender_0', 'has_image', 'has_photo', 'image_description',
        'image_descriptions', 'likes', 'likers', 'comments_count', 'comments', 'mutual_friends_visible',
        'location', 'author', 'reposts', 'verified', 'author_bio', 'reporter', 'source', 'image_credit',
        'case_number', 'officer', 'department', 'status', 'classification', 'account_name', 'account_number',
        'receipt_text', 'receipt_title', 'has_transaction', 'transaction_amount', 'transaction_direction',
        'transaction_note', 'transaction_time', 'unread', 'has_stickers'}
    types = {SiteType.EMAIL: 'email_detail', SiteType.CHAT: 'chat_log', SiteType.SOCIAL: 'post',
             SiteType.NEWS: 'article', SiteType.POLICE_DB: 'evidence_log', SiteType.BANK: 'transaction'}
    for clue in clues:
        if clue.tier >= 2:
            continue
        body, source_metadata = separate_media_fields(clue.description, clue.source_metadata)
        metadata = {key: str(value).lower() if isinstance(value, bool) else str(value)
                    for key, value in source_metadata.items() if key in source_fields}
        for field in ('timestamp', 'start_date', 'last_time', 'transaction_time'):
            if field in metadata and (not metadata[field].strip() or metadata[field] not in body):
                metadata.pop(field)
        stamp = re.search(r'\d{4}[-年]\d{1,2}[-月]\d{1,2}日?\s+\d{1,2}:\d{2}', body)
        if stamp:
            metadata.setdefault('timestamp', stamp.group())
        block_type = types.get(clue.site_type, 'record')
        if clue.site_type == SiteType.POLICE_DB and clue.content_type in {
            'forensic_report', 'interview_transcript', 'scene_report', 'search_result', 'evidence_log',
        }:
            block_type = clue.content_type
        if clue.site_type == SiteType.CHAT:
            if metadata.get('has_moments') == 'true' or '朋友圈' in clue.title:
                metadata['has_moments'] = 'true'
                first_line = body.split('\n', 1)[0].strip()
                author = metadata.get('author') or next((name for name in character_names if first_line == name), None)
                author = author or next((name for name in character_names if name in clue.title), '朋友圈动态')
                metadata.setdefault('participants', author)
                metadata.setdefault('sender_0', metadata['participants'])
            else:
                metadata.setdefault('account_owner', '记录持有人')
                metadata.setdefault('participants', clue.title)
                pair = tuple(sorted((metadata['account_owner'], metadata['participants'])))
                if pair in chats:
                    chats[pair].raw_content += '\n' + body
                    chats[pair].linked_clue_ids.append(clue.id)
                    continue
        block = SiteContentBlock(block_type=block_type, title=clue.title, raw_content=body,
                                 metadata=metadata, linked_clue_ids=[clue.id])
        blocks.append(block)
        if clue.site_type == SiteType.CHAT and metadata.get('has_moments') != 'true':
            chats[pair] = block
    return blocks


def is_unrelated_noise(block: dict, character_names: list[str]) -> bool:
    if block.get('linked_clue_ids'):
        return False
    metadata = block.get('metadata') if isinstance(block.get('metadata'), dict) else {}
    text = '\n'.join(str(block.get(key, '')) for key in ['title', 'raw_content'])
    text += '\n' + '\n'.join(str(metadata.get(key, '')) for key in ['author', 'reporter', 'sender', 'sender_0', 'participants'])
    return not any(name and name in text for name in character_names) and not any(
        term in text for term in ['本案', '该案', '死者', '嫌疑人', '被害人', '涉案', '尸检'])
