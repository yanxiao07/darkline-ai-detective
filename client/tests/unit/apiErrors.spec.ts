import { expect, test } from '@playwright/test'
import { api } from '../../src/services/api'

const originalFetch = globalThis.fetch
test.afterEach(() => { globalThis.fetch = originalFetch })

test('generation failures show a readable reason and diagnostic id instead of JSON', async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: { stage: 'validating',
    failed_step: 'timeline_sources', run_id: 'abc123', message: 'Case validation failed: timeline[14] timestamp...' } }), { status: 502 })
  await expect(api.generateCase('easy')).rejects.toThrow('时间来源校验未通过')
  await expect(api.generateCase('easy')).rejects.toThrow('abc123')
})

test('existing ordinary API errors retain their human-readable message', async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: '只能附带已记录证据。' }), { status: 409 })
  await expect(api.generateCase('easy')).rejects.toThrow('只能附带已记录证据。')
})

for (const [code, expected] of [
  ['clue_output_incomplete', '线索草稿的 JSON 不完整'],
  ['clue_output_format', '线索草稿格式不符合约定'],
  ['PRIVATE_AUTHOR', '案件资料未通过完整性校验'],
]) {
  test(`generation failure code ${code} maps to fixed safe copy`, async () => {
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: {
      stage: 'validating', failed_step: 'clues:retry', run_id: 'abc123',
      failure_code: code, message: 'PRIVATE_AUTHOR', rejected_outputs: ['PRIVATE_AUTHOR'],
    } }), { status: 502 })
    await expect(api.generateCase('hard', 'fraud')).rejects.toThrow(expected)
    await expect(api.generateCase('hard', 'fraud')).rejects.not.toThrow('PRIVATE_AUTHOR')
  })
}

test('validation details never print the rejected input value', async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: [
    { msg: '参数不能为空', input: 'PRIVATE_INPUT' },
  ] }), { status: 422 })
  await expect(api.generateCase('easy')).rejects.toThrow('参数不能为空')
  await expect(api.generateCase('easy')).rejects.not.toThrow('PRIVATE_INPUT')
})

for (const [code, expected] of [
  ['skeleton_output_incomplete', '模型返回的案件骨架被截断'],
  ['model_request_timeout', '等待模型响应超时'],
]) {
  test(`generation transport failure ${code} explains the actual blocker`, async () => {
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: {
      stage: 'generating', run_id: 'abc123', failure_code: code, message: 'PRIVATE_PROVIDER',
    } }), { status: 502 })
    await expect(api.generateCase('hard', 'conspiracy')).rejects.toThrow(new RegExp(`${expected}.*abc123`))
    await expect(api.generateCase('hard', 'conspiracy')).rejects.not.toThrow('PRIVATE_PROVIDER')
  })
}
