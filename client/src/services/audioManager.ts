/**
 * 场景化音频管理器 — Web Audio API 程序化生成
 * ==========================================
 *
 * 持续的原创程序配乐、可选文件曲目和独立环境层。
 * 支持大厅/调查/站点/结案 BGM，按钮/线索/推理等短音效。
 */
import type { SiteType } from '../types'
import { createProceduralScore, type ScoreScene } from './proceduralScore'

type UiSoundKind =
  | 'button' | 'open-site' | 'close-site' | 'discover-clue' | 'record-clue'
  | 'pin-clue' | 'connect' | 'disconnect' | 'submit' | 'success' | 'fail'

let ctx: AudioContext | null = null
let masterGain: GainNode | null = null
let bgmGain: GainNode | null = null
let sfxGain: GainNode | null = null
let currentNodes: AudioNode[] = []
let timers: number[] = []
let isMuted = false
let masterVolume = 0.16
let sfxVolume = 0.22
const sampledEffects = new Map<HTMLAudioElement, number>()

try {
  isMuted = localStorage.getItem('audio_muted') === 'true'
  masterVolume = Number(localStorage.getItem('audio_master_volume') || masterVolume)
  sfxVolume = Number(localStorage.getItem('audio_sfx_volume') || sfxVolume)
} catch { /* ignore */ }

function getCtx(): AudioContext | null {
  if (!ctx) {
    try { ctx = new AudioContext() } catch { return null }
    masterGain = ctx.createGain()
    bgmGain = ctx.createGain()
    sfxGain = ctx.createGain()
    masterGain.gain.value = isMuted ? 0 : masterVolume
    bgmGain.gain.value = 1
    sfxGain.gain.value = sfxVolume
    bgmGain.connect(masterGain)
    sfxGain.connect(masterGain)
    masterGain.connect(ctx.destination)
  }
  if (ctx.state === 'suspended' && (typeof navigator === 'undefined' || navigator.userActivation?.isActive)) {
    void ctx.resume().catch(() => {})
  }
  return ctx
}

function addTimer(id: number) { timers.push(id); return id }

function stopSceneNodes() {
  score?.stop()
  score = null
  timers.forEach(id => clearInterval(id))
  timers = []
  currentNodes.forEach(n => {
    try { (n as unknown as { stop?: () => void }).stop?.() } catch { /* ignore */ }
    try { n.disconnect() } catch { /* ignore */ }
  })
  currentNodes = []
}

function stopAll() {
  sampledEffects.forEach((_level, effect) => effect.pause())
  sampledEffects.clear()
  stopRainAudio()
  stopWindLayer()
  stopBgmAudio()
  stopSceneNodes()
}

function pulse(audioCtx: AudioContext, freq: number, vol: number, dur: number, dest: AudioNode = sfxGain!) {
  const osc = audioCtx.createOscillator()
  const gain = audioCtx.createGain()
  osc.type = 'sine'
  osc.frequency.value = freq
  gain.gain.setValueAtTime(vol, audioCtx.currentTime)
  gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur)
  osc.connect(gain)
  gain.connect(dest)
  osc.start()
  osc.stop(audioCtx.currentTime + dur)
  currentNodes.push(osc, gain)
  osc.onended = () => {
    osc.disconnect()
    gain.disconnect()
    currentNodes = currentNodes.filter(node => node !== osc && node !== gain)
  }
}


/* ── 背景音乐偏好 ──────────────────────────────────────────────
 * 'scene'          原创缓慢悬疑（默认）：跨场景持续，音色随场景变化
 * 'horror'         阴森谜案 — "Loopable Horror Ambiance" (qubodup, CC BY 3.0, OpenGameArt)
 * 'dark'           深夜惊悚 — "Ambient Horror" (CC0, OpenGameArt)
 * 'investigations' 悬疑调查 — Kevin MacLeod "Investigations" (CC BY 4.0, incompetech.com)
 * 'thinking'       沉思推演 — Kevin MacLeod "Thinking Music" (CC BY 4.0)
 * 'off'            关闭背景音乐（UI 音效不受影响）
 */
