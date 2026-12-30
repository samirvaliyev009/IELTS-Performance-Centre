import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Mic, RotateCcw, Trash2, Upload } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { toast } from 'sonner'
import { Badge, Button, Card, Confirm, Field, Input, Loaded, Notice, PageHead, Segmented, Select, Switch } from '@/components/ui'
import { api, message } from '@/lib/api'
import { canTranscribeLive, openMicrophone } from '@/lib/audio'
import { useHealth, usePageTitle, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { AudioSettings, Backup, Settings, User } from '@/lib/types'
import { cn, dateTime, label, megabytes, plural } from '@/lib/utils'

const SECTIONS = [['goals', 'Goals and plan'], ['vocabulary', 'Vocabulary'], ['ai', 'AI examiner'], ['audio', 'Audio and transcription'], ['appearance', 'Appearance and language'], ['data', 'Backup and data'], ['account', 'Account']]
const BANDS = Array.from({ length: 11 }, (_, i) => { const v = (4 + i * 0.5).toFixed(1); return { value: v, label: v } })

export function SettingsPage() {
  usePageTitle('Settings')
  const { hash } = useLocation()
  const settings = useSettings()
  const ready = Boolean(settings.data)
  useEffect(() => { if (ready && hash) setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView({ block: 'start' }), 50) }, [hash, ready])
  return (
    <>
      <PageHead title="Settings" />
      <div className="grid gap-8 lg:grid-cols-[13rem_minmax(0,46rem)]">
        <nav aria-label="Settings sections" className="hidden lg:block"><ul className="sticky top-20 space-y-0.5">{SECTIONS.map(([id, name]) => <li key={id}><a href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }) }} className="block rounded-lg px-3 py-2 font-semibold text-muted hover:bg-sunken hover:text-ink">{name}</a></li>)}</ul></nav>
        <div className="min-w-0 space-y-6"><Loaded of={settings}>{(s) => <><Goals s={s} /><VocabularySettings s={s} /><AiSettings s={s} /><AudioSection s={s} /><Appearance s={s} /></>}</Loaded><DataSection /><Account /></div>
      </div>
    </>
  )
}

function useSave() {
  const client = useQueryClient()
  const refresh = useRefreshProgress()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const save = async (values: Record<string, unknown>, text = 'Settings saved.') => {
    setBusy(true); setError('')
    try {
      const s = await api.patch<Settings>('/settings', values)
      client.setQueryData(['settings'], s)
      client.setQueryData<User | null>(['me'], (u) => (u ? { ...u, theme: s.theme, ielts_type: s.ielts_type } : u))
      refresh('planner', 'vocabulary')
      if (text) toast.success(text)
      return s
    } catch (e) { setError(message(e)); return null } finally { setBusy(false) }
  }
  return { save, busy, error }
}
function Section({ id, title, note, children, onSubmit, busy, error, changed = true }: { id: string; title: string; note?: ReactNode; children: ReactNode; onSubmit?: () => unknown; busy?: boolean; error?: string; changed?: boolean }) {
  const body = <><h2 className="text-xl font-semibold">{title}</h2>{note && <p className="mt-1 text-muted">{note}</p>}<div className="mt-5 space-y-5">{children}</div>{error && <Notice tone="bad" className="mt-4">{error}</Notice>}{onSubmit && <div className="mt-5 flex items-center gap-3"><Button type="submit" busy={busy} disabled={!changed}>Save</Button>{changed && <span className="text-sm text-muted">Not saved yet</span>}</div>}</>
  return <Card id={id} className="scroll-mt-20 p-6">{onSubmit ? <form onSubmit={(e: FormEvent) => { e.preventDefault(); void onSubmit() }}>{body}</form> : body}</Card>
}
/** Form values that follow the saved settings until they are edited. */
function useForm<T extends object>(source: T) {
  const [edited, setEdited] = useState<Partial<T>>({})
  const values = { ...source, ...edited }
  const changed = (Object.keys(edited) as (keyof T)[]).some((k) => JSON.stringify(edited[k]) !== JSON.stringify(source[k]))
  return { values, changed, set: (v: Partial<T>) => setEdited((e) => ({ ...e, ...v })), reset: () => setEdited({}) }
}

