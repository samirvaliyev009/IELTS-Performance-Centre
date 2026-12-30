import { useQueryClient } from '@tanstack/react-query'
import { Mic, Pause, Play, Square, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { api, ApiError, message } from '@/lib/api'
import { canTranscribeLive, LiveTranscript, measurePauses, openMicrophone, recordingFormat } from '@/lib/audio'
import { useSettings } from '@/lib/hooks'
import type { AudioMetrics, Recording } from '@/lib/types'
import { clock, cn } from '@/lib/utils'
import { Button, Confirm, Notice } from './ui'

type Phase = 'idle' | 'opening' | 'recording' | 'paused' | 'saving'
export interface Take { recording: Recording; transcript: string; source: 'browser' | 'whisper' | 'service' | '' }

/**
 * Records in three-second pieces that are stored on the server at once, so a crash loses at most the last seconds.
 * `target` creates the answer that the recording belongs to when recording really starts.
 */
export function useRecorder({ target, onSaved, maxSeconds }: { target: () => Promise<{ answer_id?: number; label?: string }>; onSaved: (take: Take) => void; maxSeconds?: number }) {
  const { data: settings } = useSettings()
  const [phase, setPhase] = useState<Phase>('idle')
  const [seconds, setSeconds] = useState(0)
  const [live, setLive] = useState('')
  const [problem, setProblem] = useState('')
  /** A finished recording that could not be stored yet. It stays in this window until it is saved. */
  const [unsaved, setUnsaved] = useState<{ url: string; retry: () => void; discard: () => void } | null>(null)
  const meter = useRef<HTMLSpanElement>(null)
  const current = useRef<{ stop: () => Promise<void>; pause: () => void; resume: () => void } | null>(null)
  const saved = useRef(onSaved)
  saved.current = onSaved
  const alive = useRef(true)

  const start = useCallback(async () => {
    if (current.current) return
    setPhase('opening'); setProblem(''); setLive(''); setSeconds(0)
    let stream: MediaStream | undefined
    try {
      const type = recordingFormat()
      if (!type) throw new Error('This browser cannot record audio. Use a current version of Chrome, Edge or Firefox.')
      stream = await openMicrophone(settings?.audio_settings)
      const create = async () => (await api.post<Recording>('/speaking/recordings', { ...(await target()), mime_type: type })).id
      let id = await create()
      const recorder = new MediaRecorder(stream, { mimeType: type, audioBitsPerSecond: settings?.audio_settings.bitrate ?? 64000 })
      const pieces: Blob[] = []
      let stored = 0
      let elapsed = 0
      let since = performance.now()
      let sending: Promise<void> | null = null
      const time = () => elapsed + (recorder.state === 'recording' ? (performance.now() - since) / 1000 : 0)
      const send = async () => {
        const all = new Blob(pieces)
        if (stored >= all.size) return
        const result = await api.upload<{ size: number }>('PUT', `/speaking/recordings/${id}/chunk?offset=${stored}&seconds=${time().toFixed(1)}`, all.slice(stored))
        stored = result.size
      }
      recorder.ondataavailable = (event) => {
        if (event.data.size) pieces.push(event.data)
        // a failed piece is sent again together with the next one
        sending ??= send().catch(() => {}).finally(() => { sending = null })
      }
      const context = new AudioContext()
      const analyser = context.createAnalyser()
      analyser.fftSize = 512
      context.createMediaStreamSource(stream).connect(analyser)
      const wave = new Uint8Array(analyser.fftSize)
      const words = settings?.transcription_provider === 'browser' && settings.audio_settings.live_transcription === 'on' ? new LiveTranscript((t) => { if (alive.current) setLive(t) }, (p) => { if (alive.current) setProblem(p) }) : null
      const timer = setInterval(() => {
        const now = time()
        if (alive.current) setSeconds(now)
        if (meter.current) {
          analyser.getByteTimeDomainData(wave)
          const peak = wave.reduce((m, v) => Math.max(m, Math.abs(v - 128)), 0) / 128
          meter.current.style.width = `${recorder.state === 'recording' ? Math.min(100, peak * 160) : 0}%`
        }
        if (maxSeconds && now >= maxSeconds) void current.current?.stop()
      }, 100)
      const warn = (event: BeforeUnloadEvent) => event.preventDefault()
      window.addEventListener('beforeunload', warn)

      const finish = async () => {
        current.current = null
        const duration = time()
        elapsed = duration
        if (alive.current) setPhase('saving')
        clearInterval(timer)
        const stopped = new Promise<void>((resolve) => { recorder.onstop = () => resolve() })
        if (recorder.state !== 'inactive') recorder.stop(); else recorder.onstop?.(new Event('stop'))
        const [text] = await Promise.all([words?.stop() ?? '', stopped])
        stream?.getTracks().forEach((t) => t.stop())
        void context.close()
        await sending
        const blob = new Blob(pieces, { type })
        let metrics: AudioMetrics | null = null
        try { metrics = (await measurePauses(blob)).metrics } catch { /* the recording itself is still complete */ }
        const form = new FormData()
        form.set('duration', duration.toFixed(2))
        form.set('metrics', JSON.stringify(metrics ?? {}))
        form.set('file', blob, 'recording')
        const store = async (): Promise<Recording> => {
          for (let tries = 0; ; tries++) {
            try { return await api.upload<Recording>('POST', `/speaking/recordings/${id}/finish`, form) } catch (error) {
              const status = error instanceof ApiError ? error.status : 0
              if (tries >= 3 || (status >= 400 && status < 500 && status !== 404)) throw error
              await new Promise((r) => setTimeout(r, 1500 * (tries + 1)))
              // the entry is gone: the whole recording is still here, so it gets a new one
              if (status === 404) id = await create()
            }
          }
        }
        const release = () => window.removeEventListener('beforeunload', warn)
        const complete = async () => {
          let recording = await store()
          let transcript = text
          let source: Take['source'] = text ? 'browser' : ''
          if (!text && (settings?.transcription_provider === 'whisper' || settings?.transcription_provider === 'openai')) {
            try {
              recording = await api.post<Recording>(`/speaking/recordings/${id}/transcribe`)
              transcript = recording.transcript
              source = settings.transcription_provider === 'whisper' ? 'whisper' : 'service'
            } catch (error) { if (alive.current) setProblem(message(error)) }
          } else if (text) recording = await api.patch<Recording>(`/speaking/recordings/${id}`, { transcript: text, transcript_source: 'browser' })
          if (alive.current && !metrics) setProblem('The recording is almost silent. Check that the right microphone is selected in Settings.')
          if (alive.current) saved.current({ recording, transcript, source })
          release()
        }
        const attempt = async () => {
          if (alive.current) { setPhase('saving'); setProblem('') }
          try { await complete(); if (alive.current) setUnsaved(null) } catch (error) {
            if (!alive.current) { release(); toast.error(`The recording was not saved completely. ${message(error)}`); return }
            setProblem(message(error))
            setUnsaved((old) => old ?? { url: URL.createObjectURL(blob), retry: () => void attempt(), discard: () => { release(); setUnsaved(null); setProblem('') } })
          } finally { if (alive.current) setPhase('idle') }
        }
        await attempt()
      }
      current.current = {
        stop: finish,
        pause: () => { elapsed = time(); recorder.pause(); void words?.stop(); setPhase('paused') },
        resume: () => { since = performance.now(); recorder.resume(); words?.start(); setPhase('recording') },
      }
      stream.getAudioTracks()[0].onended = () => void current.current?.stop()
      since = performance.now()
      recorder.start(3000)
      words?.start()
      setPhase('recording')
      if (!alive.current) await finish()
    } catch (error) {
      stream?.getTracks().forEach((t) => t.stop())
      current.current = null
      setPhase('idle')
      setProblem(message(error))
    }
  }, [settings, target, maxSeconds])

  useEffect(() => { alive.current = true; return () => { alive.current = false; void current.current?.stop() } }, []) // leaving the page saves the recording
  return { phase, seconds, live, problem, unsaved, meter, start, stop: () => void current.current?.stop(), pause: () => current.current?.pause(), resume: () => current.current?.resume() }
}
export type Recorder = ReturnType<typeof useRecorder>

/** Asked once, because some browsers send the audio to an internet service. */
function LiveConsent() {
  const client = useQueryClient()
  const { data: settings } = useSettings()
  if (!settings || settings.transcription_provider !== 'browser' || settings.audio_settings.live_transcription !== 'ask' || !canTranscribeLive()) return null
  const choose = async (value: 'on' | 'off') => client.setQueryData(['settings'], await api.patch('/settings', { audio_settings: { ...settings.audio_settings, live_transcription: value } }))
  return (
    <Notice tone="accent" title="Write down your words while you speak?">
      <p>Your browser can do this, but it may send the audio to an internet speech service (Google in Chrome, Microsoft in Edge). The recordings themselves always stay on this computer. You can change this in Settings at any time.</p>
      <div className="mt-2 flex flex-wrap gap-2"><Button size="sm" onClick={() => void choose('on')}>Use live transcription</Button><Button size="sm" variant="outline" onClick={() => void choose('off')}>No, I will type the transcript</Button></div>
    </Notice>
  )
}

export function RecorderPanel({ recorder, maxSeconds, startLabel = 'Start recording', disabled }: { recorder: Recorder; maxSeconds?: number; startLabel?: string; disabled?: boolean }) {
  const { phase, seconds, live, problem, unsaved, meter } = recorder
  const active = phase === 'recording' || phase === 'paused'
  return (
    <div className="space-y-3">
      {phase === 'idle' && <LiveConsent />}
      <div className={cn('flex flex-wrap items-center gap-3 rounded-lg border px-4 py-3', active && 'border-bad')}>
        {!active ? <Button onClick={() => void recorder.start()} busy={phase === 'opening' || phase === 'saving'} disabled={disabled || unsaved !== null}><Mic aria-hidden />{phase === 'saving' ? 'Saving recording' : phase === 'opening' ? 'Opening microphone' : startLabel}</Button> : (
          <>
            <span className={cn('size-3 rounded-full bg-bad', phase === 'recording' && 'anim-rec')} aria-hidden />
            <span className="tnum min-w-20 text-xl font-semibold" role="timer" aria-label="Recording time">{clock(seconds)}{maxSeconds && <span className="text-base font-normal text-muted"> / {clock(maxSeconds)}</span>}</span>
            <span className="h-2 min-w-20 flex-1 overflow-hidden rounded-full bg-sunken" aria-hidden><span ref={meter} className="block h-full w-0 rounded-full bg-good transition-[width] duration-100" /></span>
            {phase === 'recording' ? <Button variant="outline" onClick={recorder.pause}><Pause aria-hidden />Pause</Button> : <Button variant="outline" onClick={recorder.resume}><Play aria-hidden />Resume</Button>}
            <Button variant="danger" onClick={recorder.stop}><Square aria-hidden />Stop and save</Button>
          </>
        )}
        <span role="status" className="sr-only">{phase === 'recording' ? 'Recording' : phase === 'paused' ? 'Recording paused' : ''}</span>
      </div>
      {active && live && <p className="max-h-32 overflow-y-auto rounded-lg bg-sunken px-4 py-3 text-muted" aria-label="Live transcript">{live}</p>}
      {unsaved && phase === 'idle' ? (
        <Notice tone="bad" title="This recording is not saved yet"><p>{problem} Keep this window open until it is saved.</p>
          <div className="mt-2 flex flex-wrap items-center gap-2"><Button size="sm" onClick={unsaved.retry}>Try again</Button><a href={unsaved.url} download="recording.webm" className="px-2 font-semibold text-accent-text underline underline-offset-4">Download it</a>
            <Confirm danger title="Discard this recording?" action="Discard recording" onConfirm={unsaved.discard} trigger={<Button size="sm" variant="ghost">Discard</Button>}>It is not saved and cannot be restored.</Confirm></div></Notice>
      ) : problem && <Notice tone="warn">{problem}</Notice>}
    </div>
  )
}

/** Own controls: browsers show an endless duration for recordings, so the length comes from the database. */
export function AudioPlayer({ src, duration, title = 'Recording', onDelete, children }: { src: string; duration: number; title?: string; onDelete?: () => unknown; children?: React.ReactNode }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [at, setAt] = useState(0)
  const toggle = () => {
    const a = audio.current!
    if (a.paused) { document.querySelectorAll('audio').forEach((other) => { if (other !== a) other.pause() }); void a.play().catch(() => toast.error('This recording could not be played.')) } else a.pause()
  }
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg bg-sunken px-3 py-2">
      <audio ref={audio} src={src} preload="metadata" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => { setPlaying(false); setAt(0) }} onTimeUpdate={(e) => setAt(e.currentTarget.currentTime)} />
      <Button size="iconSm" onClick={toggle} aria-label={playing ? `Pause: ${title}` : `Play: ${title}`}>{playing ? <Pause /> : <Play />}</Button>
      <input type="range" aria-label={`Position: ${title}`} min={0} max={Math.max(duration, at, 0.1)} step={0.1} value={at} onChange={(e) => { const v = Number(e.target.value); setAt(v); if (audio.current) audio.current.currentTime = v }} className="h-2 min-w-24 flex-1 accent-(--accent-text)" />
      <span className="tnum text-sm text-muted">{clock(at)} / {clock(duration)}</span>
      {children}
      {onDelete && <Confirm danger title="Delete this recording?" action="Delete recording" onConfirm={onDelete} trigger={<Button variant="ghost" size="iconSm" aria-label={`Delete: ${title}`}><Trash2 /></Button>}>It moves to the recycle bin in Settings, where you can restore it.</Confirm>}
    </div>
  )
}