export type BgmPreference =
  | 'scene' | 'horror' | 'dark' | 'investigations' | 'thinking' | 'off'
  | `custom:${string}`

const BGM_PREFS: BgmPreference[] = ['scene', 'horror', 'dark', 'investigations', 'thinking', 'off']

const BGM_TRACKS: Record<Exclude<BgmPreference, 'scene' | 'off' | `custom:${string}`>, { file: string; title: string }> = {
  horror: { file: '/audio/horror-loop.mp3', title: 'Loopable Horror Ambiance' },
  dark: { file: '/audio/ambient-horror.ogg', title: 'Ambient Horror' },
  investigations: { file: '/audio/investigations.mp3', title: 'Investigations' },
  thinking: { file: '/audio/thinking-music.mp3', title: 'Thinking Music' },
}

// 自定义曲目：/api/audio/custom 列出 public/audio/custom 下的文件
export type CustomTrack = { file: string; label: string }

export async function fetchCustomTracks(): Promise<CustomTrack[]> {
  try {
    const res = await fetch('/api/audio/custom')
    if (!res.ok) return []
    const data = await res.json()
    return Array.isArray(data.tracks) ? data.tracks : []
  } catch {
    return []
  }
}

function resolveTrackFile(pref: BgmPreference): string | null {
  if (pref.startsWith('custom:')) return pref.slice('custom:'.length)
  return BGM_TRACKS[pref as Exclude<BgmPreference, 'scene' | 'off' | `custom:${string}`>]?.file ?? null
}

export function getBgmLabel(pref: BgmPreference): string | null {
  if (pref.startsWith('custom:')) {
    return pref.slice('custom:'.length).replace(/\.(mp3|m4a|ogg|wav|flac)$/i, '').replace(/[-_]/g, ' ')
  }
  return null
}

let bgmPref: BgmPreference = 'scene'
let currentScene: 'lobby' | 'investigation' | 'snowbound' | SiteType | null = null
let bgmAudio: HTMLAudioElement | null = null
let bgmFile: string | null = null

function stopBgmAudio(): void {
  if (bgmAudio) {
    bgmAudio.pause()
    bgmAudio.src = ''
    bgmAudio = null
  }
  bgmFile = null
}

function syncBgmAudioVolume(): void {
  if (bgmAudio) bgmAudio.volume = isMuted ? 0 : masterVolume
}

// 开源曲目：HTMLAudioElement 循环播放，音量跟随主音量与静音开关
function startFileTheme(theme: Exclude<BgmPreference, 'scene' | 'off'>): void {
  const file = resolveTrackFile(theme)
  if (file === bgmFile && bgmAudio) return
  stopAll()
  if (!file) return
  const audio = new Audio(file)
  audio.loop = true
  audio.volume = isMuted ? 0 : masterVolume
  bgmAudio = audio
  bgmFile = file
  audio.play().catch(() => {
    // 浏览器自动播放策略拦截：等待下一次用户手势触发的场景切换再试
  })
}

try {
  const saved = localStorage.getItem('audio_bgm') as BgmPreference | null
  if (saved && (BGM_PREFS.includes(saved) || saved.startsWith('custom:'))) bgmPref = saved
} catch { /* ignore */ }

export function getBgmPreference(): BgmPreference { return bgmPref }

export function setBgmPreference(pref: BgmPreference): void {
  bgmPref = pref
  try { localStorage.setItem('audio_bgm', pref) } catch { /* ignore */ }
  // 立即按新偏好重启当前场景的音乐
  startForScene(currentScene)
}

let score: ReturnType<typeof createProceduralScore> | null = null

function startScore(scene: ScoreScene): void {
  stopBgmAudio()
  const c = getCtx()
  if (!c) return
  if (!score) {
    score = createProceduralScore(c, bgmGain!)
    score.schedule()
    addTimer(window.setInterval(() => score?.schedule(), 1000))
  }
  score.setScene(scene)
}

function startForScene(scene: 'lobby' | 'investigation' | 'snowbound' | SiteType | null): void {
  if (!scene) { stopAll(); return }
  if (bgmPref === 'off') {
    stopBgmAudio()
    stopSceneNodes()
  } else if (bgmPref !== 'scene') {
    startFileTheme(bgmPref)
  } else startScore(scene === 'lobby' ? 'lobby' : scene === 'snowbound' ? 'snowbound' : 'investigation')
  syncEnvironment(scene)
}

