import { test, expect } from '@playwright/test'
import * as audio from '../../src/services/audioManager'

class FakeAudio {
  static instances: FakeAudio[] = []
  src: string
  loop = false
  volume = 1
  paused = true
  pauses = 0
  plays = 0
  constructor(src: string) { this.src = src; FakeAudio.instances.push(this) }
  play() { this.paused = false; this.plays++; return Promise.resolve() }
  pause() { this.paused = true; this.pauses++ }
  addEventListener() {}
  removeEventListener() {}
}

let unavailable = false
class FakeContext {
  state = 'running'
  currentTime = 0
  destination = {}
  constructor() { if (unavailable) throw new Error('audio unavailable') }
  createGain() {
    return { connect() {}, disconnect() {}, gain: { value: 0, setTargetAtTime() {}, cancelScheduledValues() {}, setValueAtTime() {}, linearRampToValueAtTime() {} } }
  }
  resume() { return Promise.resolve() }
  suspend() { return Promise.resolve() }
  close() { return Promise.resolve() }
}

test.beforeEach(() => {
  Object.defineProperty(globalThis, 'window', { value: globalThis, configurable: true })
  Object.defineProperty(globalThis, 'Audio', { value: FakeAudio, configurable: true })
  Object.defineProperty(globalThis, 'AudioContext', { value: FakeContext, configurable: true })
  unavailable = false
  audio.stopAllAudio()
  audio.playSiteAmbient(null)
  audio.setBgmPreference('off')
  audio.setEnvEnabled(false)
  if (audio.getMuted()) audio.toggleMute()
  audio.setVolume(0.16, 0.22)
  FakeAudio.instances = []
})

test.afterEach(() => { audio.stopAllAudio() })

test('environment switch leaves file music playing independently', () => {
  audio.setBgmPreference('thinking')
  audio.playInvestigationAmbient()
  const music = FakeAudio.instances.find(item => item.src.endsWith('thinking-music.mp3'))
  expect(music?.paused).toBe(false)
  audio.setEnvEnabled(true)
  audio.setEnvEnabled(false)
  expect(music?.paused).toBe(false)
})

test('same file music continues across lobby and investigation scenes', () => {
  audio.setEnvEnabled(true)
  audio.setBgmPreference('thinking')
  audio.playLobbyAmbient()
  const music = FakeAudio.instances.find(item => item.src.endsWith('thinking-music.mp3'))!
  audio.playInvestigationAmbient()
  audio.playInvestigationAmbient()
  expect(music.pauses).toBe(0)
  expect(FakeAudio.instances.filter(item => item.src.endsWith('thinking-music.mp3'))).toHaveLength(1)
})

test('sampled UI sounds obey the master and effects volume', () => {
  audio.setVolume(0, 0)
  audio.playUiSound('open-site')
  expect(FakeAudio.instances.at(-1)?.volume).toBe(0)
})

test('unavailable audio context cannot break mute, volume or sampled sounds', () => {
  audio.stopAllAudio()
  unavailable = true
  expect(() => audio.setVolume(0.2)).not.toThrow()
  expect(() => audio.toggleMute()).not.toThrow()
  expect(() => audio.toggleMute()).not.toThrow()
  expect(() => audio.playUiSound('open-site')).not.toThrow()
  expect(FakeAudio.instances.at(-1)?.src).toContain('page-turn.wav')
})
