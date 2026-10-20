import { expect, test } from '@playwright/test'
import type { Page, APIRequestContext } from '@playwright/test'

async function openCase(page: Page, request: APIRequestContext, caseId = 'test_archive_integrity') {
  const { investigation_id: id } = await (await request.post(`/api/cases/${caseId}/investigate`)).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/${caseId}?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  return id as string
}

for (const width of [320, 768, 1024, 1440]) test(`private and group archives preserve speakers and verbatim documents at ${width}px`, async ({ page, request }) => {
  await page.setViewportSize({ width, height: 900 })
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await openCase(page, request)
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await page.getByRole('button', { name: /潘佩兰, 许海峰/ }).click()
  await expect(page.getByRole('group', { name: '潘佩兰的历史消息', exact: true })).toContainText('今晚不回去了。')
  await expect(page.getByRole('group', { name: '许海峰的历史消息', exact: true })).toContainText('好的，明天见。')
  expect(await page.getByRole('group', { name: '许海峰的历史消息', exact: true }).evaluate(element => getComputedStyle(element).justifyContent)).toBe('flex-start')
  await page.getByRole('button', { name: '返回会话列表', exact: true }).click()
  await page.getByRole('button', { name: '江宁美食探店群', exact: false }).click()
  for (const name of ['卫亦凡', '毛慧玲', '黎思宁']) {
    await expect(page.getByRole('group', { name: `${name}的历史消息`, exact: true })).toBeVisible()
  }
  await page.getByRole('button', { name: '返回会话列表', exact: true }).click()
  await page.getByRole('button', { name: /潘佩兰、许海峰/ }).click()
  const record = page.getByRole('group', { name: '原始记录资料', exact: true })
  await expect(record).toContainText('商品：静音叶片 x2')
  await expect(record).toContainText('下单时间：2023-10-13 18:00')
  await expect(page.getByRole('group', { name: /的历史消息$/ })).toHaveCount(0)
  await page.screenshot({ path: `test-results/archive-integrity-record-${width}.png` })
  expect(errors).toEqual([])
})

test('site image previews expose a public label instead of an authoring prompt', async ({ page, request }) => {
  await openCase(page, request)
  await page.locator('.dt-site-tile').filter({ hasText: '新浪微博' }).click()
  await page.locator('.site-image-trigger').first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await page.screenshot({ path: 'test-results/archive-integrity-image.png' })
  await expect(dialog).not.toContainText('PRIVATE_IMAGE_PROMPT')
  await expect(dialog.locator('h2')).not.toContainText('特写镜头')
  await page.keyboard.press('Tab')
  await expect(dialog.getByRole('button', { name: '缩小图片', exact: true })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(dialog.getByRole('button', { name: '放大图片', exact: true })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(dialog.getByText('105%', { exact: true })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.locator('.site-image-trigger').first()).toBeFocused()
})

test('missing source pictures stay placeholders and do not request unrelated stock photos', async ({ page, request }) => {
  await openCase(page, request)
  const externalImages: string[] = []
  page.on('request', request => { if (/picsum\.photos|ui-avatars\.com/.test(request.url())) externalImages.push(request.url()) })
  await page.route('**/api/sites/*/social', async route => {
    const response = await route.fetch()
    const content = await response.json()
    content.content_blocks[0].metadata = { has_image: 'true', image_count: '2', author: '读者' }
    await route.fulfill({ response, json: content })
  })
  await page.locator('.dt-site-tile').filter({ hasText: '新浪微博' }).click()
  await expect(page.getByRole('img', { name: '读者的微博配图 1', exact: true })).toContainText('图片暂未就绪')
  expect(externalImages).toEqual([])
})

test('police testimony can be challenged in WeChat without the retired form or a lost evidence path', async ({ page, request }) => {
  const id = await openCase(page, request)
  for (const clue of ['tut_clue_04', 'tut_clue_05']) await request.post(`/api/investigations/${id}/clues?clue_id=${clue}&analyze=false`)
  await page.reload()
  await page.locator('.dt-site-tile').filter({ hasText: '公安系统' }).click()
  await expect(page.getByText('星光咖啡馆盗窃案 - 现场勘查', { exact: true })).toBeVisible()
  await expect(page.locator('.questioning-card')).toHaveCount(0)
  await page.getByRole('button', { name: '后退', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await page.getByRole('button', { name: '通讯录', exact: true }).click()
  await page.getByRole('button', { name: '与潘佩兰对话', exact: true }).click()
  const chat = page.getByRole('region', { name: '潘佩兰的调查对话', exact: true })
  await chat.getByRole('button', { name: '选择证据', exact: true }).click()
  for (const title of ['张伟的朋友圈', '现场勘查报告']) await chat.getByRole('checkbox', { name: `举证 ${title}`, exact: true }).check()
  await chat.getByRole('textbox', { name: '给潘佩兰发消息', exact: true }).fill('电脑包是你的？你去过收银台吗？')
  await chat.getByRole('button', { name: '发送', exact: true }).click()
  await expect(chat.locator('.wc-reply').last()).toContainText('我没一直坐在桌边')
  const progress = await (await request.get(`/api/investigations/${id}`)).json()
  expect(progress.discovered_clue_ids.filter((id: string) => id === 'tut_clue_11')).toHaveLength(1)
  await page.reload()
  await page.getByRole('button', { name: '与潘佩兰对话', exact: true }).click()
  await expect(chat.locator('.wc-reply').last()).toContainText('我没一直坐在桌边')
})

test('characters have a WeChat entry even without historical chat records', async ({ page, request }) => {
  await openCase(page, request, 'test_no_chat_records')
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await page.getByRole('button', { name: '通讯录', exact: true }).click()
  await page.getByRole('button', { name: '与潘佩兰对话', exact: true }).click()
  await page.getByRole('textbox', { name: '给潘佩兰发消息', exact: true }).fill('你好')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.locator('.wc-reply').last()).toContainText('我只能讲自己知道的事')
})

test('each archived transfer shows its own original amount instead of conversation-wide metadata', async ({ page, request }) => {
  await openCase(page, request)
  await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
  await page.getByRole('button', { name: /转账备份/ }).click()
  const first = page.getByRole('group', { name: '潘佩兰的历史消息', exact: true })
  const second = page.getByRole('group', { name: '许海峰的历史消息', exact: true })
  await expect(first).toContainText('500.00元')
  await expect(second).toContainText('300.00元')
  await expect(page.locator('.wechat-page')).not.toContainText('999.00')
  await expect(page.locator('.wechat-page')).not.toContainText('已到账')
})
