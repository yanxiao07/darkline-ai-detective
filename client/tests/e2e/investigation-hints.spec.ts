import { expect, test } from '@playwright/test'

test('offline directions preserve an expired legacy investigation and repeated reasoning can be replayed', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await request.put(`/api/investigations/${id}/workspace`, { data: { reasoning_deadline: 1 } })
  for (const clue of ['tut_clue_04', 'tut_clue_05']) {
    await request.post(`/api/investigations/${id}/clues?clue_id=${clue}&analyze=false`)
  }
  await request.post(`/api/investigations/${id}/deduce`, { data: { clue_ids: ['tut_clue_04', 'tut_clue_05'] } })
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001/board?investigation=${id}`)
  await page.getByRole('button', { name: '联想推理', exact: true }).click()
  for (const title of ['张伟的朋友圈', '现场勘查报告']) {
    await page.getByRole('button', { name: `选择线索 ${title}`, exact: true }).click()
  }
  await page.getByRole('button', { name: '开始联想', exact: true }).click()
  await expect(page.getByRole('dialog').getByRole('heading', { name: '十分钟的作案窗口', exact: true })).toBeVisible()
  await page.getByRole('dialog').getByRole('button', { name: '返回推理板' }).click()
  await expect(page.getByText('已选 2 / 3 条线索', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '返回调查', exact: true }).click()
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.getByRole('tab', { name: '提示', exact: true }).click()
  const hints = page.getByRole('region', { name: '调查提示', exact: true })
  for (let index = 0; index < 3; index++) {
    await hints.getByRole('button', { name: '下一步提示（离线）', exact: true }).click()
    await expect(hints.getByRole('status')).not.toBeEmpty()
    await expect(hints.getByRole('status')).not.toContainText('销赃时间闭环')
  }
  await page.getByRole('button', { name: '提交推理', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '提交推理', exact: true })
  await dialog.getByLabel('责任人物').selectOption({ label: '张伟' })
  await dialog.getByRole('button', { name: '提交推理', exact: true }).click()
  await expect(dialog.getByText('推理尚未闭合', { exact: true })).toBeVisible()
  const saved = await (await request.get(`/api/investigations/${id}`)).json()
  expect(saved.hint_count).toBe(3)
  expect(saved.theories).toHaveLength(1)
  expect(saved.theories[0].case_solved).toBe(false)
})
