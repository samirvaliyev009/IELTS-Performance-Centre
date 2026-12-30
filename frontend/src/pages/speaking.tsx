import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Check, Play, Sparkles, Volume2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { AssessActions, QuestionWorkspace, SpeakingModel, SpeakingResult, TranscriptEditor, useSpeakingAnswer } from '@/components/speaking-workspace'
import { AudioPlayer, RecorderPanel, useRecorder, type Take } from '@/components/recorder'
import { Badge, Button, Card, CardHead, Confirm, Empty, Field, Input, LinkButton, Loaded, NotConfigured, Notice, PageHead, Pager, Progress, Segmented, Spinner, Textarea } from '@/components/ui'
import { api, message, query } from '@/lib/api'
import { speak } from '@/lib/audio'
import { useDebounced, usePageTitle, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { Recording, SpeakingAnswer, SpeakingQuestion } from '@/lib/types'
import { band, clock, cn, dateTime, plural } from '@/lib/utils'

const questions = (part: number, extra: Record<string, string | number> = {}) => api.get<SpeakingQuestion[]>(`/speaking/questions${query({ part, ...extra })}`)
const BACK = { to: '/speaking', label: 'Speaking' }

export function SpeakingPage() {
  usePageTitle('Speaking')
  const parts = [
    { to: '/speaking/part1', title: 'Part 1: Interview', text: 'Short questions about familiar topics. Answer in two or three sentences.', note: '18 topics' },
    { to: '/speaking/part2', title: 'Part 2: Cue card', text: 'One minute to prepare, then speak for up to two minutes.', note: '12 cue cards with timer' },
    { to: '/speaking/part3', title: 'Part 3: Discussion', text: 'Abstract questions linked to the cue card. Aim for 80 to 120 words.', note: '60 questions' },
    { to: '/speaking/pronunciation', title: 'Pronunciation Lab', text: 'Difficult sounds, stress and reading aloud. Listen, record and compare.', note: '8 sound sets' },
  ]
  return (
    <>
      <PageHead title="Speaking" note="Record or type your answers. You get criterion bands, corrections and a model answer." />
      <Recoverable />
      <div className="grid gap-4 sm:grid-cols-2">
        {parts.map((p) => <Link key={p.to} to={p.to} className="group rounded-card border bg-surface p-5 transition-colors hover:border-accent-text"><h2 className="flex items-center justify-between text-xl font-semibold">{p.title}<ArrowRight className="size-5 text-faint group-hover:text-accent-text" aria-hidden /></h2><p className="mt-1 text-muted">{p.text}</p><p className="mt-3 text-sm font-semibold text-accent-text">{p.note}</p></Link>)}
      </div>
      <History />
    </>
  )
}

/** Recordings that were interrupted by a crash or a closed window. */
function Recoverable() {
  const client = useQueryClient()
  const { data } = useQuery({ queryKey: ['speaking', 'recoverable'], queryFn: () => api.get<Recording[]>('/speaking/recordings/recoverable') })
  const act = useMutation({
    mutationFn: ({ r, keep }: { r: Recording; keep: boolean }) => { if (!keep) return api.delete(`/speaking/recordings/${r.id}`); const form = new FormData(); form.set('duration', '0'); return api.upload('POST', `/speaking/recordings/${r.id}/finish`, form) },
    onSuccess: (_, { keep }) => { toast.success(keep ? 'The recording was saved with its answer.' : 'The recording was moved to the recycle bin.'); void client.invalidateQueries({ queryKey: ['speaking'] }) },
    onError: (e) => toast.error(message(e)),
  })
  if (!data?.length) return null
  return (
    <Notice tone="warn" title="Interrupted recordings were found" className="mb-6">
      <ul className="mt-1 space-y-2">{data.map((r) => <li key={r.id} className="flex flex-wrap items-center justify-between gap-2"><span className="min-w-0">{r.question || 'Recording'} <span className="text-muted">· {dateTime(r.created_at)}{r.duration_seconds ? `, about ${clock(r.duration_seconds)}` : ''}</span></span><span className="flex gap-2"><Button size="sm" onClick={() => act.mutate({ r, keep: true })}>Keep</Button><Button size="sm" variant="outline" onClick={() => act.mutate({ r, keep: false })}>Discard</Button></span></li>)}</ul>
    </Notice>
  )
}

function History() {
  const [part, setPart] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  const search = useDebounced(q)
  useEffect(() => setOffset(0), [part, search])
  const answers = useQuery({ queryKey: ['speaking', 'answers', part, search, offset], queryFn: () => api.get<{ total: number; items: SpeakingAnswer[] }>(`/speaking/answers${query({ part, q: search, offset, limit: 10 })}`), placeholderData: (p) => p })
  return (
    <section className="mt-10">
      <CardHead title="Your answers"><Segmented label="Part" value={part} onChange={setPart} options={[{ value: '', label: 'All' }, { value: '1', label: 'Part 1' }, { value: '2', label: 'Part 2' }, { value: '3', label: 'Part 3' }]} /><Input aria-label="Search answers" placeholder="Search" className="w-44" value={q} onChange={(e) => setQ(e.target.value)} /></CardHead>
      <Loaded of={answers}>{(d) => d.total === 0 ? <Empty title={q || part ? 'No answers match' : 'No answers yet'}>{q || part ? 'Try another search.' : 'Choose a part above and answer your first question.'}</Empty> : (
        <><ul className="divide-y rounded-card border bg-surface">{d.items.map((a) => (
          <li key={a.id}><Link to={`/speaking/answers/${a.id}`} className="flex items-center gap-4 px-5 py-3 hover:bg-sunken">
            <span className="min-w-0 flex-1"><span className="line-clamp-1 font-semibold">{a.question.question}</span><span className="tnum text-sm text-muted">Part {a.question.part} · {dateTime(a.created_at)} · {a.words} words{a.recordings.length > 0 && ' · recorded'}{a.mock_id && ' · mock exam'}</span></span>
            {a.overall === null ? <Badge>{a.status === 'assessed' ? 'In exam report' : 'Not assessed'}</Badge> : <span className="tnum text-xl font-semibold">{band(a.overall)}</span>}
          </Link></li>))}</ul><Pager total={d.total} offset={offset} limit={10} onChange={setOffset} /></>
      )}</Loaded>
    </section>
  )
}

export function SpeakingAnswerPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const refresh = useRefreshProgress()
  usePageTitle('Speaking answer')
  const data = useQuery({ queryKey: ['speaking', 'answer', id], queryFn: () => api.get<SpeakingAnswer>(`/speaking/answers/${id}`), staleTime: 0, gcTime: 0 })
  const remove = async () => { try { await api.delete(`/speaking/answers/${id}`); refresh('speaking'); toast.success('The answer was moved to the recycle bin.'); navigate('/speaking') } catch (e) { toast.error(message(e)) } }
  return <Loaded of={data}>{(a) => (
    <>
      <PageHead back={BACK} title={a.question.question} note={`Part ${a.question.part} · ${a.question.topic} · ${dateTime(a.created_at)}`}><Confirm danger title="Delete this answer?" action="Delete answer" onConfirm={remove} trigger={<Button variant="outline">Delete</Button>}>The answer and its recordings move to the recycle bin in Settings.</Confirm></PageHead>
      {a.question.bullets.length > 0 && <ul className="mb-5 list-disc pl-5">{a.question.bullets.map((b) => <li key={b}>{b}</li>)}</ul>}
      <QuestionWorkspace question={a.question} answer={a} target={TARGET[a.question.part]} rows={a.question.part === 1 ? 5 : 9} maxSeconds={a.question.part === 2 ? 120 : undefined} />
    </>
  )}</Loaded>
}
const TARGET: Record<number, [number, number]> = { 1: [30, 60], 2: [200, 260], 3: [80, 120] }

