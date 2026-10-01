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
