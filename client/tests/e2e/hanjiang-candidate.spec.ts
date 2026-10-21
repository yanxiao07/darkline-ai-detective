import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`Hanjiang author candidate supports sourced investigation and closure at ${width}px`, async ({ page, request }) => {
    test.setTimeout(60_000)
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    const { investigation_id: id } = await (await request.post('/api/cases/author-hanjiang-proof-v1/investigate')).json()
    await page.goto(`/case/author-hanjiang-proof-v1?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await expect(page.getByText('正在整理图片资料', { exact: true })).toHaveCount(0)
    await page.locator('.dt-site-tile').filter({ hasText: '公安系统' }).click()
    for (const title of ['晨间连续录像复核', '班前杯具编号交接单', 'G17物证检验与保管记录', '急救及临床病理联合意见']) {
      await page.locator('.clue-glow').filter({ hasText: title }).click()
      const dialog = page.getByRole('dialog')
      await expect(dialog).toContainText(title)
      await dialog.getByRole('button', { name: '记录线索', exact: true }).click()
      await expect(dialog.getByText('已记录', { exact: true })).toBeVisible()
      await dialog.getByRole('button', { name: '关闭', exact: true }).click()
    }
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const titles of [
      ['晨间连续录像复核', '班前杯具编号交接单'],
      ['G17的经手人与饮用连续性', 'G17物证检验与保管记录', '急救及临床病理联合意见'],
    ]) {
      for (const title of titles) await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
      await page.getByRole('button', { name: '开始联想', exact: true }).click()
      await page.getByRole('dialog').getByRole('button', { name: '继续推理' }).click()
    }
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
    await page.getByRole('button', { name: '通讯录', exact: true }).click()
    await page.getByRole('button', { name: '与林晓薇对话', exact: true }).click()
    const chat = page.getByRole('region', { name: '林晓薇的调查对话', exact: true })
    await chat.getByRole('button', { name: '选择证据', exact: true }).click()
    for (const title of ['G17的经手人与饮用连续性', '班前杯具编号交接单']) {
      await chat.getByRole('checkbox', { name: `举证 ${title}`, exact: true }).check()
    }
    await chat.getByRole('textbox', { name: '给林晓薇发消息', exact: true }).fill('请核对G17杯的编号和交班签收。')
    await chat.getByRole('button', { name: '发送', exact: true }).click()
    await expect(chat.locator('.wc-reply').last()).toContainText('之后有没有往杯里加东西我没看到')
    await page.getByRole('button', { name: '提交推理', exact: true }).click()
    const verdict = page.getByRole('dialog', { name: '提交推理', exact: true })
    await verdict.getByLabel('责任人物').selectOption({ label: '方婉宁' })
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('推理尚未闭合', { exact: true })).toBeVisible()
    await verdict.getByRole('button', { name: '继续补充', exact: true }).click()
    for (const [claim, titles] of [
      ['G17经手人与人物对应', ['G17的经手人与饮用连续性']],
      ['添加与实际饮用的连续过程', ['该次G17饮用暴露与死亡闭合']],
      ['本次暴露与死亡的因果关系', ['G17物证检验与保管记录', '急救及临床病理联合意见']],
    ] as const) for (const title of titles) await verdict.getByRole('group', { name: claim }).getByLabel(title, { exact: true }).check()
    await verdict.getByRole('button', { name: '提交推理', exact: true }).click()
    await expect(verdict.getByText('案件破解', { exact: true })).toBeVisible()
    for (const panel of await verdict.locator('.inv-victory-glow > div').all()) {
      await expect(panel).toHaveCSS('opacity', '1', { timeout: 200 })
    }
    await page.screenshot({ path: `test-results/preview-hanjiang-closure-${width}.png` })
    await verdict.getByRole('button', { name: '查看案件档案', exact: true }).click()
    await page.reload()
    await page.getByRole('tab', { name: /时间线/ }).click()
    await expect(page.getByText('完整案件时间线', { exact: true })).toBeVisible()
    const saved = await (await request.get(`/api/investigations/${id}`)).json()
    expect(saved.outcome.solved).toBe(true)
    expect(saved.discovered_clue_ids).toHaveLength(7)
    expect(saved.theories).toHaveLength(2)
    expect(errors).toEqual([])
  })
}