function GenerateButton({ part, topic, onDone }: { part: 1 | 2 | 3; topic?: string; onDone: (created: SpeakingQuestion[]) => void }) {
  const { data: settings } = useSettings()
  const [asked, setAsked] = useState(false)
  const generate = useMutation({ mutationFn: () => api.post<SpeakingQuestion[]>('/speaking/generate', { part, topic: topic ?? '' }), onSuccess: onDone, onError: (e) => toast.error(message(e)) })
  return <><Button variant="outline" busy={generate.isPending} onClick={() => (settings?.ai_ready ? generate.mutate() : setAsked(true))}><Sparkles aria-hidden />{part === 2 ? 'New cue card with AI' : 'New questions with AI'}</Button>{asked && !settings?.ai_ready && <div className="w-full"><NotConfigured what="Creating new questions" /></div>}</>
}

/* ----------------------------------------------------------------- Part 1 */
export function Part1Page() {
  usePageTitle('Speaking Part 1')
  const [params, setParams] = useSearchParams()
  const topic = params.get('topic')
  const topics = useQuery({ queryKey: ['speaking', 'topics'], queryFn: () => api.get<{ topic: string; questions: number; answered: number }[]>('/speaking/topics') })
  if (topic) return <Part1Topic key={topic} topic={topic} onBack={() => setParams({})} />
  return (
    <>
      <PageHead back={BACK} title="Part 1: Interview" note="Choose a topic. The examiner asks one question at a time." />
      <Loaded of={topics}>{(list) => (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{list.map((t) => (
          <li key={t.topic}><button type="button" onClick={() => setParams({ topic: t.topic })} className="w-full rounded-card border bg-surface px-4 py-3 text-left hover:border-accent-text"><span className="flex items-baseline justify-between gap-2"><span className="font-semibold">{t.topic}</span><span className="tnum text-sm text-muted">{t.answered}/{t.questions}</span></span><Progress className="mt-2 h-1.5" value={t.answered} max={t.questions} label={`${t.topic}: answered questions`} /></button></li>
        ))}</ul>
      )}</Loaded>
    </>
  )
}
function Part1Topic({ topic, onBack }: { topic: string; onBack: () => void }) {
  const client = useQueryClient()
  const list = useQuery({ queryKey: ['speaking', 'questions', 1, topic], queryFn: () => questions(1, { topic }) })
  const [index, setIndex] = useState(0)
  const [prep, setPrep] = useState('0')
  return (
    <>
      <button type="button" onClick={onBack} className="mb-1 text-sm font-semibold text-accent-text underline-offset-4 hover:underline">← All topics</button>
      <PageHead title={topic} note="Give a direct answer, then add a reason or an example.">
        <Segmented label="Preparation time" value={prep} onChange={setPrep} options={[{ value: '0', label: 'No timer' }, { value: '10', label: '10 s' }, { value: '20', label: '20 s' }]} />
        <GenerateButton part={1} topic={topic} onDone={(created) => { toast.success(`${plural(created.length, 'new question')} added.`); void client.invalidateQueries({ queryKey: ['speaking'] }).then(() => setIndex(list.data?.length ?? 0)) }} />
      </PageHead>
      <Loaded of={list}>{(items) => {
        if (!items.length) return <Empty title="This topic does not exist">Go back and choose a topic from the list.</Empty>
        const q = items[Math.min(index, items.length - 1)]
        return (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-3">
              <span className="tnum text-sm text-muted">Question {index + 1} of {items.length}</span>
              <span className="flex gap-1.5" aria-hidden>{items.map((i, n) => <span key={i.id} className={cn('h-1.5 w-5 rounded-full', n === index ? 'bg-accent' : i.answered ? 'bg-good' : 'bg-line-strong')} />)}</span>
              <span className="ml-auto flex gap-2"><Button variant="outline" size="sm" disabled={index === 0} onClick={() => setIndex(index - 1)}><ArrowLeft aria-hidden />Previous</Button><Button variant="outline" size="sm" disabled={index >= items.length - 1} onClick={() => setIndex(index + 1)}>Next question<ArrowRight aria-hidden /></Button></span>
            </div>
            <div className="flex items-start gap-3"><h2 className="font-serif text-[1.6rem] leading-snug">{q.question}</h2><ListenButton text={q.question} /></div>
            {Number(prep) > 0 && <PrepTimer key={`${q.id}-${prep}`} seconds={Number(prep)} />}
            <QuestionWorkspace key={q.id} question={q} target={TARGET[1]} />
          </div>
        )
      }}</Loaded>
    </>
  )
}
function ListenButton({ text, name = 'Listen to the question' }: { text: string; name?: string }) {
  return <Button variant="ghost" size="iconSm" aria-label={name} onClick={() => { if (!speak(text)) toast.error('No English voice is installed on this computer.') }}><Volume2 /></Button>
}
function PrepTimer({ seconds }: { seconds: number }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => { if (left <= 0) return; const t = setTimeout(() => setLeft(left - 1), 1000); return () => clearTimeout(t) }, [left])
  return <p role="timer" className={cn('tnum font-semibold', left ? 'text-muted' : 'text-good')}>{left ? `Preparation: ${left} s` : 'Start speaking now.'}</p>
}

