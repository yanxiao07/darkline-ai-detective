/**
 * 场景化音频管理器 — Web Audio API 程序化生成
 * ==========================================
 *
 * 不依赖外部音频文件：用振荡器、噪声、滤波器合成 BGM 与 UI 音效。
 * 支持大厅/调查/站点/结案 BGM，按钮/线索/推理等短音效。
 */
import type { SiteType } from '../types'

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
  if (ctx.state === 'suspended') void ctx.resume().catch(() => {})
  return ctx
}

function addTimer(id: number) { timers.push(id); return id }

function stopSceneNodes() {
  timers.forEach(id => clearInterval(id))
  timers = []
  currentNodes.forEach(n => {
    try { (n as unknown as { stop?: () => void }).stop?.() } catch { /* ignore */ }
    try { n.disconnect() } catch { /* ignore */ }
  })
  currentNodes = []
}

function stopAll() {
  stopRainAudio()
  stopBgmAudio()
  stopSceneNodes()
}

function connectBgm(node: AudioNode) { node.connect(bgmGain!); currentNodes.push(node) }
function connectSfx(node: AudioNode) { node.connect(sfxGain!) }

/** 棕色噪声，比白噪声低沉。 */
function brownNoise(audioCtx: AudioContext, vol = 0.07, cutoff = 320): AudioNode {
  const bufferSize = 4096
  const buffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate)
  const data = buffer.getChannelData(0)
  let lastOut = 0
  for (let i = 0; i < bufferSize; i++) {
    const white = Math.random() * 2 - 1
    lastOut = (lastOut + 0.02 * white) / 1.02
    data[i] = lastOut * 3.5
  }
  const source = audioCtx.createBufferSource()
  source.buffer = buffer
  source.loop = true
  const filter = audioCtx.createBiquadFilter()
  filter.type = 'lowpass'
  filter.frequency.value = cutoff
  const gain = audioCtx.createGain()
  gain.gain.value = vol
  source.connect(filter)
  filter.connect(gain)
  source.start()
  currentNodes.push(source, filter, gain)
  return gain
}

function drone(audioCtx: AudioContext, freq: number, vol = 0.05, type: OscillatorType = 'sine') {
  const osc = audioCtx.createOscillator()
  osc.type = type
  osc.frequency.value = freq
  const gain = audioCtx.createGain()
  gain.gain.value = vol
  osc.connect(gain)
  connectBgm(gain)
  osc.start()
  currentNodes.push(osc)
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
}

function chime(audioCtx: AudioContext, freq: number, time: number, vol = 0.045) {
  const osc = audioCtx.createOscillator()
  osc.type = 'triangle'
  osc.frequency.value = freq
  const gain = audioCtx.createGain()
  gain.gain.setValueAtTime(vol, time)
  gain.gain.exponentialRampToValueAtTime(0.001, time + 0.8)
  const filter = audioCtx.createBiquadFilter()
  filter.type = 'bandpass'
  filter.frequency.value = freq
  filter.Q.value = 5
  osc.connect(filter)
  filter.connect(gain)
  gain.connect(bgmGain!)
  osc.start(time)
  osc.stop(time + 0.8)
  currentNodes.push(osc, gain, filter)
}

function tick(audioCtx: AudioContext, freq = 260, vol = 0.025) {
  const osc = audioCtx.createOscillator()
  osc.type = 'square'
  osc.frequency.value = freq + Math.random() * 80
  const gain = audioCtx.createGain()
  gain.gain.setValueAtTime(vol, audioCtx.currentTime)
  gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.04)
  osc.connect(gain)
  connectSfx(gain)
  osc.start()
  osc.stop(audioCtx.currentTime + 0.04)
  currentNodes.push(osc, gain)
}

function startSparseTicks(audioCtx: AudioContext, everyMs: number, burst = 3, freq = 260) {
  addTimer(window.setInterval(() => {
    for (let i = 0; i < burst; i++) window.setTimeout(() => tick(audioCtx, freq), i * 120)
  }, everyMs))
}

