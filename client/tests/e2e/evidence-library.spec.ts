import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'

async function openRegister(request: APIRequestContext, page: Page) {
  const started = await request.post('/api/cases/tutorial_001/investigate')
  expect(started.ok()).toBeTruthy()
  const { investigation_id: id } = await started.json()
  for (const clue of ['tut_clue_04', 'tut_clue_05', 'tut_clue_06']) {
    expect((await request.post(`/api/investigations/${id}/clues?clue_id=${clue}&analyze=false`)).ok()).toBeTruthy()
  }
  await page.goto(`/case/tutorial_001/board?investigation=${id}`)
  await expect(page.getByRole('heading', { name: '线索推理板', exact: true })).toBeVisible()
  return id as string
}

test('reading a full record is independent of pinning and selecting evidence', async ({ page, request }) => {
  const id = await openRegister(request, page)
  const register = page.getByRole('complementary', { name: '已发现的证据与推理链' })
  const data = await (await request.get(`/api/cases/tutorial_001?investigation_id=${id}`)).json()
  const clue = data.clues.find((item: { id: string }) => item.id === 'tut_clue_04')
  const read = register.getByLabel('阅读线索 张伟的朋友圈', { exact: true })
  await read.focus()
  await page.keyboard.press('Enter')
  await expect(register.getByText(clue.description, { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '线索卡 张伟的朋友圈', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await expect(page.getByText('已选 0 / 3 条线索', { exact: true })).toBeVisible()
  await register.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await read.press('Enter')
  await expect(page.getByText('已选 1 / 3 条线索', { exact: true })).toBeVisible()
  await expect(register.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true })).toHaveAttribute('aria-pressed', 'true')
  const progress = await (await request.get(`/api/investigations/${id}`)).json()
  expect(progress.board_clues).toEqual([])
  expect(progress.discovered_clue_ids).toHaveLength(3)
})

for (const width of [320, 390, 768, 1024, 1440]) {
  test(`cross-layer selection survives filters, can be removed and unlocks the next level at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await openRegister(request, page)
    const titleFits = await page.getByRole('heading', { name: '线索推理板', exact: true })
      .evaluate(node => node.scrollWidth <= node.clientWidth + 1)
    expect(titleFits).toBe(true)
    const register = page.getByRole('complementary', { name: '已发现的证据与推理链' })
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    await register.getByRole('button', { name: '筛选核心线索', exact: true }).click()
    await expect(register.getByText('尚未发现这一层的线索。', { exact: true })).toBeVisible()
    await expect(register.getByRole('button', { name: '选择线索 销赃时间闭环', exact: true })).toHaveCount(0)
    await register.getByRole('button', { name: '筛选基础记录', exact: true }).click()
    for (const title of ['张伟的朋友圈', '现场勘查报告']) {
      await register.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
    }
    await page.getByRole('button', { name: '开始联想', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: '继续推理' }).click()
    await register.getByRole('button', { name: '筛选推理判断', exact: true }).click()
    await register.getByRole('button', { name: '选择线索 十分钟的作案窗口', exact: true }).click()
    await register.getByRole('button', { name: '筛选基础记录', exact: true }).click()
    const selected = page.getByRole('list', { name: '已选联想线索' })
    await expect(selected.getByText('十分钟的作案窗口', { exact: true })).toBeVisible()
    await expect(selected.getByText('推理线索', { exact: true })).toBeVisible()
    await register.getByRole('button', { name: '选择线索 张伟的银行流水', exact: true }).click()
    await selected.getByRole('button', { name: '移除所选线索 十分钟的作案窗口', exact: true }).click()
    await expect(page.getByText('已选 1 / 3 条线索', { exact: true })).toBeVisible()
    await register.getByRole('button', { name: '筛选推理判断', exact: true }).click()
    await expect(register.getByRole('button', { name: '选择线索 十分钟的作案窗口', exact: true })).toHaveAttribute('aria-pressed', 'false')
    await register.getByRole('button', { name: '选择线索 十分钟的作案窗口', exact: true }).click()
    await expect(selected.getByText('张伟的银行流水', { exact: true })).toBeVisible()
    await expect(selected.getByText('基础线索', { exact: true })).toBeVisible()
    await register.getByLabel('阅读线索 十分钟的作案窗口', { exact: true }).press('Enter')
    await page.screenshot({ path: `test-results/preview-register-${width}.png` })
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false)
    await page.getByRole('button', { name: '开始联想', exact: true }).click()
    await expect(page.getByRole('dialog').getByRole('heading', { name: '销赃时间闭环', exact: true })).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: '继续推理' }).click()
    await expect(page.getByRole('list', { name: '已选联想线索' })).toHaveCount(0)
    await register.getByRole('button', { name: '筛选核心线索', exact: true }).click()
    await expect(register.getByRole('button', { name: '选择线索 销赃时间闭环', exact: true })).toBeVisible()
    await page.reload()
    await register.getByRole('button', { name: '筛选核心线索', exact: true }).click()
    await expect(register.getByRole('button', { name: '钉上线索 销赃时间闭环', exact: true })).toBeDisabled()
    expect(errors).toEqual([])
  })
}
