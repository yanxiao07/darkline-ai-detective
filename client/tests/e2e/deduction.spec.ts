import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'

async function openBoard(request: APIRequestContext, page: Page) {
  const started = await request.post('/api/cases/tutorial_001/investigate')
  expect(started.ok()).toBeTruthy()
  const { investigation_id: id } = await started.json()
  for (const clue of ['tut_clue_04', 'tut_clue_05', 'tut_clue_06']) {
    const response = await request.post(`/api/investigations/${id}/clues?clue_id=${clue}`)
    expect(response.ok()).toBeTruthy()
  }
  await page.goto(`/case/tutorial_001/board?investigation=${id}`)
  await expect(page.getByRole('heading', { name: '线索推理板', exact: true })).toBeVisible()
  return id as string
}

test('interactive desk waits for a hypothesis and wrong relation can be corrected in place', async ({ page, request }) => {
  const id = await openBoard(request, page)
  let requests = 0
  page.on('request', req => { if (req.url().endsWith('/deduce')) requests++ })
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  const stage = page.getByRole('dialog', { name: '联想推理' })
  await expect(stage.getByRole('button', { name: '验证关联', exact: true })).toBeDisabled()
  expect(requests).toBe(0)
  await stage.getByRole('button', { name: '查阅 张伟的朋友圈' }).click()
  await expect(stage.getByLabel('证据全文')).toContainText('张伟')
  for (const title of ['张伟的朋友圈', '现场勘查报告']) {
    await stage.getByRole('button', { name: `接入 ${title}`, exact: true }).click()
  }
  await stage.getByRole('radio', { name: '存在矛盾', exact: true }).check()
  await stage.getByRole('button', { name: '验证关联', exact: true }).click()
  await expect(stage.getByRole('heading', { name: '尚缺一环' })).toBeVisible()
  const progress = await (await request.get(`/api/investigations/${id}`)).json()
  expect(progress.discovered_clue_ids).not.toContain('tut_clue_09')
  await stage.getByRole('radio', { name: '相互印证', exact: true }).check()
  await stage.getByRole('button', { name: '验证关联', exact: true }).click()
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
  expect(requests).toBe(2)
})

async function verifyDesk(page: Page, relation = '相互印证', keyboard = false, clicks = 1) {
  const stage = page.getByRole('dialog', { name: '联想推理' })
  const pins = stage.locator('.association-pin')
  for (let index = 0; index < await pins.count(); index++) {
    if (keyboard) { await pins.nth(index).focus(); await page.keyboard.press('Enter') }
    else await pins.nth(index).click()
  }
  const choice = stage.getByRole('radio', { name: relation, exact: true })
  const verify = stage.getByRole('button', { name: '验证关联', exact: true })
  if (keyboard) {
    await choice.focus(); await page.keyboard.press('Space')
    await verify.focus(); await page.keyboard.press('Enter')
  } else {
    await choice.check()
    await verify.click({ clickCount: clicks })
  }
}