/* ── 背景音乐偏好 ──────────────────────────────────────────────
 * 'scene'          程序氛围（默认）：大厅/调查/各站点使用各自的合成环境音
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
let currentScene: 'lobby' | 'investigation' | SiteType | null = null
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

// 场景化程序氛围（原有行为）
function startLobbyScene(): void {
  stopAll()
  const c = getCtx()
  if (!c) return
  connectBgm(brownNoise(c, 0.055, 260))
  drone(c, 55, 0.045)
  drone(c, 82.4, 0.025)
  drone(c, 110, 0.016)
  ;[262, 330, 392, 523].forEach((f, i) => chime(c, f, c.currentTime + i * 2.4, 0.035))
  addTimer(window.setInterval(() => chime(c, [262, 330, 392, 294][Math.floor(Math.random() * 4)], c.currentTime, 0.03), 11000))
}

function startInvestigationScene(): void {
  stopAll()
  const c = getCtx()
  if (!c) return
  connectBgm(brownNoise(c, 0.07, 280))
  drone(c, 49, 0.055)
  drone(c, 73.4, 0.025)
  addTimer(window.setInterval(() => pulse(c, 42, 0.08, 0.28, bgmGain!), 1250))
  startSparseTicks(c, 15000, 4, 220)
}

function startSiteScene(siteType: SiteType): void {
  stopAll()
  const c = getCtx()
  if (!c) return
  switch (siteType) {
    case 'email':
      connectBgm(brownNoise(c, 0.035, 520)); drone(c, 120, 0.012); startSparseTicks(c, 7000, 5, 310); break
    case 'chat':
      connectBgm(brownNoise(c, 0.03, 460)); drone(c, 96, 0.012); addTimer(window.setInterval(() => playUiSound('open-site'), 12000)); break
    case 'social':
      connectBgm(brownNoise(c, 0.032, 650)); drone(c, 140, 0.012, 'triangle'); break
    case 'news':
      connectBgm(brownNoise(c, 0.028, 700)); drone(c, 88, 0.014); startSparseTicks(c, 10000, 2, 180); break
    case 'police_db':
      connectBgm(brownNoise(c, 0.065, 240)); drone(c, 46, 0.05); drone(c, 92, 0.018, 'sawtooth'); break
    case 'bank':
      connectBgm(brownNoise(c, 0.025, 580)); drone(c, 132, 0.012); addTimer(window.setInterval(() => chime(c, 880, c.currentTime, 0.018), 9000)); break
    default:
      startInvestigationScene()
  }
}

function startForScene(scene: 'lobby' | 'investigation' | SiteType | null): void {
  if (!scene) { stopAll(); return }
  if (bgmPref === 'off') {
    stopBgmAudio()
    stopSceneNodes()
  } else if (bgmPref !== 'scene') {
    startFileTheme(bgmPref)
  } else if (scene === 'lobby') startLobbyScene()
  else if (scene === 'investigation') startInvestigationScene()
  else startSiteScene(scene)
  syncEnvironment(scene)
}

function syncEnvironment(scene = currentScene): void {
  if (envEnabled && scene === 'investigation') startRainLayer()
  else stopRainAudio()
}

export function playLobbyAmbient(): void {
  currentScene = 'lobby'
  startForScene(currentScene)
}

export function playInvestigationAmbient(): void {
  currentScene = 'investigation'
  startForScene(currentScene)
}

export function playSiteAmbient(siteType: SiteType | null): void {
  currentScene = siteType
  startForScene(currentScene)
}

/* ── 环境音效（场景氛围层） ────────────────────────────────────
 * 雨声采样 + 各场景合成底噪。独立于背景音乐，可在侧栏开关。
 */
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
  audio.volume = isMuted ? 0 : Math.min(1, volume * 2.2 * masterVolume / 0.16 * sfxVolume / 0.22)
  audio.play().catch(() => { /* 忽略自动播放拦截 */ })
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
  map[kind].forEach(([freq, vol, dur], i) => window.setTimeout(() => pulse(c, freq, vol, dur), i * 70))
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
}

export function toggleMute(): boolean {
  isMuted = !isMuted
  try { localStorage.setItem('audio_muted', String(isMuted)) } catch { /* ignore */ }
  const c = getCtx()
  if (c) masterGain?.gain.setTargetAtTime(isMuted ? 0 : masterVolume, c.currentTime, 0.1)
  syncBgmAudioVolume()
  syncRainVolume()
  return isMuted
}

export function getMuted(): boolean { return isMuted }

export function stopAllAudio(): void {
  stopAll()
  if (ctx) { void ctx.close().catch(() => {}); ctx = null; masterGain = null; bgmGain = null; sfxGain = null }
}