function syncEnvironment(scene = currentScene): void {
  if (envEnabled && weather === 'rain' && scene === 'investigation') startRainLayer()
  else stopRainAudio()
  if (envEnabled && scene === 'snowbound') startWindLayer()
  else stopWindLayer()
}

export function playLobbyAmbient(): void {
  currentScene = 'lobby'
  startForScene(currentScene)
}

export function playInvestigationAmbient(profile: 'none' | 'rain' = 'none'): void {
  weather = profile
  currentScene = 'investigation'
  startForScene(currentScene)
}

export function playSiteAmbient(siteType: SiteType | null): void {
  currentScene = siteType
  startForScene(currentScene)
}

/** Explicitly started by the preview's sound button. Saved music choice is retained. */
export async function playSnowboundAmbient(): Promise<void> {
  currentScene = 'snowbound'
  startForScene(currentScene)
  const c = getCtx()
  if (!c) throw new Error('当前浏览器无法开启声音，可继续无声试玩。')
  await c.resume()
}

export function setAtmosphereTension(value: boolean): void { score?.setTension(value) }

let windNodes: AudioNode[] = []

function startWindLayer(): void {
  if (windNodes.length) return
  const c = getCtx()
  if (!c) return
  const buffer = c.createBuffer(1, c.sampleRate * 6, c.sampleRate)
  const samples = buffer.getChannelData(0)
  let previous = 0
  for (let i = 0; i < samples.length; i++) {
    previous = (previous + (Math.random() * 2 - 1) * 0.02) / 1.02
    samples[i] = previous * 3 * Math.sin(Math.PI * i / samples.length) ** 2
  }
  const source = c.createBufferSource()
  const filter = c.createBiquadFilter()
  const gain = c.createGain()
  source.buffer = buffer
  source.loop = true
  filter.type = 'lowpass'
  filter.frequency.value = 650
  gain.gain.value = 0.28
  source.connect(filter)
  filter.connect(gain)
  gain.connect(masterGain!)
  source.start()
  windNodes = [source, filter, gain]
}

function stopWindLayer(): void {
  windNodes.forEach(node => {
    try { (node as AudioScheduledSourceNode).stop?.() } catch { /* already stopped */ }
    node.disconnect()
  })
  windNodes = []
}

/* ── 环境音效（场景氛围层） ────────────────────────────────────
 * 雨声采样 + 各场景合成底噪。独立于背景音乐，可在侧栏开关。
 */
let weather: 'none' | 'rain' = 'none'
let envEnabled = true
let rainAudio: HTMLAudioElement | null = null

try {
  envEnabled = localStorage.getItem('audio_env') !== 'false'
} catch { /* ignore */ }

export function getEnvEnabled(): boolean { return envEnabled }

export function setEnvEnabled(enabled: boolean): void {
  envEnabled = enabled
  try { localStorage.setItem('audio_env', String(enabled)) } catch { /* ignore */ }
  syncEnvironment()
}

function stopRainAudio(): void {
  if (rainAudio) {
    rainAudio.pause()
    rainAudio.src = ''
    rainAudio = null
  }
}

function syncRainVolume(): void {
  if (rainAudio) rainAudio.volume = isMuted ? 0 : masterVolume * 0.55
}

// 雨声采样：雨夜案件的氛围底噪（CC0, OpenGameArt "Rain (loopable)"）
function startRainLayer(): void {
  if (rainAudio) return
  const audio = new Audio('/audio/sfx/rain.mp3')
  audio.loop = true
  audio.volume = isMuted ? 0 : masterVolume * 0.55
  rainAudio = audio
  audio.play().catch(() => { /* 自动播放策略拦截时静默 */ })
}

/* ── 文件音效（真实采样优先，合成兜底） ─────────────────────────
 * 翻页/纸张采样来自 OpenGameArt（CC0/CC-BY 社区音效）。
 */
