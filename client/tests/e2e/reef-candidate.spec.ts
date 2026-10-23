import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`Reef author candidate supports independent proof and living rescue at ${width}px`, async ({ page, request }) => {
    test.setTimeout(60_000)
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const start = await request.post('/api/cases/author-reef-proof-v1/investigate')
    expect(start.ok()).toBe(true)
    const { investigation_id: id } = await start.json()
    await page.goto(`/case/author-reef-proof-v1?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '公安系统' }).click()
    for (const [title, excerpt] of [
      ['人物与车辆影像辨认', '不凭衣着或工牌认人'],
      ['海滩仓库实验室连续行程', '44分钟足够行驶'],
      ['W17门口与室内保全录像', '我不同意留在这里'],
      ['W17救援与医院接收记录', '确认仍存活'],
      ['W17钥匙原始领用单', '不独立证明实际使用'],
    ]) {
      await page.locator('.clue-glow').filter({ hasText: title }).click()
      const dialog = page.getByRole('dialog')
      await expect(dialog).toContainText(excerpt)
      await dialog.getByRole('button', { name: '记录线索', exact: true }).click()
      await expect(dialog.getByText('已记录', { exact: true })).toBeVisible()
      await dialog.getByRole('button', { name: '关闭', exact: true }).click()
    }
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const titles of [
      ['人物与车辆影像辨认', '海滩仓库实验室连续行程'],
      ['经辨认的海滩仓库行程', 'W17门口与室内保全录像', 'W17救援与医院接收记录'],
    ]) {
      for (const title of titles) await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
      await page.getByRole('button', { name: '开始联想', exact: true }).click()
      await page.getByRole('dialog').getByRole('button', { name: '继续推理' }).click()
    }
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
    await page.getByRole('button', { name: '通讯录', exact: true }).click()
    await page.getByRole('button', { name: '与吴美珍对话', exact: true }).click()
    const chat = page.getByRole('region', { name: '吴美珍的调查对话', exact: true })
    await chat.getByRole('button', { name: '选择证据', exact: true }).click()
    for (const title of ['经辨认的海滩仓库行程', 'W17钥匙原始领用单']) {
      await chat.getByRole('checkbox', { name: `举证 ${title}`, exact: true }).check()
    }
    await chat.getByRole('textbox', { name: '给吴美珍发消息', exact: true }).fill('请核对W17钥匙的领用登记。')
    await chat.getByRole('button', { name: '发送', exact: true }).click()
    await expect(chat.locator('.wc-reply').last()).toContainText('只能核对本人办理的交接')
    await page.getByRole('button', { name: '提交推理', exact: true }).click()
    const verdict = page.getByRole('dialog', { name: '提交推理', exact: true })
    await verdict.getByLabel('责任人物').selectOption({ label: '陈砚舟' })
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('推理尚未闭合', { exact: true })).toBeVisible()
    await verdict.getByRole('button', { name: '继续补充', exact: true }).click()
    for (const [claim, titles] of [
      ['行程中的人物与自然人对应', ['经辨认的海滩仓库行程']],
      ['违背意愿的拘禁过程', ['非自愿失踪与获救过程闭合']],
      ['失踪期间受困与仍然存活', ['W17门口与室内保全录像', 'W17救援与医院接收记录']],
    ] as const) for (const title of titles) await verdict.getByRole('group', { name: claim }).getByLabel(title, { exact: true }).check()
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('案件破解', { exact: true })).toBeVisible()
    await page.screenshot({ path: `test-results/preview-reef-closure-${width}.png` })
    await verdict.getByRole('button', { name: '查看案件档案', exact: true }).click()
    await page.reload()
    await page.getByRole('tab', { name: /时间线/ }).click()
    await expect(page.getByText('完整案件时间线', { exact: true })).toBeVisible()
    const saved = await (await request.get(`/api/investigations/${id}`)).json()
    expect(saved.outcome.solved).toBe(true)
    expect(saved.discovered_clue_ids).toHaveLength(8)
    expect(saved.theories).toHaveLength(2)
    expect(errors).toEqual([])
  })
}