function Goals({ s }: { s: Settings }) {
  const { save, busy, error } = useSave()
  const form = useForm({ ielts_type: s.ielts_type as string, target_overall: s.target_overall.toFixed(1), target_speaking: s.target_speaking.toFixed(1), target_writing: s.target_writing.toFixed(1), target_listening: s.target_listening.toFixed(1), target_reading: s.target_reading.toFixed(1), exam_date: s.exam_date ?? '', daily_study_minutes: String(s.daily_study_minutes), preferred_study_time: s.preferred_study_time?.slice(0, 5) ?? '' })
  const v = form.values
  const submit = async () => { if (await save({ ...v, ...Object.fromEntries(['overall', 'speaking', 'writing', 'listening', 'reading'].map((k) => [`target_${k}`, Number(v[`target_${k}` as 'target_overall'])])), exam_date: v.exam_date || null, preferred_study_time: v.preferred_study_time || null, daily_study_minutes: Number(v.daily_study_minutes) })) form.reset() }
  return (
    <Section id="goals" title="Goals and plan" onSubmit={submit} busy={busy} error={error} changed={form.changed}>
      <div><p className="mb-1 text-sm font-semibold">IELTS type</p><Segmented label="IELTS type" value={v.ielts_type} onChange={(ielts_type) => form.set({ ielts_type })} options={[{ value: 'academic', label: 'Academic' }, { value: 'general', label: 'General Training' }]} /></div>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">{(['overall', 'speaking', 'writing', 'listening', 'reading'] as const).map((k) => <Field key={k} label={`${label(k)} target`}>{(i) => <Select id={i} value={v[`target_${k}`]} onChange={(x) => form.set({ [`target_${k}`]: x })} options={BANDS} />}</Field>)}</div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Exam date">{(i) => <Input id={i} type="date" value={v.exam_date} onChange={(e) => form.set({ exam_date: e.target.value })} />}</Field>
        <Field label="Study minutes per day">{(i) => <Input id={i} type="number" min={5} max={960} step={5} required value={v.daily_study_minutes} onChange={(e) => form.set({ daily_study_minutes: e.target.value })} />}</Field>
        <Field label="Preferred study time">{(i) => <Input id={i} type="time" value={v.preferred_study_time} onChange={(e) => form.set({ preferred_study_time: e.target.value })} />}</Field>
      </div>
    </Section>
  )
}
function VocabularySettings({ s }: { s: Settings }) {
  const { save, busy, error } = useSave()
  const [problem, setProblem] = useState('')
  const form = useForm({ daily_new_words: String(s.daily_new_words), daily_review_words: String(s.daily_review_words), srs_intervals: s.srs_intervals.join(', '), srs_mastered_days: String(s.srs_mastered_days) })
  const v = form.values
  const submit = async () => {
    const steps = v.srs_intervals.split(/[,\s]+/).filter(Boolean).map(Number)
    if (steps.some((n) => !Number.isInteger(n) || n < 1)) { setProblem('Write the intervals as whole numbers of days, separated by commas.'); return }
    setProblem('')
    if (await save({ daily_new_words: Number(v.daily_new_words), daily_review_words: Number(v.daily_review_words), srs_intervals: steps, srs_mastered_days: Number(v.srs_mastered_days) })) form.reset()
  }
  return (
    <Section id="vocabulary" title="Vocabulary" onSubmit={submit} busy={busy} error={problem || error} changed={form.changed}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="New words per day">{(i) => <Input id={i} type="number" min={0} max={100} required value={v.daily_new_words} onChange={(e) => form.set({ daily_new_words: e.target.value })} />}</Field>
        <Field label="Reviews per day">{(i) => <Input id={i} type="number" min={0} max={500} required value={v.daily_review_words} onChange={(e) => form.set({ daily_review_words: e.target.value })} />}</Field>
        <Field label="Repetition intervals in days" hint="A word moves one step after “Good” and two after “Easy”.">{(i) => <Input id={i} required value={v.srs_intervals} onChange={(e) => form.set({ srs_intervals: e.target.value })} />}</Field>
        <Field label="Mastered from this interval" hint="In days">{(i) => <Input id={i} type="number" min={7} max={365} required value={v.srs_mastered_days} onChange={(e) => form.set({ srs_mastered_days: e.target.value })} />}</Field>
      </div>
    </Section>
  )
}

