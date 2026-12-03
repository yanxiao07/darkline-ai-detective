import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`generation failure stays readable and retryable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    let attempts = 0
    await page.route('**/api/cases', async route => {
      if (route.request().method() !== 'POST') return route.continue()
      attempts++
      await route.fulfill({ status: 502, json: { detail: {
        stage: attempts === 3 ? 'generating' : 'validating',
        failed_step: 'clues:retry', run_id: '667adfb72bbe4af29142a39d8bc276d7',
        failure_code: ['clue_output_incomplete', 'clue_output_format', 'model_request_timeout'][attempts - 1],
        message: 'PRIVATE_AUTHOR', rejected_outputs: [{ text: 'PRIVATE_AUTHOR' }],
      } } })
    })
    await page.goto('/')
    await page.getByRole('button', { name: '新建', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '建立一份新案卷' })
    const generate = dialog.getByRole('button', { name: '开始生成案件', exact: true })
    await generate.click()
    const alert = dialog.getByRole('alert')
    await expect(alert).toContainText('线索草稿的 JSON 不完整')
    await expect(alert).toContainText('667adfb72bbe4af29142a39d8bc276d7')
    await expect(dialog).not.toContainText('PRIVATE_AUTHOR')
    await expect(generate).toBeEnabled()
    expect(await alert.evaluate(node => node.scrollWidth > node.clientWidth + 1)).toBe(false)
    await generate.click()
    await expect(alert).toContainText('线索草稿格式不符合约定')
    await expect(generate).toBeEnabled()
    await generate.click()
    await expect(alert).toContainText('等待模型响应超时')
    await expect(alert).toContainText('667adfb72bbe4af29142a39d8bc276d7')
    await expect(generate).toBeEnabled()
    expect(attempts).toBe(3)
    await page.screenshot({ path: `test-results/generation-failure-${width}.png` })
  })
}


test('refresh reconnects to the saved run without another generation', async ({ page }) => {
  const id = 'a'.repeat(32)
  let starts = 0
  await page.addInitScript(key => sessionStorage.setItem('darkline.generationRun', key), id)
  await page.route('**/api/cases', route => {
    if (route.request().method() === 'POST') starts++
    return route.continue()
  })
  await page.route(`**/api/cases/generation-runs/${id}`, route => route.fulfill({ json: {
    status: 'running', writer_active: true, resumable: true, step: 'clues:sources',
    completed_stages: ['skeleton', 'characters', 'timeline'], case_id: null,
    usage: { known_total_tokens: 12345, unknown_usage_calls: 1 },
  } }))
  await page.goto('/')
  await expect(page.getByRole('dialog')).toContainText('已完成 3/7')
  await page.reload()
  await expect(page.getByRole('dialog')).toContainText('12345 token')
  expect(starts).toBe(0)
})


test('a failed progress poll keeps a paid run attached until its state is known', async ({ page }) => {
  const id = 'f'.repeat(32)
  await page.addInitScript(key => sessionStorage.setItem('darkline.generationRun', key), id)
  let online = false
  await page.route(`**/api/cases/generation-runs/${id}`, route => online
    ? route.fulfill({ json: { status: 'running', writer_active: false, resumable: true, step: 'timeline',
          completed_stages: ['skeleton', 'characters'], case_id: null,
          usage: { known_total_tokens: 100, unknown_usage_calls: 0 } } })
    : route.abort())
  await page.goto('/')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('等待重新连接')
  await expect(dialog.getByRole('button', { name: '正在整理案卷...' })).toBeDisabled()
  await expect(dialog.getByRole('button', { name: /继续此任务/ })).toHaveCount(0)
  online = true
  await expect(dialog.getByRole('button', { name: /继续此任务/ })).toBeEnabled()
})
