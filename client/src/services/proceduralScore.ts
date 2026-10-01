/** Original, slow-changing score. No permanent heartbeat or simulated notifications. */
export type ScoreScene = 'lobby' | 'investigation' | 'snowbound'

const CHORDS = [[50, 57, 60, 64], [46, 53, 57, 60], [43, 50, 57, 58], [45, 52, 57, 62]]
const MELODY = [74, 69, 72, 76, 69, 65, 67, 74]
const frequency = (note: number) => 440 * 2 ** ((note - 69) / 12)

export function createProceduralScore(context: BaseAudioContext, destination: AudioNode) {
  const bus = context.createGain()
  const filter = context.createBiquadFilter()
  const reverb = context.createConvolver()
  const wet = context.createGain()
  filter.type = 'lowpass'
  filter.frequency.value = 1600
  bus.gain.value = 0.85
  wet.gain.value = 0.24
  bus.connect(filter)
  filter.connect(destination)
  filter.connect(reverb)
  reverb.connect(wet)
  wet.connect(destination)

  const impulse = context.createBuffer(2, context.sampleRate * 2.4, context.sampleRate)
  let seed = 73021
  for (let channel = 0; channel < 2; channel++) {
    const samples = impulse.getChannelData(channel)
    for (let i = 0; i < samples.length; i++) {
      seed = (seed * 1664525 + 1013904223) >>> 0
      samples[i] = (seed / 0xffffffff * 2 - 1) * (1 - i / samples.length) ** 3
    }
  }
  reverb.buffer = impulse

  const voices = new Set<OscillatorNode>()
  let nextBar = context.currentTime + 0.04
  let bar = 0
  let scene: ScoreScene = 'lobby'
  let stopped = false

  function tone(note: number, time: number, length: number, level: number, pad: boolean) {
    const oscillator = context.createOscillator()
    const envelope = context.createGain()
    oscillator.type = pad ? 'triangle' : 'sine'
    oscillator.frequency.value = frequency(note)
    envelope.gain.setValueAtTime(0, time)
    envelope.gain.linearRampToValueAtTime(level, time + (pad ? 3 : 0.025))
    envelope.gain.exponentialRampToValueAtTime(0.0001, time + length)
    oscillator.connect(envelope)
    envelope.connect(bus)
    voices.add(oscillator)
    oscillator.onended = () => {
      voices.delete(oscillator)
      oscillator.disconnect()
      envelope.disconnect()
    }
    oscillator.start(time)
    oscillator.stop(time + length)
  }

  function schedule(until = context.currentTime + 20) {
    if (stopped) return
    if (nextBar < context.currentTime) nextBar = context.currentTime + 0.04
    while (nextBar < until) {
      const chord = CHORDS[bar % CHORDS.length]
      chord.forEach((note, index) => tone(note, nextBar + index * 0.12, 20, index ? 0.085 : 0.12, true))
      tone(MELODY[bar % MELODY.length], nextBar + 4, 5, 0.14, false)
      tone(MELODY[(bar + 3) % MELODY.length], nextBar + 12, 5, 0.075, false)
      nextBar += 16
      bar++
    }
  }

  function setScene(value: ScoreScene) {
    scene = value
    filter.frequency.setTargetAtTime(scene === 'snowbound' ? 1100 : scene === 'lobby' ? 1800 : 1400, context.currentTime, 1.5)
    bus.gain.setTargetAtTime(scene === 'lobby' ? 0.85 : 0.72, context.currentTime, 1.5)
  }

  function setTension(value: boolean) {
    filter.frequency.setTargetAtTime(value ? 900 : scene === 'snowbound' ? 1100 : 1400, context.currentTime, 2)
    bus.gain.setTargetAtTime(value ? 0.62 : 0.72, context.currentTime, 2)
  }

  function stop() {
    if (stopped) return
    stopped = true
    voices.forEach(voice => { try { voice.stop() } catch { /* already ended */ } })
    bus.disconnect()
    filter.disconnect()
    reverb.disconnect()
    wet.disconnect()
  }

  return { schedule, setScene, setTension, stop }
}