function KeyField({ name, state, value, onChange, onRemove }: { name: string; state: Settings['ai_api_key']; value: string; onChange: (value: string) => void; onRemove: () => void }) {
  return (
    <div>
      <Field label={name} hint={state.unreadable ? 'The saved key cannot be read on this computer. Enter it again.' : state.configured ? `A key is saved (${state.hint || 'hidden'}). Leave this empty to keep it.` : 'The key is encrypted and stored on this computer. It is never shown again.'}>{(i) => <Input id={i} type="password" autoComplete="off" spellCheck={false} value={value} placeholder={state.configured ? '••••••••' : ''} onChange={(e) => onChange(e.target.value)} />}</Field>
      {(state.configured || state.unreadable) && <Confirm danger title="Remove the saved key?" action="Remove key" onConfirm={onRemove} trigger={<Button variant="quiet" size="text" className="mt-1">Remove saved key</Button>}>Features that need this service stop working until you enter a new key.</Confirm>}
    </div>
  )
}

function AiSettings({ s }: { s: Settings }) {
  const { save, busy, error } = useSave()
  const [key, setKey] = useState('')
  const [test, setTest] = useState<{ ok: boolean; text: string } | 'running' | null>(null)
  const form = useForm({ ai_provider: s.ai_provider as string, ai_base_url: s.ai_base_url, ai_model: s.ai_model })
  const v = form.values
  const claude = v.ai_provider === 'anthropic'
  const submit = async () => { const r = await save({ ...v, ...(key.trim() ? { ai_api_key: key.trim() } : {}) }); if (r) { setKey(''); form.reset(); setTest(null) } }
  const check = async () => { setTest('running'); try { const r = await api.post<{ model: string }>('/settings/test-ai'); setTest({ ok: true, text: `The connection works. Model: ${r.model}` }) } catch (e) { setTest({ ok: false, text: message(e) }) } }
  return (
    <Section id="ai" title="AI examiner" onSubmit={submit} busy={busy} error={error} changed={form.changed || Boolean(key.trim())} note="Optional. The application works completely without it: all exercises, tests, scores, vocabulary, statistics and the offline check run on this computer.">
      <div className="grid gap-x-8 gap-y-2 rounded-lg bg-sunken p-4 text-[0.95rem] sm:grid-cols-2"><div><p className="font-semibold">Works offline</p><p className="text-muted">Grammar and spelling check, structure, vocabulary range, word counts, estimated bands with low confidence.</p></div><div><p className="font-semibold">Needs an AI service</p><p className="text-muted">Examiner feedback on ideas and arguments, improved versions, new questions, passages, exercises and word entries.</p></div></div>
      <Field label="AI service">{(i) => <Select id={i} value={v.ai_provider} onChange={(ai_provider) => { form.set({ ai_provider, ai_model: '', ai_base_url: '' }); setTest(null) }} options={[{ value: 'none', label: 'None (offline check only)' }, { value: 'anthropic', label: 'Claude (Anthropic)' }, { value: 'openai', label: 'OpenAI or a compatible service' }]} />}</Field>
      {v.ai_provider !== 'none' && (
        <>
          <KeyField name={claude ? 'Claude API key' : 'API key'} state={v.ai_provider === s.ai_provider ? s.ai_api_key : { configured: false, hint: '' }} value={key} onChange={setKey} onRemove={() => void save({ ai_api_key: '' }, 'The key was removed.')} />
          <div className="grid gap-4 sm:grid-cols-2">
            {claude ? <Field label="Model">{(i) => <Select id={i} value={v.ai_model || s.default_claude_model} onChange={(ai_model) => form.set({ ai_model })} options={[...new Set([...s.claude_models, ...(v.ai_model ? [v.ai_model] : [])])].map((m) => ({ value: m, label: m === s.default_claude_model ? `${m} (recommended)` : m }))} />}</Field> : <Field label="Model" hint="The exact name used by your service">{(i) => <Input id={i} required value={v.ai_model} onChange={(e) => form.set({ ai_model: e.target.value })} />}</Field>}
            <Field label="Address (optional)" hint={claude ? 'Only for a proxy' : 'For a compatible or local service, for example http://127.0.0.1:11434/v1'}>{(i) => <Input id={i} type="url" value={v.ai_base_url} onChange={(e) => form.set({ ai_base_url: e.target.value })} />}</Field>
          </div>
          {claude && <p className="text-sm text-muted">Anthropic keeps requests to the recommended model for 30 days. An organisation with zero data retention must choose another model.</p>}
          <Notice>Your answers are sent to this service when you ask for an AI assessment. The provider may charge for each request.</Notice>
          <div className="flex flex-wrap items-center gap-3"><Button variant="outline" disabled={!s.ai_ready || form.changed || Boolean(key)} busy={test === 'running'} onClick={() => void check()}>Test connection</Button>{form.changed || key ? <span className="text-sm text-muted">Save first, then test.</span> : test && test !== 'running' && <span role="status" className={cn('font-semibold', test.ok ? 'text-good' : 'text-bad')}>{test.text}</span>}</div>
        </>
      )}
    </Section>
  )
}

