import type { SiteContentBlock } from '../../types'

export type ArchiveEntry =
  | { kind: 'message'; speaker: string; text: string }
  | { kind: 'record'; text: string }
  | { kind: 'time'; text: string }

const RECORD_FIELDS = new Set(['商品', '收货地址', '下单时间', '支付方式', '备注', '订单号', '金额', '地址', '时间', '日期', '配图', '配文'])
const TIME_LINE = /^(?:(?:上午|下午|晚上|凌晨|早上|中午)\s*)?(?:\d{1,2}:\d{2}(?::\d{2})?|\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?|\d{1,2}月\d{1,2}日(?:\s*\d{1,2}:\d{2})?)(?:\s*(?:上午|下午))?$/

/** Read explicit speakers; unlabelled documents and annotations never acquire an invented sender. */
export function parseChatArchive(block: SiteContentBlock): { owner: string; entries: ArchiveEntry[] } {
  const metadata = block.metadata || {}
  const indexedSenders = Array.from({ length: 16 }, (_, index) => metadata[`sender_${index}`] || '')
  const participants = (metadata.participants || '').split(/[,，、;；]/).map(name => name.trim()).filter(Boolean)
  const owner = metadata.account_owner?.trim() || indexedSenders.find(name => name && !participants.includes(name))
    || indexedSenders.find(Boolean) || '记录持有人'
  const known = new Set([owner, ...participants, ...indexedSenders])
  const isGroup = /[群组]/.test(metadata.participants || '')
  const entries: ArchiveEntry[] = []
  let messageIndex = 0
  for (const line of block.raw_content.split('\n').map(line => line.trim()).filter(Boolean)) {
    if (/^[-—=_]{3,}$/.test(line) || line === '...') continue
    if (TIME_LINE.test(line.replace(/^\[|\]$/g, ''))) {
      entries.push({ kind: 'time', text: line })
      continue
    }
    const match = line.match(/^(?:\[([^\]]+)\]|([^：:]+))[:：]\s*(.+)$/)
    const speaker = (match?.[1] || match?.[2] || '').trim()
    const groupSpeaker = isGroup && !RECORD_FIELDS.has(speaker) && /^[\p{L}\p{N}_·.@-]{1,24}$/u.test(speaker)
    if (match && (known.has(speaker) || groupSpeaker)) {
      entries.push({ kind: 'message', speaker, text: match[3] })
      messageIndex++
    } else if (!line.startsWith('[') && !match && indexedSenders[messageIndex]) {
      entries.push({ kind: 'message', speaker: indexedSenders[messageIndex], text: line })
      messageIndex++
    } else {
      const previous = entries.at(-1)
      if (previous?.kind === 'record') previous.text += '\n' + line
      else entries.push({ kind: 'record', text: line })
    }
  }
  return { owner, entries }
}
