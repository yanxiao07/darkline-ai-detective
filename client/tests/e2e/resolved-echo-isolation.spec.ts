import { expect, test } from '@playwright/test'

test('solved-case background is readable in moments without becoming a contact or evidence', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  const response = await request.post('/api/cases/test_resolved_echoes/investigate')
  expect(response.ok()).toBe(true)
  const { investigation_id: id } = await response.json()
  const projected = await (await request.get(`/api/cases/test_resolved_echoes?investigation_id=${id}`)).json()
  expect(projected.characters).toHaveLength(3)
  expect(projected.characters.some((person: { name: string }) => person.name === '旧案人物')).toBe(false)
  for (const site of projected.sites) {
    for (const block of site.content_blocks.filter((block: { metadata: { world_echo?: boolean } }) => block.metadata.world_echo)) {
      expect(block.linked_clue_ids).toEqual([])
      expect(block.metadata.echo_state).toBe('resolved')
      if (site.site_type === 'chat') expect(block.metadata.has_moments).toBe('true')
    }
  }
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/test_resolved_echoes?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await expect(page.getByRole('complementary', { name: '微信会话列表', exact: true })).not.toContainText('旧港账簿')
  await page.getByRole('button', { name: '通讯录', exact: true }).click()
  await expect(page.getByRole('complementary', { name: '微信通讯录', exact: true }).locator('.wc-contact')).toHaveCount(3)
  await page.getByRole('button', { name: '发现', exact: true }).click()
  await page.locator('.wechat-discover-list').getByRole('button').filter({ hasText: '朋友圈' }).click()
  await expect(page.getByText(/转一条旧案回访：.*旧港账簿/)).toBeVisible()
  await expect(page.getByText(/警方已确认旧案人物涉嫌本案，案件已侦破/)).toBeVisible()
  expect(errors).toEqual([])
})

test('canonical text receipts remain readable without fabricated account balances', async ({ page, request }, testInfo) => {
  const { investigation_id: id } = await (await request.post('/api/cases/test_resolved_echoes/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/test_resolved_echoes?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '银行' }).click()
  await expect(page.getByRole('cell', { name: '2024-03-12 09:30，银行只确认转出50万元，余额未载明。', exact: true })).toHaveAttribute('colspan', '7')
  await expect(page.getByText('¥ 48,236.50', { exact: true })).toHaveCount(0)
  await expect(page.getByText('异常标记', { exact: true })).toHaveCount(0)
  await page.getByRole('cell', { name: '2024-03-12 09:30，银行只确认转出50万元，余额未载明。', exact: true }).scrollIntoViewIfNeeded()
  await page.screenshot({ path: testInfo.outputPath('canonical-bank-record.png') })
})