function AudioSection({ s }: { s: Settings }) {
  const { save, busy, error } = useSave()
  const [key, setKey] = useState('')
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const form = useForm({ transcription_provider: s.transcription_provider as string, transcription_base_url: s.transcription_base_url, transcription_model: s.transcription_model, pronunciation_model: s.pronunciation_model, audio_settings: s.audio_settings })
  const v = form.values
  const audio = v.audio_settings
  const setAudio = (value: Partial<AudioSettings>) => form.set({ audio_settings: { ...audio, ...value } })
  const list = () => void navigator.mediaDevices?.enumerateDevices().then((d) => setDevices(d.filter((x) => x.kind === 'audioinput' && x.deviceId))).catch(() => {})
  useEffect(list, [])
  const submit = async () => { if (await save({ ...v, ...(key.trim() ? { transcription_api_key: key.trim() } : {}) })) { setKey(''); form.reset() } }
  const service = v.transcription_provider === 'openai' || Boolean(v.pronunciation_model) || v.transcription_provider === 'service'
  const [connect, setConnect] = useState(Boolean(s.transcription_base_url || s.pronunciation_model))
  return (
    <Section id="audio" title="Audio and transcription" onSubmit={submit} busy={busy} error={error} changed={form.changed || Boolean(key.trim())} note="Recordings are stored in the data folder of the application.">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Microphone">{(i) => <Select id={i} value={audio.device_id} onChange={(device_id) => setAudio({ device_id })} options={[{ value: '', label: 'Default microphone' }, ...devices.map((d, n) => ({ value: d.deviceId, label: d.label || `Microphone ${n + 1}` })), ...(audio.device_id && !devices.some((d) => d.deviceId === audio.device_id) ? [{ value: audio.device_id, label: 'Saved microphone (not connected)' }] : [])]} />}</Field>
        <Field label="Recording quality">{(i) => <Select id={i} value={String(audio.bitrate)} onChange={(x) => setAudio({ bitrate: Number(x) })} options={[{ value: '32000', label: 'Small files (32 kbit/s)' }, { value: '64000', label: 'Standard (64 kbit/s)' }, { value: '128000', label: 'High (128 kbit/s)' }]} />}</Field>
      </div>
      <MicrophoneTest settings={audio} onAllowed={list} />
      <div className="space-y-3"><Switch checked={audio.noise_suppression} onChange={(x) => setAudio({ noise_suppression: x })} label="Reduce background noise" /><Switch checked={audio.echo_cancellation} onChange={(x) => setAudio({ echo_cancellation: x })} label="Cancel echo" /><Switch checked={audio.auto_gain} onChange={(x) => setAudio({ auto_gain: x })} label="Adjust the volume automatically" /></div>
      <Field label="Transcription">{(i) => <Select id={i} value={v.transcription_provider} onChange={(transcription_provider) => { form.set({ transcription_provider }); if (transcription_provider === 'openai') setConnect(true) }} options={[{ value: 'browser', label: 'Live, by the browser' }, { value: 'whisper', label: 'On this computer (Whisper)' }, { value: 'openai', label: 'Online service (OpenAI-compatible)' }, { value: 'manual', label: 'I type the transcript myself' }]} />}</Field>
      {v.transcription_provider === 'browser' && (canTranscribeLive() ? <><Switch checked={audio.live_transcription === 'on'} onChange={(x) => setAudio({ live_transcription: x ? 'on' : 'off' })} label="Use live transcription" hint="Your browser may send the audio to an internet speech service (Google in Chrome, Microsoft in Edge)." /></> : <Notice tone="warn">This browser has no speech recognition. Use Chrome or Edge, or choose another method.</Notice>)}
      {v.transcription_provider === 'whisper' && (s.whisper_installed ? <Notice tone="good">Whisper is installed. The language model is downloaded once at the first use; afterwards it works offline.</Notice> : <Notice tone="warn" title="Whisper is not installed yet">Close the application and run install-offline-transcription.bat once. Then choose this method again.</Notice>)}
      <div className="border-t pt-5"><Switch checked={connect || service} onChange={(x) => { setConnect(x); if (!x) form.set({ pronunciation_model: '', ...(v.transcription_provider === 'openai' ? { transcription_provider: 'browser' } : {}) }) }} label="Speech service for transcription and pronunciation" hint="Optional. A pronunciation band is only given when a model has heard your recording." /></div>
      {(connect || service) && (
        <>
          <KeyField name="Speech service API key" state={s.transcription_api_key} value={key} onChange={setKey} onRemove={() => void save({ transcription_api_key: '' }, 'The key was removed.')} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field className="sm:col-span-2" label="Address" hint="For OpenAI: https://api.openai.com/v1">{(i) => <Input id={i} type="url" value={v.transcription_base_url} onChange={(e) => form.set({ transcription_base_url: e.target.value })} />}</Field>
            <Field label="Transcription model">{(i) => <Input id={i} value={v.transcription_model} onChange={(e) => form.set({ transcription_model: e.target.value })} />}</Field>
            <Field label="Pronunciation model (accepts audio)" hint="Leave empty to switch pronunciation bands off.">{(i) => <Input id={i} value={v.pronunciation_model} onChange={(e) => form.set({ pronunciation_model: e.target.value })} />}</Field>
          </div>
          <Notice>With these settings, recordings are sent to the service you enter here.</Notice>
        </>
      )}
    </Section>
  )
}
function MicrophoneTest({ settings, onAllowed }: { settings: AudioSettings; onAllowed: () => void }) {
  const [running, setRunning] = useState(false)
  const [problem, setProblem] = useState('')
  const [heard, setHeard] = useState(false)
  const bar = useRef<HTMLSpanElement>(null)
  const stop = useRef(() => {})
  useEffect(() => () => stop.current(), [])
  const start = async () => {
    setProblem(''); setHeard(false)
    try {
      const stream = await openMicrophone(settings)
      onAllowed()
      const context = new AudioContext()
      const analyser = context.createAnalyser()
      context.createMediaStreamSource(stream).connect(analyser)
      const wave = new Uint8Array(analyser.fftSize)
      const timer = setInterval(() => { analyser.getByteTimeDomainData(wave); const peak = wave.reduce((m, x) => Math.max(m, Math.abs(x - 128)), 0) / 128; if (bar.current) bar.current.style.width = `${Math.min(100, peak * 160)}%`; if (peak > 0.08) setHeard(true) }, 80)
      const end = setTimeout(() => stop.current(), 15_000)
      stop.current = () => { clearInterval(timer); clearTimeout(end); stream.getTracks().forEach((t) => t.stop()); void context.close(); stop.current = () => {}; setRunning(false) }
      setRunning(true)
    } catch (e) { setProblem(message(e)) }
  }
  return (
    <div className="flex flex-wrap items-center gap-3"><Button variant="outline" onClick={() => (running ? stop.current() : void start())}><Mic aria-hidden />{running ? 'Stop test' : 'Test microphone'}</Button>
      {running && <span className="h-2.5 min-w-32 flex-1 overflow-hidden rounded-full bg-sunken" aria-hidden><span ref={bar} className="block h-full rounded-full bg-good" /></span>}
      <span role="status" className={cn('text-sm', heard ? 'font-semibold text-good' : 'text-muted')}>{heard ? 'Your microphone works.' : running ? 'Say a few words.' : ''}</span>{problem && <Notice tone="warn" className="w-full">{problem}</Notice>}</div>
  )
}

