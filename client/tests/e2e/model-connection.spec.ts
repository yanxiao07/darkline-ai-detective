import { expect, test } from '@playwright/test'

const configuration = () => ({
  llm: { base_url: 'https://relay.example/v1', api_key: '__MASKED__:abc...xyz', model: 'vendor/new-model-id',
    temperature: 0.85, max_tokens: 4096, compatibility_mode: 'legacy', extra_body: {} },
  informant: { name: '老鬼', personality: '本地配置测试', reliability: 0.7 },
  image_llm: { enabled: false, api_key: '', base_url: '', model: '', size: '1024x1024' },
  pexels: { enabled: false, api_key: '' },
})

for (const width of [320, 768, 1024, 1440]) {
  test(`model connection supports discovery and arbitrary IDs at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 950 })
    const state = configuration()
    let discoveries = 0
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.route('**/api/settings', async route => {
      if (route.request().method() === 'PUT') {
        Object.assign(state, route.request().postDataJSON())
        return route.fulfill({ json: { success: true } })
      }
      return route.fulfill({ json: state })
    })
    await page.route('**/api/settings/models', async route => {
      discoveries++
      expect(route.request().postDataJSON().base_url).toBe('https://relay.example/v1')
      return route.fulfill({ json: { models: ['vendor/discovered-id', 'vendor/other-model'], truncated: false } })
    })
    await page.goto('/settings')
    const model = page.getByLabel('模型 ID', { exact: true })
    await expect(model).toHaveValue('vendor/new-model-id')
    await expect(page.getByLabel('Base URL', { exact: true })).toBeVisible()
    await expect(page.getByText('使用自定义模型 ID', { exact: true })).toHaveCount(0)
    expect(discoveries).toBe(0)
    await page.getByRole('button', { name: '获取模型列表', exact: true }).click()
    await expect(page.getByRole('status').filter({ hasText: '已获取 2 个模型' })).toBeVisible()
    await expect(model).toHaveValue('vendor/new-model-id')
    expect(await page.locator('#connection-models option').count()).toBe(2)
    await model.fill('future-provider/model-v99')
    await page.getByRole('button', { name: '保存设置', exact: true }).click()
    await page.reload()
    await expect(model).toHaveValue('future-provider/model-v99')
    expect(state.llm.compatibility_mode).toBe('legacy')
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(false)
    await page.screenshot({ path: `test-results/model-connection-${width}.png`, fullPage: true })
    expect(errors).toEqual([])
  })
}

test('unsupported discovery keeps manual entry and changing endpoint clears the masked key', async ({ page }) => {
  await page.route('**/api/settings', route => route.fulfill({ json: configuration() }))
  await page.route('**/api/settings/models', route => route.fulfill({ status: 502,
    json: { detail: '获取模型列表失败（HTTP 404），仍可手动填写模型 ID。' } }))
  await page.goto('/settings')
  await page.getByRole('button', { name: '获取模型列表', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('仍可手动填写模型 ID')
  await page.getByLabel('模型 ID', { exact: true }).fill('manual-model')
  await page.getByLabel('Base URL', { exact: true }).fill('https://different.example/v1')
  await expect(page.getByLabel('API Key', { exact: true })).toHaveValue('')
  await expect(page.getByLabel('模型 ID', { exact: true })).toHaveValue('manual-model')
})

test('a delayed model list cannot populate a changed connection', async ({ page }) => {
  await page.route('**/api/settings', route => route.fulfill({ json: configuration() }))
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/settings/models', async route => {
    await pending
    await route.fulfill({ json: { models: ['stale-model'], truncated: false } })
  })
  await page.goto('/settings')
  await page.getByRole('button', { name: '获取模型列表', exact: true }).click()
  await page.getByLabel('Base URL', { exact: true }).fill('https://different.example/v1')
  release()
  await expect(page.getByRole('button', { name: '获取模型列表', exact: true })).toBeEnabled()
  await expect(page.locator('#connection-models option')).toHaveCount(0)
  await expect(page.getByText(/已获取.*个模型/)).toHaveCount(0)
})

test('failed settings load cannot expose a default form that overwrites saved configuration', async ({ page }) => {
  await page.route('**/api/settings', route => route.fulfill({ status: 503, json: { detail: '暂时无法读取配置' } }))
  await page.goto('/settings')
  await expect(page.getByRole('alert')).toContainText('暂时无法读取配置')
  await expect(page.getByRole('button', { name: '保存设置', exact: true })).toHaveCount(0)
})
