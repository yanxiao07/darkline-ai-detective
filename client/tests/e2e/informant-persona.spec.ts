import { expect, test } from '@playwright/test'

for (const width of [390, 1440]) {
  test(`saved informant appears throughout investigation assistance at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 950 })
    const settings = {
      llm: { base_url: 'https://relay.example/v1', model: 'model-id', api_key: '',
        temperature: 0.85, max_tokens: 4096, compatibility_mode: 'auto', extra_body: {} },
      informant: { name: '老鬼', personality: '情报贩子', reliability: 0.7 },
      image_llm: { enabled: false, api_key: '', base_url: '', model: '', size: '1024x1024' },
      pexels: { enabled: false, api_key: '' },
    }
    await page.route('**/api/settings', async route => {
      if (route.request().method() === 'PUT') {
        Object.assign(settings, route.request().postDataJSON())
        return route.fulfill({ json: { success: true } })
      }
      return route.fulfill({ json: settings })
    })
    await page.route('**/api/settings/informant', route => route.fulfill({ json: settings.informant }))
    await page.goto('/settings')
    await page.getByLabel('角色名', { exact: true }).fill('沈医生')
    await page.getByLabel('性格描述', { exact: true }).fill('退休法医，严谨核对证据，不凭空猜测。')
    await page.getByRole('button', { name: '保存设置', exact: true }).click()
    await expect(page.getByText('已保存', { exact: true })).toBeVisible()
    const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
    await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
    await page.goto(`/case/tutorial_001?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.getByRole('tab', { name: '提示', exact: true }).click()
    const pane = page.locator('.dt-assist-pane')
    await expect(pane.getByText('线人 · 沈医生', { exact: true })).toBeVisible()
    await expect(pane).toContainText('退休法医，严谨核对证据')
    await expect(pane).not.toContainText('老鬼')
    await expect(pane.getByPlaceholder('想问沈医生什么...')).toBeVisible()
    await page.route('**/api/investigations/*/assist?*', route => route.fulfill({ status: 503, json: { detail: 'offline' } }))
    await pane.getByRole('button', { name: '时间对得上吗？', exact: true }).click()
    await expect(pane).toContainText('沈医生暂时未能回复')
    await page.screenshot({ path: `../.local/tmp/ui-persona-media/informant-persona-${width}.png` })
    await page.reload()
    await page.getByRole('tab', { name: '提示', exact: true }).click()
    await expect(pane).toContainText('线人 · 沈医生')
  })
}