/* ------------------------------------------------------- Part 2 and Part 3 */
export function CueCardsPage({ part }: { part: 2 | 3 }) {
  usePageTitle(`Speaking Part ${part}`)
  const client = useQueryClient()
  const navigate = useNavigate()
  const cards = useQuery({ queryKey: ['speaking', 'questions', 2], queryFn: () => questions(2) })
  return (
    <>
      <PageHead back={BACK} title={part === 2 ? 'Part 2: Cue card' : 'Part 3: Discussion'} note={part === 2 ? 'Choose a card. The timer runs as in the real exam: 1 minute to prepare, up to 2 minutes to speak.' : 'Every set of five questions belongs to a Part 2 cue card.'}>
        <GenerateButton part={2} onDone={(created) => { void client.invalidateQueries({ queryKey: ['speaking'] }); navigate(`/speaking/part${part}/${created[0].id}`) }} />
      </PageHead>
      <Loaded of={cards}>{(list) => (
        <ul className="grid gap-3 md:grid-cols-2">{list.map((c) => (
          <li key={c.id}><Link to={`/speaking/part${part}/${c.id}`} className="flex h-full items-start justify-between gap-4 rounded-card border bg-surface p-5 hover:border-accent-text"><span><span className="text-sm text-muted">{c.topic}{c.source === 'ai' && ' · created with AI'}</span><span className="block font-serif text-lg leading-snug">{c.question}</span></span>{part === 2 && c.best_band ? <span className="tnum text-right text-xl font-semibold">{band(c.best_band)}<span className="block text-xs font-normal text-muted">best</span></span> : part === 2 && c.answered ? <Badge>Answered</Badge> : null}</Link></li>
        ))}</ul>
      )}</Loaded>
    </>
  )
}