function Appearance({ s }: { s: Settings }) {
  const { save, error } = useSave()
  return (
    <Section id="appearance" title="Appearance and language" error={error}>
      <div><p className="mb-1 text-sm font-semibold">Theme</p><Segmented label="Theme" value={s.theme} onChange={(theme) => void save({ theme }, '')} options={[{ value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }, { value: 'system', label: 'Like Windows' }]} /></div>
      <div><p className="mb-1 text-sm font-semibold">Grammar explanations</p><Segmented label="Grammar explanations" value={s.explanation_language} onChange={(explanation_language) => void save({ explanation_language })} options={[{ value: 'en', label: 'English' }, { value: 'az', label: 'Azərbaycanca' }, { value: 'both', label: 'Both' }]} /><p className="mt-1 text-sm text-muted">Topic introductions, and explanations written by the AI examiner. The interface stays in English.</p></div>
    </Section>
  )
}

interface BinItem { kind: string; id: number; title: string; deleted_at: string }
const KIND: Record<string, string> = { speaking_answer: 'Speaking answer', recording: 'Recording', writing_answer: 'Writing answer', attempt: 'Test result', word: 'Word', grammar_error: 'Mistake', mock: 'Mock exam', task: 'Task' }
function DataSection() {
  const client = useQueryClient()
  const backups = useQuery({ queryKey: ['backups'], queryFn: () => api.get<{ items: Backup[]; folder: string; keep_automatic: number }>('/data/backups') })
  const bin = useQuery({ queryKey: ['bin'], queryFn: () => api.get<BinItem[]>('/data/recycle-bin') })
  const [busy, setBusy] = useState('')
  const [all, setAll] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const act = async (name: string, run: () => Promise<unknown>, done?: string) => { setBusy(name); try { await run(); if (done) toast.success(done); await client.invalidateQueries({ queryKey: ['backups'] }) } catch (e) { toast.error(message(e)) } finally { setBusy('') } }
  const restore = (b: Backup) => act(b.name, async () => { await api.post(`/data/backups/${encodeURIComponent(b.name)}/restore`, { confirm: 'RESTORE' }); toast.success('The backup was restored. The application reloads now.'); setTimeout(() => window.location.assign('/'), 1200) })
  const upload = (f: File) => act('upload', () => { const form = new FormData(); form.set('file', f); return api.upload('POST', '/data/backups/upload', form) }, 'The backup file was added to the list. You can restore it now.')
  const item = async (i: BinItem, method: 'restore' | 'purge') => { try { if (method === 'restore') await api.post(`/data/recycle-bin/${i.kind}/${i.id}/restore`); else await api.delete(`/data/recycle-bin/${i.kind}/${i.id}`); toast.success(method === 'restore' ? 'Restored.' : 'Deleted for good.'); void client.invalidateQueries() } catch (e) { toast.error(message(e)) } }
  return (
    <Section id="data" title="Backup and data" note="A backup contains the complete database and all recordings of every account on this computer.">
      <div className="flex flex-wrap gap-2"><Button busy={busy === 'create'} onClick={() => void act('create', () => api.post('/data/backups'), 'The backup is ready.')}>Create backup now</Button><Button variant="outline" busy={busy === 'upload'} onClick={() => file.current?.click()}><Upload aria-hidden />Add a backup file</Button><a href="/api/data/export" download className="inline-flex min-h-10 items-center gap-2 rounded-lg border px-4 font-semibold hover:bg-sunken"><Download className="size-4" aria-hidden />Export my data (JSON)</a>
        <input ref={file} type="file" accept=".zip,application/zip" hidden aria-label="Backup file" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void upload(f) }} /></div>
      <Loaded of={backups}>{(d) => <div><p className="mb-2 text-sm text-muted">Automatic backups are made once a day at the first start; the newest {d.keep_automatic} are kept. Folder: <span className="break-all">{d.folder}</span></p>{!d.items.length ? <p className="text-muted">No backups yet.</p> : <><ul className="divide-y rounded-lg border">{(all ? d.items : d.items.slice(0, 5)).map((b) => (
        <li key={b.name} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5"><span className="min-w-0 flex-1 basis-56"><span className="font-semibold">{dateTime(b.created_at)}</span> <Badge>{label(b.label)}</Badge><span className="block text-sm text-muted">{megabytes(b.size_bytes)} · {plural(b.recordings, 'recording')} · version {b.version}</span></span>
          <a href={`/api/data/backups/${encodeURIComponent(b.name)}`} download aria-label={`Download the backup of ${dateTime(b.created_at)}`} className="grid size-9 place-items-center rounded-lg hover:bg-sunken"><Download className="size-4" /></a>
          <Confirm danger typed="RESTORE" title="Restore this backup?" action="Restore backup" onConfirm={() => restore(b)} trigger={<Button size="sm" variant="outline" busy={busy === b.name}><RotateCcw aria-hidden />Restore</Button>}>All current answers, recordings, words and results of every account are replaced by the state of {dateTime(b.created_at)}. The current state is saved as a safety backup first.</Confirm>
          <Confirm danger title="Delete this backup?" action="Delete backup" onConfirm={() => act(b.name, () => api.delete(`/data/backups/${encodeURIComponent(b.name)}`), 'The backup was deleted.')} trigger={<Button size="iconSm" variant="ghost" aria-label={`Delete the backup of ${dateTime(b.created_at)}`}><Trash2 /></Button>}>The file is removed from the backup folder for good.</Confirm></li>))}</ul>{d.items.length > 5 && <Button variant="quiet" size="text" className="mt-2" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${d.items.length}`}</Button>}</>}</div>}</Loaded>
      <div><h3 className="mb-2 font-semibold">Recycle bin</h3><Loaded of={bin}>{(items) => !items.length ? <p className="text-muted">The recycle bin is empty.</p> : <ul className="max-h-96 divide-y overflow-y-auto rounded-lg border">{items.map((i) => <li key={`${i.kind}-${i.id}`} className="flex flex-wrap items-center gap-2 px-4 py-2"><span className="min-w-0 flex-1 basis-56"><span className="line-clamp-1">{i.title}</span><span className="text-sm text-muted">{KIND[i.kind]} · deleted {dateTime(i.deleted_at)}</span></span><Button size="sm" variant="outline" onClick={() => void item(i, 'restore')}>Restore</Button><Confirm danger title="Delete for good?" action="Delete for good" onConfirm={() => item(i, 'purge')} trigger={<Button size="iconSm" variant="ghost" aria-label={`Delete for good: ${i.title}`}><Trash2 /></Button>}>“{i.title}” cannot be restored afterwards.</Confirm></li>)}</ul>}</Loaded></div>
    </Section>
  )
}

function Account() {
  const { data: health } = useHealth()
  const [v, setV] = useState({ current: '', next: '', repeat: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async () => {
    if (v.next !== v.repeat) { setError('The two new passwords are different.'); return }
    setBusy(true); setError('')
    try { await api.post('/auth/password', { current_password: v.current, new_password: v.next }); setV({ current: '', next: '', repeat: '' }); toast.success('Your password was changed.') } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  const field = (key: keyof typeof v, name: string, hint?: string) => <Field label={name} hint={hint}>{(i) => <Input id={i} type="password" required minLength={key === 'current' ? 1 : 8} autoComplete={key === 'current' ? 'current-password' : 'new-password'} value={v[key]} onChange={(e) => setV({ ...v, [key]: e.target.value })} />}</Field>
  return (
    <><Section id="account" title="Change password" onSubmit={submit} busy={busy} error={error} changed={Boolean(v.current && v.next)}><div className="grid gap-4 sm:grid-cols-3">{field('current', 'Current password')}{field('next', 'New password', 'At least 8 characters')}{field('repeat', 'Repeat new password')}</div></Section>
      <p className="text-sm text-muted">{health?.application}, version {health?.version}. Bands in this application are practice estimates. IELTS is a trademark of its owners, who are not connected with this application. Dictionary: Princeton WordNet and CMUdict.</p></>
  )
}
