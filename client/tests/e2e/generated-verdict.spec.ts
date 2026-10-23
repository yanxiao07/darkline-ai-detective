import { expect, test } from '@playwright/test'

const sourceTitle = '长标题来源' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'.repeat(8)
const resultTitle = '跨来源判断' + 'ZYXWVUTSRQPONMLKJIHGFEDCBA9876543210'.repeat(6)

for (const width of [390, 1440]) {
  test(`formal author output closes through generated claims at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const caseId = 'test_deduction_easy'
    const preview = await (await request.get(`/api/cases/${caseId}`)).json()
    expect(preview.verdict).toEqual({ mode: 'local', claims: [
      { id: 'identity', title: '责任人物与证据对应' },
      { id: 'opportunity', title: '实际行为与接触机会' },
      { id: 'result', title: '行为与案件结果' },
    ] })
    expect(JSON.stringify(preview)).not.toContain('evidence_sets')
    const { investigation_id: id } = await (await request.post(`/api/cases/${caseId}/investigate`)).json()
    const titles = [sourceTitle, 'Filler clue 2', 'Filler clue 6', 'Filler clue 3']
    for (const title of titles) {
      const clue = preview.clues.find((item: { title: string }) => item.title === title)
      expect((await request.post(`/api/investigations/${id}/clues?clue_id=${clue.id}&analyze=false`)).ok()).toBe(true)
    }
    await page.goto(`/case/${caseId}?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const title of titles.slice(0, 3)) {
      await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
    }
    await page.getByRole('button', { name: '开始联想', exact: true }).click()
    const deduction = page.getByRole('dialog', { name: '联想推理', exact: true })
    await expect(deduction.getByRole('heading', { name: resultTitle, exact: true })).toBeVisible()
    await deduction.getByRole('button', { name: '继续推理', exact: true }).click()
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await page.getByRole('button', { name: '提交推理', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '提交推理', exact: true })
    await dialog.getByLabel('责任人物').selectOption({ label: 'Lin Mei' })
    await dialog.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(dialog.getByText('推理尚未闭合', { exact: true })).toBeVisible()
    await dialog.getByRole('button', { name: '继续补充', exact: true }).click()
    for (const [claim, evidence] of [
      ['责任人物与证据对应', [sourceTitle, 'Filler clue 2']],
      ['实际行为与接触机会', [resultTitle]],
      ['行为与案件结果', [resultTitle, 'Filler clue 3']],
    ] as const) {
      for (const title of evidence) await dialog.getByRole('group', { name: claim }).getByLabel(title, { exact: true }).check()
    }
    expect(await dialog.evaluate(node => node.scrollWidth > node.clientWidth + 1)).toBe(false)
    await dialog.screenshot({ path: `test-results/preview-generated-verdict-${width}.png` })
    await dialog.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(dialog.getByText('案件破解', { exact: true })).toBeVisible()
    await dialog.getByRole('button', { name: '查看案件档案', exact: true }).click()
    await page.reload()
    const saved = await (await request.get(`/api/investigations/${id}`)).json()
    expect(saved.outcome.solved).toBe(true)
    expect(saved.theories.at(-1).verdict_mode).toBe('local')
    expect(saved.discovered_clue_ids.length).toBeLessThan(preview.total_clues)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false)
    expect(errors).toEqual([])
  })
}
