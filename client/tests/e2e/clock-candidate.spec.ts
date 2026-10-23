import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`Clock candidate keeps current homicide proof separate from history at ${width}px`, async ({ page, request }) => {
    test.setTimeout(60_000)
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const start = await request.post('/api/cases/author-clock-proof-v1/investigate')
    expect(start.ok()).toBe(true)
    const { investigation_id: id } = await start.json()
    await page.goto(`/case/author-clock-proof-v1?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '公安系统' }).click()
    for (const [title, excerpt] of [
      ['晚钟工作室与影像场所核验', '只能定位网络线路'],
      ['操作区人物独立辨认', '不根据账号'],
      ['修复室连续动作与工具落点', '21:08至21:45'],
      ['T9工具与现场检材保全', '形态相容本身不排除其他同类工具'],
      ['急救与当前死亡原因意见', '本次死亡直接原因'],
      ['T9班前交接原件', '不能单独证明晚间是谁拿取或使用'],
    ]) {
      await page.locator('.clue-glow').filter({ hasText: title }).click()
      const dialog = page.getByRole('dialog')
      await expect(dialog).toContainText(excerpt)
      if (title === '修复室连续动作与工具落点') {
        await page.screenshot({ path: `test-results/preview-clock-source-${width}.png` })
      }
      await dialog.getByRole('button', { name: '记录线索', exact: true }).click()
      await expect(dialog.getByText('已记录', { exact: true })).toBeVisible()
      await dialog.getByRole('button', { name: '关闭', exact: true }).click()
    }
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const titles of [
      ['晚钟工作室与影像场所核验', '操作区人物独立辨认', '修复室连续动作与工具落点'],
      ['当前挥击者与同一修复室对应', 'T9工具与现场检材保全', '急救与当前死亡原因意见'],
    ]) {
      for (const title of titles) await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
      await page.getByRole('button', { name: '开始联想', exact: true }).click()
      await page.getByRole('dialog').getByRole('button', { name: '继续推理' }).click()
    }
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
    await page.getByRole('button', { name: '通讯录', exact: true }).click()
    await page.getByRole('button', { name: '与老吴对话', exact: true }).click()
    const chat = page.getByRole('region', { name: '老吴的调查对话', exact: true })
    await chat.getByRole('button', { name: '选择证据', exact: true }).click()
    for (const title of ['当前挥击者与同一修复室对应', 'T9班前交接原件']) {
      await chat.getByRole('checkbox', { name: `举证 ${title}`, exact: true }).check()
    }
    await chat.getByRole('textbox', { name: '给老吴发消息', exact: true }).fill('请核对T9工具的交接和缺口N9。')
    await chat.getByRole('button', { name: '发送', exact: true }).click()
    await expect(chat.locator('.wc-reply').last()).toContainText('晚间谁拿取使用，请以录像和封存记录为准')
    await page.getByRole('button', { name: '提交推理', exact: true }).click()
    const verdict = page.getByRole('dialog', { name: '提交推理', exact: true })
    await verdict.getByLabel('责任人物').selectOption({ label: '林晚' })
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('推理尚未闭合', { exact: true })).toBeVisible()
    await verdict.getByRole('button', { name: '继续补充', exact: true }).click()
    for (const [claim, titles] of [
      ['当前人物与命案现场对应', ['当前挥击者与同一修复室对应']],
      ['本次挥击与同一工具接触', ['本次挥击与死亡的完整连接']],
      ['本次受击与死亡因果', ['T9工具与现场检材保全', '急救与当前死亡原因意见']],
    ] as const) for (const title of titles) await verdict.getByRole('group', { name: claim }).getByLabel(title, { exact: true }).check()
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('案件破解', { exact: true })).toBeVisible()
    await page.screenshot({ path: `test-results/preview-clock-closure-${width}.png` })
    await verdict.getByRole('button', { name: '查看案件档案', exact: true }).click()
    await page.reload()
    await page.getByRole('tab', { name: /时间线/ }).click()
    await expect(page.getByText('完整案件时间线', { exact: true })).toBeVisible()
    const saved = await (await request.get(`/api/investigations/${id}`)).json()
    expect(saved.outcome.solved).toBe(true)
    expect(saved.discovered_clue_ids).toHaveLength(9)
    expect(saved.theories).toHaveLength(2)
    expect(errors).toEqual([])
  })
}
