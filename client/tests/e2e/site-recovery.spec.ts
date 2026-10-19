import { expect, test } from '@playwright/test'

test('refreshing a pending source keeps the newest response when the old request finishes later', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  const source = await (await request.get(`/api/sites/${id}/bank`)).json()
  let release!: () => void
  let oldResponseFinished!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const finished = new Promise<void>(resolve => { oldResponseFinished = resolve })
  let requests = 0
  await page.route(`**/api/sites/${id}/bank`, async route => {
    const old = ++requests === 1
    if (old) await gate
    await route.fulfill({ json: { ...source, content_blocks: source.content_blocks.map((block: { title: string }) => ({
      ...block, title: old ? 'OLDER_BANK_RESPONSE' : 'LATEST_BANK_RESPONSE',
    })) } })
    if (old) oldResponseFinished()
  })
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '网上银行' }).click()
  await expect.poll(() => requests).toBe(1)
  try {
    await page.getByRole('button', { name: '刷新', exact: true }).click()
    await expect(page.getByText('LATEST_BANK_RESPONSE', { exact: true })).toBeVisible()
    release()
    await finished
    await expect(page.getByText('OLDER_BANK_RESPONSE', { exact: true })).toHaveCount(0)
    await expect(page.getByText('LATEST_BANK_RESPONSE', { exact: true })).toBeVisible()
  } finally { release() }
})

test('a failed information source can be retried in place', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  let fail = true
  await page.route(`**/api/sites/${id}/bank`, route => fail
    ? route.fulfill({ status: 503, body: 'offline' }) : route.continue())
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '网上银行' }).click()
  await expect(page.getByRole('alert')).toContainText('信息源加载失败')
  await page.screenshot({ path: 'test-results/preview-source-error.png' })
  fail = false
  await page.getByRole('button', { name: '重试信息源', exact: true }).click()
  await expect(page.locator('.clue-glow').filter({ hasText: '张伟的银行流水' })).toBeVisible()
  await page.screenshot({ path: 'test-results/preview-source-recovered.png' })
})

