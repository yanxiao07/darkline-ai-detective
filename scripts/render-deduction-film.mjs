import { chromium } from '../client/node_modules/@playwright/test/index.mjs'
import { readFile, writeFile, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
import { spawnSync } from 'node:child_process'

const root = fileURLToPath(new URL('../', import.meta.url))
const output = resolve(root, 'client/public/video')
const ffmpeg = process.argv[2]
if (!ffmpeg) throw new Error('Pass the local FFmpeg executable to encode the MP4 delivery file.')
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ args: ['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setContent(await readFile(resolve(root, 'scripts/deduction-film-scene.html'), 'utf8'))
  const image = await readFile(resolve(root, 'client/public/assets/evidence/association-desk-v2.png'))
  await page.evaluate(url => window.initialize(url), `data:image/png;base64,${image.toString('base64')}`)
  for (const time of [1, 4, 8]) {
    await page.evaluate(t => window.render(t), time)
    await page.locator('canvas').screenshot({ path: resolve(output, `deduction-frame-${time}.png`) })
  }
  const bytes = await page.evaluate(() => window.record())
  if (errors.length) throw new Error(errors.join('\n'))
  await writeFile(resolve(output, 'deduction-reveal-v1.webm'), Buffer.from(bytes, 'base64'))
} finally { await browser.close() }
const result = spawnSync(ffmpeg, ['-y', '-i', resolve(output, 'deduction-reveal-v1.webm'), '-c:v', 'libx264', '-preset', 'slow', '-crf', '22', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', resolve(output, 'deduction-reveal-v1.mp4')], { stdio: 'inherit' })
if (result.status !== 0) throw new Error('Video encoding failed')
console.log(`Rendered film: ${output}`)
