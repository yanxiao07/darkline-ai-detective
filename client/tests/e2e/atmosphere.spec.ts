import { test, expect } from '@playwright/test'
import { mkdirSync, writeFileSync } from 'node:fs'

test('original score renders audible, finite samples without clipping', async ({ page }) => {
  await page.goto('/')
  const result = await page.evaluate(async () => {
    const path = '/src/services/proceduralScore.ts'
    const { createProceduralScore } = await import(path)
    const context = new OfflineAudioContext(2, 28 * 22050, 22050)
    const gain = context.createGain()
    gain.gain.value = 0.7
    gain.connect(context.destination)
    const score = createProceduralScore(context, gain)
    score.setScene('snowbound')
    score.schedule(28)
    const buffer = await context.startRendering()
    let peak = 0
    let energy = 0
    const channels = [buffer.getChannelData(0), buffer.getChannelData(1)]
    const data = new Uint8Array(44 + buffer.length * 4)
    const view = new DataView(data.buffer)
    const text = (offset: number, value: string) => [...value].forEach((letter, i) => view.setUint8(offset + i, letter.charCodeAt(0)))
    text(0, 'RIFF'); view.setUint32(4, data.length - 8, true); text(8, 'WAVE'); text(12, 'fmt ')
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 2, true)
    view.setUint32(24, buffer.sampleRate, true); view.setUint32(28, buffer.sampleRate * 4, true)
    view.setUint16(32, 4, true); view.setUint16(34, 16, true); text(36, 'data'); view.setUint32(40, data.length - 44, true)
    for (let i = 0; i < buffer.length; i++) {
      const fade = Math.min(1, (buffer.length - i) / (buffer.sampleRate * 4))
      for (let channel = 0; channel < 2; channel++) {
        const value = channels[channel][i] * fade
        if (!Number.isFinite(value)) throw new Error('invalid audio sample')
        peak = Math.max(peak, Math.abs(value))
        energy += value * value
        view.setInt16(44 + i * 4 + channel * 2, Math.round(Math.max(-1, Math.min(1, value)) * 32767), true)
      }
    }
    score.stop()
    let binary = ''
    for (let i = 0; i < data.length; i += 8192) binary += String.fromCharCode(...data.subarray(i, i + 8192))
    return { peak, rms: Math.sqrt(energy / (buffer.length * 2)), wav: btoa(binary) }
  })
  expect(result.peak).toBeLessThan(0.95)
  expect(result.rms).toBeGreaterThan(0.005)
  if (process.env.CAPTURE_ATMOSPHERE === '1') {
    mkdirSync('../docs/audio', { recursive: true })
    writeFileSync('../docs/audio/snowbound-score-preview.wav', Buffer.from(result.wav, 'base64'))
  }
})

test('settings offer music and environment controls separately', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/settings')
  await expect(page.getByRole('radio', { name: /暗线 · 缓慢悬疑/ })).toBeVisible()
  await page.getByLabel(/总音量/).fill('0.25')
  await page.getByLabel(/操作音效/).fill('0.12')
  await page.getByLabel(/播放案件环境声/).uncheck()
  await page.reload()
  await expect(page.getByLabel(/总音量/)).toHaveValue('0.25')
  await expect(page.getByLabel(/操作音效/)).toHaveValue('0.12')
  await expect(page.getByLabel(/播放案件环境声/)).not.toBeChecked()
  expect(errors).toEqual([])
})