export function Part2Page() {
  const { id } = useParams()
  usePageTitle('Speaking Part 2')
  const card = useQuery({ queryKey: ['speaking', 'question', id], queryFn: () => api.get<SpeakingQuestion>(`/speaking/questions/${id}`) })
  return <Loaded of={card}>{(q) => <Simulator key={q.id} question={q} />}</Loaded>
}

type Stage = 'ready' | 'prepare' | 'speak' | 'review'
/** Preparation and speaking with exam timing. Also used by the mock exams. */
export function usePart2Timing(start: () => Promise<void>, recording: boolean) {
  const [stage, setStage] = useState<Stage>('ready')
  const [left, setLeft] = useState(60)
  const begin = useRef(start)
  begin.current = start
  const talk = useCallback(() => { setStage('speak'); void begin.current() }, [])
  useEffect(() => {
    if (stage !== 'prepare') return
    const end = Date.now() + 60_000
    const t = setInterval(() => { const s = Math.ceil((end - Date.now()) / 1000); setLeft(Math.max(0, s)); if (s <= 0) { clearInterval(t); talk() } }, 250)
    return () => clearInterval(t)
  }, [stage, talk])
  const was = useRef(false)
  useEffect(() => { if (stage === 'speak' && was.current && !recording) setStage('review'); was.current = recording }, [recording, stage])
  return { stage, setStage, left, talk, prepare: () => { setLeft(60); setStage('prepare') } }
}

