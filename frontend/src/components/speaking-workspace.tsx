import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AudioLines, RotateCcw, Sparkles } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { api, message } from '@/lib/api'
import { toWav } from '@/lib/audio'
import { useAutosave, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { Method, Recording, SpeakingAnswer, SpeakingQuestion } from '@/lib/types'
import { cn, countWords } from '@/lib/utils'
import { AiHint, AssessmentView, ModelText, RevealButton } from './assessment'
import { AudioPlayer, RecorderPanel, useRecorder, type Recorder, type Take } from './recorder'
import { Button, Card, Notice, SaveStatus, Spinner, Textarea } from './ui'

/** One answer to one question: recording, transcript, autosave and assessment. */
export function useSpeakingAnswer(question: SpeakingQuestion, options: { answer?: SpeakingAnswer; maxSeconds?: number } = {}) {
  const client = useQueryClient()
  const refresh = useRefreshProgress()
  const [answer, setAnswer] = useState<SpeakingAnswer | null>(options.answer ?? null)
  const [text, setText] = useState(options.answer?.transcript ?? '')
  const [loading, setLoading] = useState(!options.answer)
  const [assessing, setAssessing] = useState<Method | 'pronunciation' | null>(null)
  const id = useRef<number | null>(options.answer?.id ?? null)
  const creating = useRef<Promise<number> | null>(null)

  useEffect(() => {
    if (options.answer) return
    let current = true
    api.get<SpeakingAnswer | null>(`/speaking/drafts/${question.id}`).then((draft) => { if (current && draft && id.current === null) { id.current = draft.id; setAnswer(draft); setText(draft.transcript) } }).catch(() => {}).finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [question.id, options.answer])

  const ensure = useCallback((mode: 'typed' | 'recorded') => {
    if (id.current !== null) return Promise.resolve(id.current)
    creating.current ??= api.post<SpeakingAnswer>('/speaking/answers', { question_id: question.id, input_mode: mode }).then((a) => { id.current = a.id; setAnswer(a); return a.id }).finally(() => { creating.current = null })
    return creating.current
  }, [question.id])
  const autosave = useAutosave<string>(async (value, leaving) => { if (!value && id.current === null) return; await api.patch(`/speaking/answers/${await ensure('typed')}`, { transcript: value }, leaving) })
  const write = (value: string) => { setText(value); autosave.change(value) }

  const target = useCallback(async () => ({ answer_id: await ensure('recorded') }), [ensure])
  const onSaved = (take: Take) => {
    const before = text
    setAnswer((a) => (a ? { ...a, input_mode: 'recorded', recordings: [...a.recordings, take.recording] } : a))
    void api.patch(`/speaking/answers/${take.recording.answer_id}`, { input_mode: 'recorded' }).catch(() => {})
    if (take.transcript) {
      write(take.transcript)
      if (before.trim()) toast('The transcript was replaced by your new recording.', { action: { label: 'Undo', onClick: () => write(before) }, duration: 10000 })
    }
  }
  const recorder = useRecorder({ target, onSaved, maxSeconds: options.maxSeconds })

  const assess = async (method: Method) => {
    setAssessing(method)
    try {
      if (!(await autosave.flush())) return
      const result = await api.post<SpeakingAnswer>(`/speaking/answers/${id.current}/assess`, { method })
      setAnswer(result)
      refresh('speaking', 'grammar')
    } catch (e) { toast.error(message(e)) } finally { setAssessing(null) }
  }
  const hear = async () => {
    const recording = answer?.recordings.at(-1)
    if (!recording) return
    setAssessing('pronunciation')
    try {
      const wav = await toWav(await (await fetch(`/api/speaking/recordings/${recording.id}/audio`)).blob())
      const form = new FormData()
      form.set('wav', wav, 'recording.wav')
      setAnswer(await api.upload<SpeakingAnswer>('POST', `/speaking/answers/${id.current}/pronunciation`, form))
      refresh('speaking')
    } catch (e) { toast.error(message(e)) } finally { setAssessing(null) }
  }
  const removeRecording = async (recording: Recording) => {
    try { await api.delete(`/speaking/recordings/${recording.id}`); setAnswer((a) => (a ? { ...a, recordings: a.recordings.filter((r) => r.id !== recording.id) } : a)); toast.success('The recording was moved to the recycle bin.') } catch (e) { toast.error(message(e)) }
  }
  const transcribe = async (recording: Recording) => {
    try { const r = await api.post<Recording>(`/speaking/recordings/${recording.id}/transcribe`); write(r.transcript) } catch (e) { toast.error(message(e)) }
  }
  const restart = async () => { await autosave.flush(); id.current = null; setAnswer(null); setText(''); autosave.discard(); void client.invalidateQueries({ queryKey: ['speaking'] }) }
  return { answer, text, write, loading, autosave, recorder, assess, assessing, hear, removeRecording, transcribe, restart }
}
export type SpeakingSession = ReturnType<typeof useSpeakingAnswer>

export function TranscriptEditor({ session, target, rows = 5, label: name = 'Your answer' }: { session: SpeakingSession; target?: [number, number]; rows?: number; label?: string }) {
  const { data: settings } = useSettings()
  const words = countWords(session.text)
  const canTranscribe = settings?.transcription_provider === 'whisper' || settings?.transcription_provider === 'openai'
  const recordings = session.answer?.recordings ?? []
  return (
    <div className="space-y-3">
      {recordings.map((r, i) => (
        <AudioPlayer key={r.id} src={`/api/speaking/recordings/${r.id}/audio`} duration={r.duration_seconds} title={`Recording ${i + 1}`} onDelete={() => session.removeRecording(r)}>
          {canTranscribe && <Button size="sm" variant="ghost" onClick={() => void session.transcribe(r)}>Transcribe</Button>}
        </AudioPlayer>
      ))}
      <div>
        <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2"><label htmlFor={`answer-${session.answer?.id ?? 'new'}`} className="text-sm font-semibold">{recordings.length ? `${name}: transcript` : name}</label><SaveStatus state={session.autosave.state} problem={session.autosave.problem} /></div>
        <Textarea id={`answer-${session.answer?.id ?? 'new'}`} rows={rows} value={session.text} onChange={(e) => session.write(e.target.value)} placeholder={recordings.length ? 'Write exactly what you said, including um and repeated words.' : 'Type your answer, or record it above.'} className="prose-exam" spellCheck={false} />
        <p className="tnum mt-1 text-sm text-muted">{words} words{target && <> · aim for {target[0]}–{target[1]}{words > 0 && words < target[0] ? ', add a reason or an example' : words > target[1] * 1.25 ? ', a little long' : ''}</>}{recordings.length > 0 && ' · Speech recognition often leaves out um, er and small mistakes. Correct the transcript before the assessment.'}</p>
      </div>
    </div>
  )
}

export function AssessActions({ session, compact }: { session: SpeakingSession; compact?: boolean }) {
  const { data: settings } = useSettings()
  const { answer, assessing } = session
  const enough = countWords(session.text) >= 3
  const busy = assessing !== null || session.recorder.phase !== 'idle'
  const assessed = Boolean(answer?.assessment)
  const recorded = Boolean(answer?.recordings.length)
  return (
    <div className={cn('flex flex-wrap items-center gap-2', compact && 'justify-end')}>
      <Button onClick={() => void session.assess('auto')} disabled={!enough || busy} busy={assessing === 'auto'}>{assessed ? 'Assess again' : 'Assess my answer'}</Button>
      {settings?.ai_ready && <Button variant="outline" onClick={() => void session.assess('local')} disabled={!enough || busy} busy={assessing === 'local'}>Quick offline check</Button>}
      {assessed && recorded && settings?.pronunciation_ready && <Button variant="outline" onClick={() => void session.hear()} disabled={busy} busy={assessing === 'pronunciation'}><AudioLines aria-hidden />Assess pronunciation</Button>}
      {assessed && <Button variant="ghost" onClick={() => void session.restart()} disabled={busy}><RotateCcw aria-hidden />New attempt</Button>}
      {assessing === 'auto' && settings?.ai_ready && <span className="flex items-center gap-2 text-sm text-muted" role="status"><Sparkles className="size-4" aria-hidden />The AI examiner is reading your answer. This can take a minute.</span>}
    </div>
  )
}

export function SpeakingResult({ session }: { session: SpeakingSession }) {
  const { data: settings } = useSettings()
  const box = useRef<HTMLDivElement>(null)
  const shown = session.answer?.assessment?.id
  const first = useRef(shown)
  useEffect(() => { if (shown && shown !== first.current) box.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [shown])
  if (!session.answer?.assessment) return null
  return <div ref={box} className="scroll-mt-20 space-y-3"><AssessmentView assessment={session.answer.assessment} text={session.text} /><AiHint ready={settings?.ai_ready} /></div>
}

export function SpeakingModel({ question }: { question: SpeakingQuestion }) {
  const [open, setOpen] = useState(false)
  const model = useQuery({ queryKey: ['speaking', 'model', question.id], queryFn: () => api.get<{ model_answer: string; words: number }>(`/speaking/questions/${question.id}/model`), enabled: open, staleTime: Infinity })
  useEffect(() => setOpen(false), [question.id])
  return (
    <div>
      <RevealButton open={open} onClick={() => setOpen(!open)}>{open ? 'Hide model answer' : 'Show model answer'}</RevealButton>
      {open && <Card className="mt-3"><p className="mb-2 text-sm text-muted">Band 7–8 model{model.data ? `, ${model.data.words} words` : ''}. Read it after your own attempt. Select any word to look it up.</p>{model.isPending ? <Spinner /> : model.error ? <Notice tone="bad">{message(model.error)}</Notice> : <ModelText text={model.data.model_answer} vocabulary={question.vocabulary} source="speaking" />}</Card>}
    </div>
  )
}

/** The complete practice block used in Part 1, Part 3 and the answer history. */
export function QuestionWorkspace({ question, answer, target, maxSeconds, rows, onRecorder }: { question: SpeakingQuestion; answer?: SpeakingAnswer; target: [number, number]; maxSeconds?: number; rows?: number; onRecorder?: (recorder: Recorder) => void }) {
  const session = useSpeakingAnswer(question, { answer, maxSeconds })
  useEffect(() => { onRecorder?.(session.recorder) })
  if (session.loading) return <Spinner />
  return (
    <div className="space-y-5">
      <Card className="space-y-4"><RecorderPanel recorder={session.recorder} maxSeconds={maxSeconds} /><TranscriptEditor session={session} target={target} rows={rows} /><AssessActions session={session} /></Card>
      <SpeakingResult session={session} />
      <SpeakingModel question={question} />
    </div>
  )
}