const SFX_FILES: Partial<Record<UiSoundKind, string>> = {
  'open-site': '/audio/sfx/page-turn.wav',
  'close-site': '/audio/sfx/page-turn.wav',
  'discover-clue': '/audio/sfx/paper-crush.mp3',
  'record-clue': '/audio/sfx/paper-crush.mp3',
}

function playSfxFile(file: string, volume: number): void {
  const audio = new Audio(file)
  sampledEffects.set(audio, volume)
  syncSampledEffects()
  const release = () => sampledEffects.delete(audio)
  audio.addEventListener('ended', release, { once: true })
  audio.addEventListener('error', release, { once: true })
  audio.play().catch(release)
}

function syncSampledEffects(): void {
  sampledEffects.forEach((level, audio) => {
    audio.volume = isMuted ? 0 : Math.min(1, level * 2.2 * masterVolume / 0.16 * sfxVolume / 0.22)
  })
}

export function playUiSound(kind: UiSoundKind): void {
  if (isMuted) return
  const map: Record<UiSoundKind, [number, number, number][]> = {
    button: [[420, 0.035, 0.07]],
    'open-site': [[660, 0.035, 0.08], [990, 0.02, 0.11]],
    'close-site': [[320, 0.025, 0.08]],
    'discover-clue': [[520, 0.05, 0.08], [780, 0.035, 0.16], [1040, 0.025, 0.24]],
    'record-clue': [[440, 0.045, 0.08], [660, 0.025, 0.13]],
    'pin-clue': [[260, 0.06, 0.09]],
    connect: [[560, 0.035, 0.08], [720, 0.025, 0.12]],
    disconnect: [[260, 0.03, 0.09], [190, 0.02, 0.13]],
    submit: [[330, 0.035, 0.07], [440, 0.025, 0.13]],
    success: [[523, 0.04, 0.08], [659, 0.035, 0.15], [784, 0.03, 0.23]],
    fail: [[220, 0.04, 0.12], [165, 0.03, 0.20]],
  }
  const file = SFX_FILES[kind]
  if (file) {
    playSfxFile(file, map[kind][0][1])
    return
  }
  const c = getCtx()
  if (!c) return
  map[kind].forEach(([freq, vol, dur], i) => {
    const id = window.setTimeout(() => {
      timers = timers.filter(timer => timer !== id)
      if (ctx === c) pulse(c, freq, vol, dur)
    }, i * 70)
    addTimer(id)
  })
}

export function setVolume(volume: number, sfx = sfxVolume): void {
  masterVolume = Math.max(0, Math.min(1, volume))
  sfxVolume = Math.max(0, Math.min(1, sfx))
  try {
    localStorage.setItem('audio_master_volume', String(masterVolume))
    localStorage.setItem('audio_sfx_volume', String(sfxVolume))
  } catch { /* ignore */ }
  const c = getCtx()
  if (c) {
    masterGain?.gain.setTargetAtTime(isMuted ? 0 : masterVolume, c.currentTime, 0.1)
    sfxGain?.gain.setTargetAtTime(sfxVolume, c.currentTime, 0.1)
  }
  syncBgmAudioVolume()
  syncRainVolume()
  syncSampledEffects()
}

export function toggleMute(): boolean {
  isMuted = !isMuted
  try { localStorage.setItem('audio_muted', String(isMuted)) } catch { /* ignore */ }
  const c = getCtx()
  if (c) masterGain?.gain.setTargetAtTime(isMuted ? 0 : masterVolume, c.currentTime, 0.1)
  syncBgmAudioVolume()
  syncRainVolume()
  syncSampledEffects()
  return isMuted
}

export function getMuted(): boolean { return isMuted }

export function getVolumes() { return { master: masterVolume, effects: sfxVolume } }

export function unlockAudio(): void {
  if (ctx?.state === 'suspended') void ctx.resume().catch(() => {})
  if (bgmAudio?.paused) void bgmAudio.play().catch(() => {})
  if (rainAudio?.paused) void rainAudio.play().catch(() => {})
}

export function stopAllAudio(): void {
  stopAll()
  currentScene = null
  if (ctx) { void ctx.close().catch(() => {}); ctx = null; masterGain = null; bgmGain = null; sfxGain = null }
}
