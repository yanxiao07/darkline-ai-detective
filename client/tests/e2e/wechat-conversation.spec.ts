import { expect, test } from '@playwright/test'

test('opening an archived WeChat conversation keeps the browser viewport in place', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  const chat = page.locator('.site-light').first()
  const topBefore = await chat.evaluate(element => element.getBoundingClientRect().top)
  await chat.getByText('赌友', { exact: true }).click()
  await expect(page.getByRole('button', { name: '返回会话列表', exact: true })).toBeVisible()
  // Let the existing smooth scroll complete before measuring its outer ancestors.
  await page.waitForTimeout(500)
  await page.screenshot({ path: 'test-results/wechat-archive-scroll.png' })
  const topAfter = await chat.evaluate(element => element.getBoundingClientRect().top)
  expect(Math.abs(topAfter - topBefore)).toBeLessThan(2)
})
