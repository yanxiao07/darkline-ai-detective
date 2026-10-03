import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'

async function start(request: APIRequestContext, page: Page) {
  const response = await request.post('/api/cases/tutorial_001/investigate')
  const { investigation_id: id } = await response.json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  return id as string
}

async function bankClue(page: Page, id: string) {
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '网上银行' }).click()
  await page.locator('.clue-glow').filter({ hasText: '张伟的银行流水' }).click()
  return page.getByRole('dialog')
}

test('pinning an unrecorded clue immediately updates the register and wall', async ({ page, request }) => {
  const id = await start(request, page)
  const dialog = await bankClue(page, id)
  let recorded = 0
  page.on('request', req => {
    if (req.url().includes('/clues?')) {
      recorded++
      expect(new URL(req.url()).searchParams.get('analyze')).toBe('false')
    }
  })
  await dialog.getByRole('button', { name: '贴到线索墙', exact: true }).click()
  await expect(page.locator('.dt-sidebar-count').first()).toHaveText('1/11')
  await expect(dialog.getByText('已记录', { exact: true })).toBeVisible()
  await dialog.getByRole('button', { name: '关闭', exact: true }).click()
  await expect(page.locator('.clue-glow').filter({ hasText: '张伟的银行流水' })).toHaveClass(/discovered/)
  await page.getByRole('button', { name: '线索墙', exact: true }).click()
  await expect(page.getByRole('button', { name: '线索卡 张伟的银行流水', exact: true })).toBeVisible()
  await page.screenshot({ path: 'test-results/preview-evidence-sync.png' })
  expect(recorded).toBe(1)
})

test('a slow workspace save cannot erase pins when returning from the board', async ({ page, request }) => {
  const id = await start(request, page)
  await request.post(`/api/investigations/${id}/clues?clue_id=tut_clue_06`)
  await page.goto(`/case/tutorial_001/board?investigation=${id}`)
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  await page.route('**/workspace', async route => { await gate; await route.continue() })
  try {
    await page.getByRole('button', { name: '钉上线索 张伟的银行流水', exact: true }).click()
    const card = page.getByRole('button', { name: '线索卡 张伟的银行流水', exact: true })
    await expect(card).toBeVisible()
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await expect(card).toBeVisible()
  } finally { release() }
  await expect.poll(async () => (await (await request.get(`/api/investigations/${id}`)).json()).board_clues.length).toBe(1)
  await page.reload()
  await expect(page.getByRole('button', { name: '线索卡 张伟的银行流水', exact: true })).toBeVisible()
})

test('a failed discovery remains retryable and cannot create an invisible pin', async ({ page, request }) => {
  const id = await start(request, page)
  const dialog = await bankClue(page, id)
  await page.route('**/clues?*', route => route.fulfill({ status: 503, body: 'offline' }))
  await dialog.getByRole('button', { name: '记录线索', exact: true }).click()
  await expect(dialog.getByRole('button', { name: '记录线索', exact: true })).toBeEnabled()
  await expect(dialog.getByText('已记录', { exact: true })).toHaveCount(0)
  await expect(dialog.getByRole('alert')).toContainText('未能记录')
  await dialog.getByRole('button', { name: '贴到线索墙', exact: true }).click()
  await expect(dialog.getByRole('button', { name: '贴到线索墙', exact: true })).toBeEnabled()
  await expect(page.locator('.dt-sidebar-count').first()).toHaveText('0/11')
  const failed = await (await request.get(`/api/investigations/${id}`)).json()
  expect(failed.discovered_clue_ids).toEqual([])
  expect(failed.board_clues).toEqual([])
  await page.unroute('**/clues?*')
  await dialog.getByRole('button', { name: '记录线索', exact: true }).click()
  await expect(dialog.getByText('已记录', { exact: true })).toBeVisible()
  await expect(page.locator('.dt-sidebar-count').first()).toHaveText('1/11')
})

test('a previously saved invisible pin can be recorded without creating a duplicate', async ({ page, request }) => {
  const id = await start(request, page)
  const saved = await request.put(`/api/investigations/${id}/workspace`, { data: {
    board_clues: [{ clueId: 'tut_clue_06', x: 60, y: 112 }], board_connections: [],
  } })
  expect(saved.ok()).toBeTruthy()
  const dialog = await bankClue(page, id)
  await dialog.getByRole('button', { name: '贴到线索墙', exact: true }).click()
  await expect(dialog.getByRole('button', { name: '已固定', exact: true })).toBeDisabled()
  await dialog.getByRole('button', { name: '关闭', exact: true }).click()
  await page.getByRole('button', { name: '线索墙', exact: true }).click()
  await expect(page.getByRole('button', { name: '线索卡 张伟的银行流水', exact: true })).toHaveCount(1)
  await expect(page.locator('.dt-board-status')).toContainText('1 条线索')
})
