import { expect, test } from '@playwright/test'

test('a delayed source from another real case cannot enter the current investigation', async ({ page, request }) => {
  const oldCase = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  const newCase = await (await request.post('/api/cases/short_001/investigate')).json()
  for (const id of [oldCase.investigation_id, newCase.investigation_id]) {
    await request.put(`/api/investigations/${id}/workspace`, { data: { open_site_types: ['bank'], active_site_type: 'bank' } })
  }
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  const source = await (await request.get(`/api/sites/${oldCase.investigation_id}/bank`)).json()
  let release!: () => void
  let started = false
  let finished = false
  const gate = new Promise<void>(resolve => { release = resolve })
  await page.route(`**/api/sites/${oldCase.investigation_id}/bank`, async route => {
    started = true
    await gate
    await route.fulfill({ json: { ...source, content_blocks: source.content_blocks.map((block: { title: string }) => ({
      ...block, title: 'PREVIOUS_CASE_BANK_SOURCE',
    })) } })
    finished = true
  })
  await page.goto(`/case/tutorial_001?investigation=${oldCase.investigation_id}`)
  await expect.poll(() => started).toBe(true)
  try {
    await page.evaluate(path => {
      history.pushState({}, '', path)
      dispatchEvent(new PopStateEvent('popstate'))
    }, `/case/short_001?investigation=${newCase.investigation_id}`)
    await expect(page.locator('.dt-case-name')).toHaveText('慢了十分钟的出库单')
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await expect(page.getByText('两笔6800元的流水', { exact: true }).first()).toBeVisible()
    release()
    await expect.poll(() => finished).toBe(true)
    await expect(page.getByText('PREVIOUS_CASE_BANK_SOURCE', { exact: true })).toHaveCount(0)
    await expect(page.locator('.dt-case-name')).toHaveText('慢了十分钟的出库单')
    await expect(page.getByText('两笔6800元的流水', { exact: true }).first()).toBeVisible()
  } finally { release() }
})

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

