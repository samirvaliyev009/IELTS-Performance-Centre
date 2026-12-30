import type { AudioMetrics, AudioSettings } from './types'

const FORMATS = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4']
export const recordingFormat = () => (typeof MediaRecorder === 'undefined' ? undefined : FORMATS.find((f) => MediaRecorder.isTypeSupported(f)))

export async function openMicrophone(settings: AudioSettings | undefined): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('This browser cannot record audio. Use a current version of Chrome, Edge or Firefox at http://127.0.0.1:9000.')
  const audio: MediaTrackConstraints = { channelCount: 1, noiseSuppression: settings?.noise_suppression ?? true, echoCancellation: settings?.echo_cancellation ?? true, autoGainControl: settings?.auto_gain ?? true }
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: settings?.device_id ? { ...audio, deviceId: { ideal: settings.device_id } } : audio })
  } catch (error) {
    const name = error instanceof DOMException ? error.name : ''
    if (name === 'NotAllowedError') throw new Error('The microphone is blocked. Allow it with the icon in the address bar, then try again.')
    if (name === 'NotFoundError') throw new Error('No microphone was found. Connect one, or type your answer.')
    if (name === 'NotReadableError') throw new Error('The microphone is used by another program. Close that program and try again.')
    throw new Error('The microphone could not be opened.')
  }
}

const decode = async (blob: Blob): Promise<AudioBuffer> => {
  const context = new AudioContext()
  try { return await context.decodeAudioData(await blob.arrayBuffer()) } finally { void context.close() }
}

/** Pauses inside the answer, measured from loudness. Silence before the first and after the last sound does not count. */
export async function measurePauses(blob: Blob): Promise<{ metrics: AudioMetrics | null; duration: number }> {
  const buffer = await decode(blob)
  const samples = buffer.getChannelData(0)
  const size = Math.round(buffer.sampleRate * 0.02)
  const levels: number[] = []
  for (let i = 0; i + size <= samples.length; i += size) {
    let sum = 0
    for (let j = i; j < i + size; j++) sum += samples[j] * samples[j]
    levels.push(Math.sqrt(sum / size))
  }
  const sorted = [...levels].sort((a, b) => a - b)
  const quiet = sorted[Math.floor(sorted.length * 0.1)] ?? 0
  const loud = sorted[Math.floor(sorted.length * 0.95)] ?? 0
  if (loud < 0.004) return { metrics: null, duration: buffer.duration } // no speech was recorded
  const threshold = Math.max(0.003, quiet + (loud - quiet) * 0.12)
  const voiced = levels.map((l) => l > threshold)
  const first = voiced.indexOf(true)
  const last = voiced.lastIndexOf(true)
  const pauses: number[] = []
  let run = 0
  for (let i = first; i <= last; i++) {
    if (voiced[i]) { if (run * 0.02 >= 0.3) pauses.push(run * 0.02); run = 0 } else run++
  }
  const total = (last - first + 1) * 0.02
  const silent = pauses.reduce((a, b) => a + b, 0)
  return { duration: buffer.duration, metrics: { pause_count: pauses.length, long_pause_count: pauses.filter((p) => p >= 1).length, longest_pause: Math.max(0, ...pauses), mean_pause: pauses.length ? silent / pauses.length : 0, silence_ratio: total ? silent / total : 0, speaking_seconds: total - silent } }
}

/** 16 kHz mono WAV, the format that speech models accept. */
export async function toWav(blob: Blob): Promise<Blob> {
  const source = await decode(blob)
  const rate = 16000
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(source.duration * rate)), rate)
  const node = offline.createBufferSource()
  node.buffer = source
  node.connect(offline.destination)
  node.start()
  const samples = (await offline.startRendering()).getChannelData(0)
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVEfmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, 'data'); view.setUint32(40, samples.length * 2, true)
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true))
  return new Blob([view], { type: 'audio/wav' })
}

/* ------------------------------------------------- live speech recognition */
const Recognition = () => (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition
/** Most browsers send the audio to their maker for this, so it is used only after the learner agreed. */
export const canTranscribeLive = () => Boolean(Recognition())

export class LiveTranscript {
  private recognition: any = null
  private wanted = false
  private done = ''
  private interim = ''
  constructor(private readonly onText: (text: string) => void, private readonly onProblem: (text: string) => void) {}
  get text() { return `${this.done} ${this.interim}`.replace(/\s+/g, ' ').trim() }
  start() {
    const Kind = Recognition()
    if (!Kind) return
    this.wanted = true
    const r = new Kind()
    r.lang = 'en-GB'
    r.continuous = true
    r.interimResults = true
    r.onresult = (event: any) => {
      this.interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const words = event.results[i][0].transcript
        if (event.results[i].isFinal) this.done += ` ${words}`
        else this.interim += ` ${words}`
      }
      this.onText(this.text)
    }
    r.onerror = (event: any) => {
      if (event.error === 'no-speech' || event.error === 'aborted') return
      this.wanted = false
      this.onProblem(event.error === 'network' ? 'Live transcription needs an internet connection in this browser. The recording continues.' : event.error === 'language-not-supported' ? 'This browser has no English speech recognition. The recording continues.' : 'Live transcription is not available in this browser. The recording continues.')
    }
    r.onend = () => { this.done += ` ${this.interim}`; this.interim = ''; if (this.wanted) try { r.start() } catch { /* already running */ } }
    this.recognition = r
    try { r.start() } catch { /* already running */ }
  }
  /** Waits briefly for the last words. */
  async stop(): Promise<string> {
    this.wanted = false
    const r = this.recognition
    if (r) {
      await new Promise<void>((resolve) => {
        const timer = setTimeout(resolve, 1500)
        const end = r.onend
        r.onend = () => { end?.(); clearTimeout(timer); resolve() }
        try { r.stop() } catch { resolve() }
      })
    }
    this.recognition = null
    return this.text
  }
}

/** The computer's own English voice; nothing is sent anywhere. */
export function speak(text: string, rate = 0.9): boolean {
  if (!('speechSynthesis' in window)) return false
  const voices = speechSynthesis.getVoices().filter((v) => v.lang.startsWith('en'))
  const voice = voices.find((v) => v.localService && v.lang === 'en-GB') ?? voices.find((v) => v.localService) ?? voices[0]
  if (!voice) return false
  speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(text.replaceAll('/', ','))
  utterance.voice = voice
  utterance.lang = voice.lang
  utterance.rate = rate
  speechSynthesis.speak(utterance)
  return true
}