export function CueCard({ question, children }: { question: SpeakingQuestion; children?: React.ReactNode }) {
  return <Card className="border-line-strong"><p className="font-serif text-xl leading-snug font-semibold">{question.question}</p><p className="mt-3 font-serif">You should say:</p><ul className="mt-1 list-none space-y-0.5 pl-6 font-serif text-lg">{question.bullets.map((b) => <li key={b}>{b}</li>)}</ul>{children}</Card>
}

function Simulator({ question }: { question: SpeakingQuestion }) {
  const session = useSpeakingAnswer(question, { maxSeconds: 120 })
  const { recorder } = session
  const busy = recorder.phase === 'recording' || recorder.phase === 'paused' || recorder.phase === 'saving' || recorder.phase === 'opening'
  const timing = usePart2Timing(recorder.start, busy)
  const { stage } = timing
  const [notes, setNotes] = useState('')
  const [vocabulary, setVocabulary] = useState(false)
  if (session.loading) return <Spinner />
  const shown = stage === 'ready' && (session.text || session.answer?.recordings.length) ? 'review' : stage
  return (
    <>
      <PageHead back={{ to: '/speaking/part2', label: 'All cue cards' }} title={question.topic} note="Speak for one to two minutes and cover all four points."><LinkButton to={`/speaking/part3/${question.id}`} variant="outline">Go to Part 3</LinkButton></PageHead>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-4">
          <CueCard question={question} />
          <Button variant="outline" aria-expanded={vocabulary} onClick={() => setVocabulary(!vocabulary)}>{vocabulary ? 'Hide useful vocabulary' : 'Useful vocabulary'}</Button>
          {vocabulary && <dl className="rounded-card border bg-surface px-5 py-2" data-lookup="speaking">{question.vocabulary.map((v) => <div key={v[0]} className="border-b py-2 last:border-0"><dt className="font-semibold">{v[0]}</dt><dd className="text-[0.95rem] text-muted">{v[1]}</dd></div>)}</dl>}
        </div>
        <Card className="space-y-4">
          {shown === 'ready' && (
            <><h2 className="text-lg font-semibold">Ready?</h2><p className="text-muted">You have one minute to make notes. Recording then starts by itself and stops after two minutes.</p>
              <div className="flex flex-wrap gap-2"><Button size="lg" onClick={timing.prepare}><Play aria-hidden />Start preparation</Button><Button size="lg" variant="outline" onClick={() => timing.setStage('review')}>Type instead</Button></div>
              {recorder.problem && <Notice tone="warn">{recorder.problem}</Notice>}</>
          )}
          {shown === 'prepare' && (
            <><div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Prepare</h2><span role="timer" aria-label="Preparation time left" className="tnum text-3xl font-semibold">{clock(timing.left)}</span></div><Progress value={60 - timing.left} max={60} label="Preparation time" />
              <Field label="Notes" hint="Notes are only for this attempt and are not saved.">{(i) => <Textarea id={i} rows={6} autoFocus value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field><Button onClick={timing.talk}>Start speaking now</Button></>
          )}
          {shown === 'speak' && <><h2 className="text-lg font-semibold">Speak now</h2><RecorderPanel recorder={recorder} maxSeconds={120} />{notes && <div><p className="text-sm font-semibold">Your notes</p><p className="whitespace-pre-wrap text-muted">{notes}</p></div>}{recorder.phase === 'idle' && <Button variant="outline" onClick={() => timing.setStage('review')}>Type instead</Button>}</>}
          {shown === 'review' && (
            <><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-semibold">Your talk</h2>{!busy && <Button size="sm" variant="outline" onClick={timing.prepare}>Repeat with timer</Button>}</div>
              {(busy || recorder.unsaved) && <RecorderPanel recorder={recorder} maxSeconds={120} />}{recorder.problem && !busy && !recorder.unsaved && <Notice tone="warn">{recorder.problem}</Notice>}
              <TranscriptEditor session={session} target={TARGET[2]} rows={11} label="Your talk" /><AssessActions session={session} /></>
          )}
        </Card>
      </div>
      <div className="mt-5 space-y-5"><SpeakingResult session={session} /><SpeakingModel question={question} /></div>
    </>
  )
}

export function Part3Page() {
  const { id } = useParams()
  usePageTitle('Speaking Part 3')
  const card = useQuery({ queryKey: ['speaking', 'question', id], queryFn: () => api.get<SpeakingQuestion>(`/speaking/questions/${id}`) })
  const list = useQuery({ queryKey: ['speaking', 'questions', 3, id], queryFn: () => questions(3, { parent_id: id! }) })
  const [index, setIndex] = useState(0)
  return (
    <>
      <PageHead back={{ to: '/speaking/part3', label: 'All discussions' }} title={card.data ? `Discussion: ${card.data.topic}` : 'Discussion'} note="State your opinion, explain it, give an example and consider another side."><LinkButton to={`/speaking/part2/${id}`} variant="outline">Open the cue card</LinkButton></PageHead>
      <Loaded of={list}>{(items) => items.length === 0 ? <Empty title="No discussion questions">This cue card has no Part 3 questions.</Empty> : (
        <div className="grid gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
          <ol className="space-y-1">{items.map((q, i) => <li key={q.id}><button type="button" onClick={() => setIndex(i)} aria-current={i === index} className={cn('flex w-full gap-2 rounded-lg px-3 py-2 text-left leading-snug', i === index ? 'bg-accent-soft text-accent-text' : 'text-muted hover:bg-sunken')}><span className="tnum font-semibold">{i + 1}</span><span className="flex-1">{q.question}</span>{q.answered && <Check className="mt-1 size-4 text-good" aria-label="answered" />}</button></li>)}</ol>
          <div className="min-w-0 space-y-5"><div className="flex items-start gap-3"><h2 className="font-serif text-[1.6rem] leading-snug">{items[index].question}</h2><ListenButton text={items[index].question} /></div><QuestionWorkspace key={items[index].id} question={items[index]} target={TARGET[3]} rows={8} /></div>
        </div>
      )}</Loaded>
    </>
  )
}

/* ------------------------------------------------------- Pronunciation Lab */
interface Lab { sounds: { key: string; title: string; tip: string; pairs: string[][]; sentences: string[] }[]; read_aloud: { key: string; title: string; focus: string; text: string }[]; self_check: string[] }
export function PronunciationPage() {
  usePageTitle('Pronunciation Lab')
  const { data: settings } = useSettings()
  const lab = useQuery({ queryKey: ['speaking', 'lab'], queryFn: () => api.get<Lab>('/speaking/pronunciation-lab'), staleTime: Infinity })
  const [chosen, setChosen] = useState('')
  return (
    <>
      <PageHead back={BACK} title="Pronunciation Lab" note="Listen to the voice of your computer, record yourself and compare." />
      <Notice className="mb-6">Your own ear is the judge here. {settings?.pronunciation_ready ? 'For a band, record a speaking answer and choose “Assess pronunciation”.' : <>A pronunciation band needs a speech model that hears your voice. You can connect one in <Link to="/settings#audio" className="font-semibold text-accent-text underline underline-offset-4">Settings</Link>.</>} This application never guesses pronunciation from text.</Notice>
      <Loaded of={lab}>{(d) => {
        const sound = d.sounds.find((s) => s.key === chosen)
        const text = d.read_aloud.find((r) => r.key === chosen)
        const key = sound || text ? chosen : d.sounds[0].key
        const s = d.sounds.find((x) => x.key === key)
        const t = d.read_aloud.find((x) => x.key === key)
        return (
          <div className="grid gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
            <nav aria-label="Exercises" className="space-y-4">{[['Sounds and stress', d.sounds], ['Reading aloud', d.read_aloud]].map(([name, items]) => <div key={name as string}><h2 className="mb-1 px-3 text-sm font-semibold text-muted">{name as string}</h2>{(items as { key: string; title: string }[]).map((i) => <button key={i.key} type="button" onClick={() => setChosen(i.key)} aria-current={i.key === key} className={cn('block w-full rounded-lg px-3 py-2 text-left', i.key === key ? 'bg-accent-soft font-semibold text-accent-text' : 'hover:bg-sunken')}>{i.title}</button>)}</div>)}</nav>
            <div className="min-w-0 space-y-5">
              {s && <Card><h2 className="text-xl font-semibold">{s.title}</h2><p className="mt-1">{s.tip}</p><h3 className="mt-5 mb-2 font-semibold">Word pairs</h3><ul className="flex flex-wrap gap-2">{s.pairs.map((p) => <li key={p.join()}><button type="button" onClick={() => { if (!speak(p.map((w) => w.replace(/\s*\(.*?\)/, '')).join(', '), 0.75)) toast.error('No English voice is installed on this computer.') }} className="flex items-center gap-2 rounded-lg border px-3 py-1.5 hover:bg-sunken"><Volume2 className="size-4 text-muted" aria-hidden />{p.join(' – ')}</button></li>)}</ul><h3 className="mt-5 mb-1 font-semibold">Sentences</h3><ul className="divide-y">{s.sentences.map((x, i) => <LabItem key={x} text={x} name={`lab:${s.key}:${i + 1}`} />)}</ul></Card>}
              {t && <Card><h2 className="text-xl font-semibold">{t.title}</h2><p className="mt-1 text-muted">{t.focus}. A slash marks a short pause.</p><ul><LabItem text={t.text} name={`lab:${t.key}`} /></ul></Card>}
              <Card><h2 className="font-semibold">Check yourself</h2><ul className="mt-1 list-disc pl-5">{d.self_check.map((c) => <li key={c}>{c}</li>)}</ul></Card>
            </div>
          </div>
        )
      }}</Loaded>
    </>
  )
}
function LabItem({ text, name }: { text: string; name: string }) {
  const client = useQueryClient()
  const list = useQuery({ queryKey: ['speaking', 'lab-recordings'], queryFn: () => api.get<Recording[]>('/speaking/recordings?lab=true') })
  const mine = (list.data ?? []).filter((r) => r.label === name).slice(0, 2)
  const target = useCallback(async () => ({ label: name }), [name])
  const reload = () => client.invalidateQueries({ queryKey: ['speaking', 'lab-recordings'] })
  const recorder = useRecorder({ target, onSaved: (_: Take) => void reload(), maxSeconds: 90 })
  const heard = mine[0]?.transcript
  return (
    <li className="space-y-3 py-4">
      <div className="flex items-start gap-2"><p className="prose-exam min-w-0 flex-1" data-lookup="speaking">{text}</p><ListenButton text={text} name="Listen to the model" /></div>
      <RecorderPanel recorder={recorder} startLabel="Record" />
      {mine.map((r, i) => <AudioPlayer key={r.id} src={`/api/speaking/recordings/${r.id}/audio`} duration={r.duration_seconds} title={i ? 'Previous recording' : 'Your recording'} onDelete={async () => { try { await api.delete(`/speaking/recordings/${r.id}`); await reload() } catch (e) { toast.error(message(e)) } }} />)}
      {heard && <p className="text-[0.95rem] text-muted">The speech recogniser understood: “{heard}”. If a word is different, say it again more clearly. This is not a score.</p>}
    </li>
  )
}
