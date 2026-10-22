import { expect, test } from '@playwright/test'

const sourceTitle = '长标题来源' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'.repeat(8)
const resultTitle = '跨来源判断' + 'ZYXWVUTSRQPONMLKJIHGFEDCBA9876543210'.repeat(6)

for (const [width, height, difficulty, reduce] of [
  [320, 740, 'easy', true], [390, 420, 'medium', false],
  [844, 390, 'hard', true], [1440, 900, 'hard', false],
] as const) {
  test(`independent ${difficulty} author output supports long three-input deductions at ${width}x${height}`, async ({ page, request }) => {
    await page.setViewportSize({ width, height })
    await page.emulateMedia({ reducedMotion: reduce ? 'reduce' : 'no-preference' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const caseId = `test_deduction_${difficulty}`
    const previewResponse = await request.get(`/api/cases/${caseId}`)
    expect(previewResponse.ok()).toBeTruthy()
    const preview = await previewResponse.json()
    expect(preview.deductions).toEqual([])
    expect(preview.clues.every((clue: { tier: number }) => clue.tier < 2)).toBe(true)
    const started = await request.post(`/api/cases/${caseId}/investigate`)
    const { investigation_id: id } = await started.json()
    const sourceTitles = [sourceTitle, 'Filler clue 2', 'Filler clue 6', 'Filler clue 3']
    for (const title of sourceTitles) {
      const clue = preview.clues.find((item: { title: string }) => item.title === title)
      expect(clue).toBeTruthy()
      expect((await request.post(`/api/investigations/${id}/clues?clue_id=${clue.id}&analyze=false`)).ok()).toBeTruthy()
    }
    await page.goto(`/case/${caseId}/board?investigation=${id}`)
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const title of sourceTitles.slice(0, 3)) {
      await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
    }
    await page.getByRole('button', { name: '开始联想', exact: true }).click()
    const stage = page.getByRole('dialog', { name: '联想推理', exact: true })
    await expect(stage.getByRole('heading', { name: resultTitle, exact: true })).toBeVisible()
    expect(await stage.evaluate(node => node.scrollWidth > node.clientWidth + 1)).toBe(false)
    expect(await stage.locator('.deduction-diagram').evaluate(node => node.scrollWidth > node.clientWidth + 1)).toBe(false)
    if (height < 500) {
      expect(await stage.locator('.deduction-diagram').evaluate(node => node.clientHeight)).toBeGreaterThanOrEqual(120)
    }
    await stage.screenshot({ path: `test-results/preview-corpus-${width}.png`, animations: 'disabled' })
    await stage.getByText('阅读全文', { exact: true }).first().click()
    const completeSource = stage.locator('.deduction-source-details[open] p')
    await expect(completeSource).toContainText('长记录末尾核对标记')
    await expect(completeSource).toHaveCSS('display', 'block')
    expect(await completeSource.evaluate(node => node.clientWidth)).toBeGreaterThan(width < 600 ? 180 : 400)
    await stage.getByText('阅读全文', { exact: true }).first().click()
    await stage.getByRole('button', { name: '继续推理', exact: true }).click()
    if (difficulty !== 'easy') {
      for (const title of [resultTitle, 'Filler clue 3']) {
        await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
      }
      await page.getByRole('button', { name: '开始联想', exact: true }).click()
      await expect(stage.getByRole('heading', { name: '结果闭环', exact: true })).toBeVisible()
      await stage.getByRole('button', { name: '继续推理', exact: true }).click()
    }
    await page.reload()
    const chains = difficulty === 'easy' ? 1 : 2
    await expect(page.locator('.board-progress')).toHaveText(`推理链 ${chains}/${preview.deduction_count}`)
    expect(await page.locator('.dt-board-card-title').evaluateAll(nodes =>
      nodes.every(node => node.scrollWidth <= node.clientWidth + 1))).toBe(true)
    await page.getByRole('tab', { name: `推理链 ${chains}`, exact: true }).click()
    await page.getByRole('button', { name: `回看推理 ${resultTitle}`, exact: true }).click()
    await expect(stage.locator('.deduction-source')).toHaveCount(3)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false)
    expect(errors).toEqual([])
  })
}