test('two levels, durable results and replay without another deduction request', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await openBoard(request, page)
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  const stage = page.getByRole('dialog', { name: '联想推理' })
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
  expect(await page.locator('.deduction-result').evaluate(node => getComputedStyle(node).animationName)).toBe('association-ink')
  await page.screenshot({ path: 'test-results/preview-deduction-desktop.png', animations: 'disabled' })
  await stage.getByRole('button', { name: '继续推理' }).click()
  await page.getByRole('button', { name: '选择线索 十分钟的作案窗口', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的银行流水', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page, '解释原因')
  await expect(stage.getByRole('heading', { name: '销赃时间闭环' })).toBeVisible()
  await stage.getByRole('button', { name: '继续推理' }).click()
  await page.reload()
  await expect(page.getByText('推理链 2/2', { exact: true })).toBeVisible()
  await expect(page.locator('.evidence-derived-line')).toHaveCount(4)
  await page.screenshot({ path: 'test-results/preview-board-complete.png' })
  let replayRequests = 0
  page.on('request', req => { if (req.url().endsWith('/deduce')) replayRequests++ })
  await page.getByRole('tab', { name: '推理链 2' }).click()
  await page.getByRole('button', { name: '回看推理 十分钟的作案窗口' }).click()
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(stage).not.toBeVisible()
  expect(replayRequests).toBe(0)
  expect(errors).toEqual([])
})

test('an unavailable audio device cannot block a deduction', async ({ page, request }) => {
  await openBoard(request, page)
  await page.evaluate(() => {
    window.AudioContext = class { constructor() { throw new Error('audio device unavailable') } } as unknown as typeof AudioContext
  })
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  await expect(page.getByRole('dialog').getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
})

test('pending request can be dismissed, succeeds once and remains available', async ({ page, request }) => {
  const id = await openBoard(request, page)
  let resolve!: () => void
  const gate = new Promise<void>(done => { resolve = done })
  let requests = 0
  await page.route('**/deduce', async route => { requests++; await gate; await route.continue() })
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page, '相互印证', false, 2)
  const stage = page.getByRole('dialog', { name: '联想推理' })
  await expect(stage.getByRole('heading', { name: '等待证据交汇' })).toBeVisible()
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(stage).not.toBeVisible()
  await expect(page.getByRole('button', { name: '联想中…' })).toBeDisabled()
  resolve()
  await expect(page.getByText('推理链 1/2', { exact: true })).toBeVisible()
  await expect(stage).not.toBeVisible()
  const progress = await (await request.get(`/api/investigations/${id}`)).json()
  expect(progress.discovered_clue_ids.filter((clue: string) => clue === 'tut_clue_09')).toHaveLength(1)
  expect(requests).toBe(1)
})

test('network failure retains evidence and supports retry', async ({ page, request }) => {
  await openBoard(request, page)
  await page.route('**/deduce', route => route.fulfill({ status: 503, body: '{"detail":"offline"}' }))
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  const stage = page.getByRole('dialog', { name: '联想推理' })
  await expect(stage.getByRole('heading', { name: '暂未取得结果' })).toBeVisible()
  await stage.getByRole('button', { name: '调整组合' }).click()
  await expect(page.getByText('已选 2 / 3 条线索', { exact: true })).toBeVisible()
  await page.unroute('**/deduce')
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
})

test('a workspace failure preserves the unlocked conclusion and can be retried', async ({ page, request }) => {
  await openBoard(request, page)
  await page.route('**/workspace', route => route.fulfill({ status: 503, body: '{"detail":"offline"}' }))
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  const stage = page.getByRole('dialog')
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
  await stage.getByRole('button', { name: '继续推理' }).click()
  await expect(page.getByRole('alert')).toContainText('工作区同步失败')
  await page.unroute('**/workspace')
  await page.getByRole('button', { name: '重试保存' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.reload()
  await expect(page.getByText('推理链 1/2', { exact: true })).toBeVisible()
  await expect(page.locator('.evidence-derived-line')).toHaveCount(2)
})

for (const width of [320, 390, 768, 1024, 1440]) {
  test(`keyboard, reduced motion and scene layout at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto('/')
    const image = page.locator('.archive-page-art-original img')
    await expect(image).toBeVisible()
    await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth > 0)).toBe(true)
    await page.screenshot({ path: `test-results/preview-archive-${width}.png`, fullPage: true })
    await openBoard(request, page)
    await page.screenshot({ path: `test-results/preview-board-${width}.png` })
    const start = page.getByRole('button', { name: '联想推理', exact: true })
    await start.focus()
    await page.keyboard.press('Enter')
    for (const title of ['张伟的朋友圈', '现场勘查报告']) {
      await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).focus()
      await page.keyboard.press('Space')
    }
    await page.getByRole('button', { name: '开始联想', exact: true }).focus()
    await page.keyboard.press('Enter')
    await verifyDesk(page, '相互印证', true)
    const stage = page.getByRole('dialog', { name: '联想推理' })
    await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
    const overflowing = await stage.evaluate(node => node.scrollWidth > node.clientWidth + 1)
    expect(overflowing).toBe(false)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)).toBe(false)
    expect(await page.locator('.deduction-result').evaluate(node => getComputedStyle(node).animationName)).toBe('none')
    await page.screenshot({ path: `test-results/preview-deduction-${width}.png` })
    await page.keyboard.press('Tab')
    expect(await stage.evaluate(node => node.contains(document.activeElement))).toBe(true)
    await page.keyboard.press('Escape')
    await expect(stage).not.toBeVisible()
    expect(errors).toEqual([])
  })
}

test('failed association preserves selection for adjustment', async ({ page, request }) => {
  await openBoard(request, page)
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的银行流水', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await verifyDesk(page)
  const stage = page.getByRole('dialog', { name: '联想推理' })
  await expect(stage.getByRole('heading', { name: '尚缺一环' })).toBeVisible()
  await stage.getByRole('button', { name: '调整组合' }).click()
  await expect(page.getByText('已选 2 / 3 条线索', { exact: true })).toBeVisible()
})

test('dragging a thread follows the pointer, connects at the target and supports undo', async ({ page, request }) => {
  await openBoard(request, page)
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 张伟的朋友圈', exact: true }).click()
  await page.getByRole('button', { name: '选择线索 现场勘查报告', exact: true }).click()
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  const stage = page.getByRole('dialog')
  const pin = stage.getByRole('button', { name: '接入 张伟的朋友圈', exact: true })
  const from = (await pin.boundingBox())!
  const target = (await stage.getByTestId('association-target').boundingBox())!
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
  await page.mouse.down()
  await page.mouse.move(target.x + target.width / 2, target.y + target.height / 2, { steps: 12 })
  await expect(stage.locator('.thread-loose')).toHaveAttribute('d', /^M /)
  await page.screenshot({ path: 'test-results/preview-thread-drag.png' })
  await page.mouse.up()
  await expect(stage.getByRole('button', { name: '断开 张伟的朋友圈', exact: true })).toBeVisible()
  await expect(stage.locator('.thread-fixed')).toHaveCount(1)
  await stage.getByRole('button', { name: '断开 张伟的朋友圈', exact: true }).click()
  await expect(stage.locator('.thread-fixed')).toHaveCount(0)
  await stage.getByRole('button', { name: '暂停动态', exact: true }).click()
  await expect(stage).toHaveClass(/motion-paused/)
  await stage.getByRole('button', { name: '接入 张伟的朋友圈', exact: true }).click()
  expect(await stage.locator('.thread-fixed').evaluate(node => getComputedStyle(node).animationPlayState)).toBe('paused')
  expect(await stage.locator('.thread-fixed').evaluate(node => getComputedStyle(node).strokeDashoffset)).toBe('0px')
  await stage.getByRole('button', { name: '接入 现场勘查报告', exact: true }).click()
  await stage.getByRole('radio', { name: '相互印证', exact: true }).check()
  await stage.getByRole('button', { name: '验证关联', exact: true }).click()
  await expect(stage.getByRole('heading', { name: '十分钟的作案窗口' })).toBeVisible()
  expect(await stage.locator('.deduction-result').evaluate(node => getComputedStyle(node).opacity)).toBe('1')
})

test('three evidence sources remain usable on a touch screen', async ({ request, browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  const touchPage = await context.newPage()
  try {
    await openBoard(request, touchPage)
    await touchPage.getByRole('button', { name: '联想推理', exact: true }).tap()
    for (const title of ['张伟的朋友圈', '现场勘查报告', '张伟的银行流水']) {
      await touchPage.getByRole('button', { name: `选择线索 ${title}`, exact: true }).tap()
    }
    await touchPage.getByRole('button', { name: '开始联想', exact: true }).tap()
    const stage = touchPage.getByRole('dialog')
    for (const title of ['张伟的朋友圈', '现场勘查报告', '张伟的银行流水']) {
      await stage.getByRole('button', { name: `接入 ${title}`, exact: true }).tap()
    }
    await stage.getByRole('radio', { name: '相互印证', exact: true }).tap()
    await stage.getByRole('button', { name: '验证关联', exact: true }).tap()
    await expect(stage.getByRole('heading', { name: '尚缺一环' })).toBeVisible()
    await expect(stage.locator('.thread-fixed')).toHaveCount(3)
    expect(await stage.evaluate(node => node.scrollWidth > node.clientWidth + 1)).toBe(false)
    await touchPage.screenshot({ path: 'test-results/preview-three-sources-touch.png' })
  } finally { await context.close() }
})
