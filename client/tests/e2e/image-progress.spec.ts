import { expect, test } from '@playwright/test'
import type { Case } from '../../src/types'

const caseId = 'test_archive_integrity'
const caseRoute = /\/api\/cases\/test_archive_integrity(?:\?.*)?$/
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=', 'base64')

for (const width of [320, 390, 768, 1440]) {
  test(`source pictures appear after completion without reopening the site at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    const { investigation_id: id } = await (await request.post(`/api/cases/${caseId}/investigate`)).json()
    const initial: Case = await (await request.get(`/api/cases/${caseId}?investigation_id=${id}`)).json()
    const source = await (await request.get(`/api/sites/${id}/social`)).json()
    const site = initial.sites.find(item => item.site_type === 'social')!
    const block = site.content_blocks.find(item => item.metadata.has_image === 'true' || item.metadata.image_url)!
    delete block.metadata.image_url
    source.content_blocks.find((item: { id: string }) => item.id === block.id).metadata.image_url = ''
    initial.image_generation = { revision: 1, status: 'running', total: 1, completed: 0, failed: 0, tasks: [] }
    const done = structuredClone(initial)
    done.image_generation = { ...initial.image_generation, revision: 3, status: 'completed', completed: 1 }
    done.sites.find(item => item.site_type === 'social')!.content_blocks.find(item => item.id === block.id)!.metadata.image_url = '/media/new-record.png'
    let finished = false
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.route(caseRoute, route => route.fulfill({ json: finished ? done : initial }))
    await page.route(`**/api/sites/${id}/social`, route => route.fulfill({ json: source }))
    await page.route('**/media/new-record.png', route => route.fulfill({ contentType: 'image/png', body: png }))
    await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
    await page.goto(`/case/${caseId}?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '新浪微博' }).click()
    await expect(page.getByText('图片暂未就绪', { exact: true }).first()).toBeVisible()
    finished = true
    await expect(page.locator('img[src="/media/new-record.png"]').first()).toBeVisible()
    const bounds = await page.locator('img[src="/media/new-record.png"]').first().boundingBox()
    expect(bounds!.width).toBeGreaterThan(120)
    expect(bounds!.x).toBeGreaterThanOrEqual(0)
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width)
    if (width === 320) await page.screenshot({ path: 'test-results/image-progress-mobile.png' })
    expect(errors).toEqual([])
  })

  test(`an older retry response cannot restore a finished progress panel at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 })
    const { investigation_id: id } = await (await request.post(`/api/cases/${caseId}/investigate`)).json()
    const initial: Case = await (await request.get(`/api/cases/${caseId}?investigation_id=${id}`)).json()
    initial.image_generation = { revision: 1, status: 'running', total: 2, completed: 0, failed: 1, tasks: [] }
    const done = { ...initial, image_generation: { ...initial.image_generation, revision: 5, status: 'completed', completed: 2, failed: 0 } }
    let latest = false
    let retryStarted = false
    let release!: () => void
    const gate = new Promise<void>(resolve => { release = resolve })
    await page.route(caseRoute, route => route.fulfill({ json: latest ? done : initial }))
    await page.route(`**/api/cases/${caseId}/images/retry`, async route => {
      retryStarted = true
      await gate
      await route.fulfill({ json: { queued: true, image_generation: { ...initial.image_generation, revision: 2 } } })
    })
    await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
    await page.goto(`/case/${caseId}?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await expect(page.locator('.dt-image-generation-status')).toBeVisible()
    await page.getByRole('button', { name: '重试 1 张' }).click()
    await expect.poll(() => retryStarted).toBe(true)
    try {
      latest = true
      await expect(page.locator('.dt-image-generation-status')).toHaveCount(0)
      const response = page.waitForResponse(`**/api/cases/${caseId}/images/retry`)
      release()
      await (await response).finished()
      // Let the completed fetch's JSON and React update flush before observing.
      await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
      await expect(page.locator('.dt-image-generation-status')).toHaveCount(0)
    } finally { release() }
  })
}
