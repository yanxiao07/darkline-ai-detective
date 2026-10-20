import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`an inferred time window can challenge testimony and preserve the revised account at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    const started = await request.post('/api/cases/tutorial_001/investigate')
    const { investigation_id: id } = await started.json()
    for (const clue of ['tut_clue_04', 'tut_clue_05', 'tut_clue_06']) {
      expect((await request.post(`/api/investigations/${id}/clues?clue_id=${clue}&analyze=false`)).ok()).toBeTruthy()
    }
    await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
    const openChat = async () => {
      const tile = page.locator('.dt-site-tile').filter({ hasText: '微信' })
      await tile.waitFor()
      const briefing = page.getByRole('button', { name: '继续调查', exact: true })
      if (await briefing.isVisible()) await briefing.click()
      await tile.click()
      await page.getByRole('button', { name: '通讯录', exact: true }).click()
      await page.getByRole('button', { name: '与张伟对话', exact: true }).click()
    }
    await page.goto(`/case/tutorial_001?investigation=${id}`)
    await openChat()
    const panel = page.getByRole('region', { name: '张伟的调查对话', exact: true })
    await panel.getByRole('button', { name: '选择证据', exact: true }).click()
    await expect(panel.getByRole('checkbox', { name: '举证 十分钟的作案窗口', exact: true })).toHaveCount(0)
    await panel.getByRole('checkbox', { name: '举证 张伟的朋友圈', exact: true }).check()
    await panel.getByRole('checkbox', { name: '举证 张伟的银行流水', exact: true }).check()
    await panel.getByRole('textbox', { name: '给张伟发消息', exact: true }).fill('这笔一万元回款是怎么来的？请解释资金来源。')
    await panel.getByRole('button', { name: '发送', exact: true }).click()
    await expect(panel.locator('.wc-reply').last()).toContainText('自己知道的事')
    expect((await (await request.get(`/api/investigations/${id}`)).json()).discovered_clue_ids).not.toContain('tut_clue_12')

    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await page.getByRole('button', { name: '联想推理', exact: true }).click()
    for (const title of ['张伟的朋友圈', '现场勘查报告']) {
      await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
    }
    await page.getByRole('button', { name: '开始联想', exact: true }).click()
    await expect(page.getByRole('dialog').getByRole('heading', { name: '十分钟的作案窗口', exact: true })).toBeVisible()
    await page.getByRole('dialog').getByRole('button', { name: '继续推理', exact: true }).click()
    await page.getByRole('button', { name: '返回调查', exact: true }).click()
    await openChat()
    await panel.getByRole('button', { name: '选择证据', exact: true }).click()
    await panel.getByRole('checkbox', { name: '举证 十分钟的作案窗口', exact: true }).check()
    await panel.getByRole('checkbox', { name: '举证 张伟的银行流水', exact: true }).check()
    await expect(panel.getByText('推理线索', { exact: true })).toBeVisible()
    await panel.getByRole('textbox', { name: '给张伟发消息', exact: true }).fill('这笔一万元回款是怎么来的？请解释资金来源。')
    await panel.getByRole('button', { name: '发送', exact: true }).click()
    await expect(panel.locator('.wc-reply').last()).toContainText('确实是处理一台二手电脑拿到的钱')
    await expect(page.locator('.dt-sidebar-count').first()).toHaveText('5/12')
    await page.screenshot({ path: `test-results/preview-followup-${width}.png` })
    await page.reload()
    await page.getByRole('button', { name: '通讯录', exact: true }).click()
    await page.getByRole('button', { name: '与张伟对话', exact: true }).click()
    await expect(panel.getByRole('status')).toContainText('补充证词 · 已记录')
    await expect(panel.getByRole('button', { name: '查看线索 张伟的补充证词', exact: true })).toHaveCount(0)
    const progress = await (await request.get(`/api/investigations/${id}`)).json()
    expect(progress.discovered_clue_ids.filter((clue: string) => clue === 'tut_clue_12')).toHaveLength(1)
    await page.getByRole('button', { name: '线索墙', exact: true }).click()
    await expect(page.getByRole('button', { name: '线索卡 回款来源的改口', exact: true })).toBeVisible()
  })
}
