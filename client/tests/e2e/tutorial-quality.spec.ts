import { expect, test } from '@playwright/test'

test('all ten tutorial images are available before investigation without generation requests', async ({ page, request }) => {
  const tutorial = await (await request.get('/api/cases/tutorial_001')).json()
  const urls = new Set<string>([
    ...tutorial.scene_images.map((image: { url: string }) => image.url),
    ...tutorial.characters.map((person: { portrait_url: string }) => person.portrait_url),
    ...tutorial.sites.flatMap((site: { content_blocks: Array<{ metadata: { image_url?: string } }> }) =>
      site.content_blocks.map(block => block.metadata.image_url).filter(Boolean)),
  ])
  expect(urls.size).toBe(10)
  for (const url of urls) {
    expect(url).toContain('_v2.png')
    const image = await request.get(url)
    expect(image.ok()).toBe(true)
    expect(image.headers()['content-type']).toContain('image/png')
    expect((await image.body()).subarray(1, 4).toString()).toBe('PNG')
  }
  const generationCalls: string[] = []
  page.on('request', request => { if (/images\/retry|generate/.test(request.url()) && request.method() === 'POST') generationCalls.push(request.url()) })
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await expect(page.locator('img[src$="scene_cafe_v2.png"]')).toBeVisible()
  await expect.poll(() => page.locator('img[src$="scene_cafe_v2.png"]').evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true)
  expect(generationCalls).toEqual([])
})

test('the tutorial exposes an independently readable device receipt beside the actual bank transaction', async ({ page, request }) => {
  const { investigation_id: id } = await (await request.post('/api/cases/tutorial_001/investigate')).json()
  await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
  await page.goto(`/case/tutorial_001?investigation=${id}`)
  await page.getByRole('button', { name: '继续调查', exact: true }).click()
  await page.locator('.dt-site-tile').filter({ hasText: '网上银行' }).click()
  const receipt = page.getByRole('group', { name: '交易关联凭据', exact: true })
  await expect(receipt).toBeVisible()
  await receipt.getByText('查看电子回单与验机凭据', { exact: true }).click()
  for (const value of ['SG14-2023-0816', 'RC2403121720', '3月12日17:20', '3月13日09:18', '实名卖家：张伟']) {
    await expect(receipt).toContainText(value)
  }
  await expect(page.getByRole('cell', { name: /订单RC2403121720回款/ })).toBeVisible()
})
