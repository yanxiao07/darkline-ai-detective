import { expect, test } from '@playwright/test'

test('every tutorial person supports ordinary chat without exposing authored targets', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  const visible = await (await request.get(`/api/cases/tutorial_001?investigation_id=${id}`)).json()
  expect(visible.questionings).toEqual([])
  expect(JSON.stringify(visible)).not.toContain('dialogue_trigger_terms')
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  const app = page.locator('.wechat-page')
  await expect(app.getByRole('combobox')).toHaveCount(0)
  await expect(app).not.toContainText('待核对')
  for (const name of ['王建国', '小李', '张伟']) {
    await page.getByRole('button', { name: `与${name}对话`, exact: true }).click()
    const chat = page.getByRole('region', { name: `${name}的调查对话`, exact: true })
    await chat.getByRole('textbox', { name: `给${name}发消息`, exact: true }).fill(`你好，${name}，方便聊聊吗？`)
    await chat.getByRole('textbox', { name: `给${name}发消息`, exact: true }).press('Enter')
    await expect(chat.locator('.wc-reply')).toContainText('自己知道的事')
    await chat.getByRole('button', { name: '返回会话列表', exact: true }).click()
  }
  await page.reload()
  await page.getByRole('button', { name: '与王建国对话', exact: true }).click()
  await expect(page.locator('.wc-message-out')).toContainText('你好，王建国')
  await expect(page.locator('.wc-message-out')).not.toContainText('你好，小李')
  await page.screenshot({ path: 'test-results/wechat-free-dialogue.png' })
  const progress = await (await request.get(`/api/investigations/${id}`)).json()
  expect(progress.discovered_clue_ids).toEqual([])
})

test('a lost accepted reply retries the same request without duplicating conversation', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await page.getByRole('button', { name: '与小李对话', exact: true }).click()
  const input = page.getByRole('textbox', { name: '给小李发消息', exact: true })
  await input.fill('你那天在做什么？')
  let dropped = false
  await page.route('**/conversations/*', async route => {
    if (route.request().method() === 'POST' && !dropped) {
      dropped = true
      await route.fetch()
      await route.abort()
    } else await route.continue()
  })
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('内容和证据已保留')
  await expect(input).toHaveValue('你那天在做什么？')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.locator('.wc-reply')).toHaveCount(1)
  await page.reload()
  await page.getByRole('button', { name: '与小李对话', exact: true }).click()
  await expect(page.locator('.wc-reply')).toHaveCount(1)
})
