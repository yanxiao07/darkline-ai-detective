import { expect, test } from '@playwright/test'
import { parseChatArchive } from '../../src/components/sites/chatArchive'
import type { SiteContentBlock } from '../../src/types'

const block = (raw_content: string, metadata: Record<string, string>): SiteContentBlock => ({
  id: 'archive', block_type: 'chat_log', title: '历史记录', raw_content, metadata,
  rendered_html: '', linked_clue_ids: [],
})

test('comma-separated participants have separate speakers without name prefixes in their messages', () => {
  const result = parseChatArchive(block('潘佩兰：今晚不回去了。\n许海峰: 好的，明天见。', {
    account_owner: '潘佩兰', participants: '潘佩兰, 许海峰',
  }))
  expect(result.owner).toBe('潘佩兰')
  expect(result.entries).toEqual([
    { kind: 'message', speaker: '潘佩兰', text: '今晚不回去了。' },
    { kind: 'message', speaker: '许海峰', text: '好的，明天见。' },
  ])
})

test('group members outside the case cast retain their own names and account sides', () => {
  const result = parseChatArchive(block('卫亦凡：哪家店好吃？\n毛慧玲：我上次去的那家。\n[黎思宁]：发个定位。', {
    account_owner: '卫亦凡', participants: '江宁美食探店群',
  }))
  expect(result.entries).toEqual([
    { kind: 'message', speaker: '卫亦凡', text: '哪家店好吃？' },
    { kind: 'message', speaker: '毛慧玲', text: '我上次去的那家。' },
    { kind: 'message', speaker: '黎思宁', text: '发个定位。' },
  ])
})

test('an order screenshot is one verbatim record, never a series of messages by its owner', () => {
  const text = '[图片内容：订单详情]\n商品：静音叶片 x2\n收货地址：仓库代收点\n下单时间：2023-10-13 18:00\n备注：用于通风改造'
  expect(parseChatArchive(block(text, { account_owner: '潘佩兰', participants: '潘佩兰, 许海峰' })).entries)
    .toEqual([{ kind: 'record', text }])
})

test('timestamp and editorial notes stay visible without becoming invented messages', () => {
  expect(parseChatArchive(block('[2023-10-14 17:30]\n甲：你好\n[语音消息：摔门声]\n乙：再见', {
    account_owner: '甲', participants: '甲，乙',
  })).entries).toEqual([
    { kind: 'time', text: '[2023-10-14 17:30]' },
    { kind: 'message', speaker: '甲', text: '你好' },
    { kind: 'record', text: '[语音消息：摔门声]' },
    { kind: 'message', speaker: '乙', text: '再见' },
  ])
})

test('legacy indexed senders survive date separators without shifting to another speaker', () => {
  expect(parseChatArchive(block('2024-03-12\n第一条旧消息\n14:47\n第二条旧消息', {
    account_owner: '张伟', participants: '赌友', sender_0: '张伟', sender_1: '赌友',
  })).entries).toEqual([
    { kind: 'time', text: '2024-03-12' },
    { kind: 'message', speaker: '张伟', text: '第一条旧消息' },
    { kind: 'time', text: '14:47' },
    { kind: 'message', speaker: '赌友', text: '第二条旧消息' },
  ])
})

test('unknown unlabelled text and field labels do not acquire an invented group speaker', () => {
  expect(parseChatArchive(block('商品：设备\n收货地址：仓库\n一段未署名的资料', {
    account_owner: '甲', participants: '业主群',
  })).entries).toEqual([{ kind: 'record', text: '商品：设备\n收货地址：仓库\n一段未署名的资料' }])
})