test('snowbound investigation requires the contradictory records before questioning', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/atmosphere')
  await expect(page.getByRole('heading', { name: '雪线旅馆' })).toBeVisible()
  if (process.env.CAPTURE_ATMOSPHERE === '1') {
    await page.getByRole('button', { name: '暂停画面' }).click()
    await expect.poll(() => page.getByRole('img', { name: '雪夜中孤立的山间旅馆' }).evaluate(image => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
    await page.screenshot({ path: '../docs/screenshots/17-snowbound-preview.png', fullPage: true })
  }
  await expect(page.getByRole('button', { name: '追问前台' })).toBeDisabled()
  await page.getByRole('button', { name: '监控归档' }).click()
  await page.getByRole('button', { name: '加入举证' }).click()
  await page.getByRole('button', { name: '道路通告' }).click()
  await page.getByRole('button', { name: '加入举证' }).click()
  await page.getByRole('button', { name: '追问前台' }).click()
  await expect(page.getByRole('status')).toContainText('这两份资料还没有指出')
  await expect(page.getByText('前台补充证词', { exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '撤下：道路通告' }).click()
  await page.getByRole('button', { name: '供电日志' }).click()
  await page.getByRole('button', { name: '加入举证' }).click()
  await page.getByRole('button', { name: '追问前台' }).click()
  await expect(page.getByText('前台补充证词', { exact: true })).toBeVisible()
  await expect(page.getByRole('status')).toContainText('补充证词已归档')
  if (process.env.CAPTURE_ATMOSPHERE === '1') await page.screenshot({ path: '../docs/screenshots/18-evidence-questioning.png', fullPage: true })
  await page.getByRole('button', { name: '重新调查' }).click()
  await expect(page.getByText('前台补充证词', { exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: '追问前台' })).toBeDisabled()
  expect(errors).toEqual([])
})

test('snowbound preview supports small screens, paused motion and unavailable audio', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.addInitScript(() => {
    window.AudioContext = class { constructor() { throw new Error('unavailable') } } as unknown as typeof AudioContext
  })
  await page.goto('/atmosphere')
  await expect(page.getByRole('heading', { name: '雪线旅馆' })).toBeVisible()
  await page.getByRole('button', { name: '暂停画面' }).click()
  await expect(page.locator('.snowbound-art.is-active')).toHaveCSS('animation-play-state', 'paused')
  await page.getByRole('button', { name: '开启声音' }).click()
  await expect(page.getByRole('status')).toContainText('无法开启声音')
  await expect(page.getByRole('alert')).toContainText('无法开启声音')
  await page.getByRole('button', { name: '开启声音' }).click()
  await expect(page.getByRole('button', { name: '开启声音' })).toBeEnabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('button', { name: '走廊' }).click()
  await expect(page.getByRole('img', { name: '雪光照进空走廊' })).toBeVisible()
  await expect.poll(() => page.getByRole('img', { name: '雪光照进空走廊' }).evaluate(image => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  if (process.env.CAPTURE_ATMOSPHERE === '1') await page.screenshot({ path: '../docs/screenshots/19-mobile-snowbound.png', fullPage: true })
  await page.getByRole('link', { name: '返回档案室' }).click()
  await expect(page.getByRole('button', { name: '雪线旅馆 · 氛围试玩' })).toBeVisible()
})

test('preview sound starts on demand and can be stopped without restarting music on environment change', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.addInitScript(() => {
    const OriginalContext = window.AudioContext
    let contexts = 0
    let voices = 0
    Object.defineProperty(window, '__previewAudio', { get: () => ({ contexts, voices }) })
    window.AudioContext = class extends OriginalContext {
      constructor(options?: AudioContextOptions) { super(options); contexts++ }
      createOscillator() { voices++; return super.createOscillator() }
    }
  })
  await page.goto('/atmosphere')
  expect(await page.evaluate(() => Reflect.get(window, '__previewAudio').contexts)).toBe(0)
  await page.getByRole('button', { name: '开启声音' }).click()
  await expect(page.getByRole('button', { name: '关闭声音' })).toBeVisible()
  const counts = await page.evaluate(() => Reflect.get(window, '__previewAudio'))
  expect(counts.contexts).toBe(1)
  expect(counts.voices).toBeGreaterThan(0)
  await page.getByLabel('窗外风声').uncheck()
  expect(await page.evaluate(() => Reflect.get(window, '__previewAudio'))).toEqual(counts)
  await page.getByRole('button', { name: '全部静音' }).click()
  await expect(page.getByRole('button', { name: '取消静音' })).toBeVisible()
  await page.getByRole('button', { name: '关闭声音' }).click()
  await expect(page.getByRole('button', { name: '开启声音' })).toBeVisible()
  expect(errors).toEqual([])
})
