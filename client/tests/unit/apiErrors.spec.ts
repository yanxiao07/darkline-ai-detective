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

test('validation details never print the rejected input value', async () => {
  globalThis.fetch = async () => new Response(JSON.stringify({ detail: [
    { msg: '参数不能为空', input: 'PRIVATE_INPUT' },
  ] }), { status: 422 })
  await expect(api.generateCase('easy')).rejects.toThrow('参数不能为空')
  await expect(api.generateCase('easy')).rejects.not.toThrow('PRIVATE_INPUT')
})
