import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, Printer, Sparkles, Volume2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { AssessmentView } from '@/components/assessment'
import { COLORS, RankList } from '@/components/charts'
import { RecorderPanel } from '@/components/recorder'
import { TranscriptEditor, useSpeakingAnswer } from '@/components/speaking-workspace'
import { TestRunner } from '@/components/test-player'
import { Badge, Button, Card, CardHead, Confirm, Empty, LinkButton, Loaded, Notice, PageHead, Segmented, Spinner, Tabs } from '@/components/ui'
import { api, message } from '@/lib/api'
import { speak } from '@/lib/audio'
import { useDeadline, useFocusMode, usePageTitle, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { Method, MockExam, MockStage, MockSummary, Skill, SpeakingAnswer, SpeakingQuestion, WritingAnswer } from '@/lib/types'
import { band, clock, cn, countWords, dateTime, EXAM_ORDER, label, minutes, percent } from '@/lib/utils'
import { CueCard, usePart2Timing } from './speaking'
import { TaskPrompt, useWriting, WritingEditor, writingGoal } from './writing'

const KINDS: { kind: string; title: string; text: string }[] = [
  { kind: 'full', title: 'Full mock exam', text: 'Listening, Reading, Writing and Speaking in exam order. About 2 hours 45 minutes; you can take a break between the parts.' },
  { kind: 'single', title: 'One skill', text: 'One complete part under exam conditions.' },
  { kind: 'custom', title: 'Custom exam', text: 'Choose the parts yourself.' },
]
const TIMES: Record<Skill, string> = { listening: 'about 30 min', reading: '60 min', writing: '60 min', speaking: '11–14 min' }

export function MocksPage() {
  usePageTitle('Mock exams')
  const { data: settings } = useSettings()
  const navigate = useNavigate()
  const client = useQueryClient()
  const list = useQuery({ queryKey: ['mocks'], queryFn: () => api.get<MockSummary[]>('/mocks') })
  const [kind, setKind] = useState('full')
  const [chosen, setType] = useState('')
  const [skills, setSkills] = useState<Skill[]>(['speaking', 'writing'])
  const [single, setSingle] = useState<Skill>('speaking')
  const type = chosen || settings?.ielts_type || 'academic'
  const create = useMutation({
    mutationFn: () => api.post<MockExam>('/mocks', kind === 'full' ? { kind: type, ielts_type: type } : kind === 'single' ? { kind: single, ielts_type: type } : { kind: 'custom', ielts_type: type, skills }),
    onSuccess: (m) => { client.setQueryData(['mock', String(m.id)], m); void client.invalidateQueries({ queryKey: ['mocks'] }); navigate(`/mock-exams/${m.id}`) }, onError: (e) => toast.error(message(e)),
  })
  const toggle = (s: Skill) => setSkills((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s]))
  return (
    <>
      <PageHead title="Mock exams" note="Timed practice with automatic submission. All bands are practice estimates, not official IELTS results." />
      <Card className="space-y-5">
        <div role="radiogroup" aria-label="Kind of exam" className="grid gap-3 md:grid-cols-3">{KINDS.map((k) => <button key={k.kind} type="button" role="radio" aria-checked={kind === k.kind} onClick={() => setKind(k.kind)} className={cn('rounded-lg border p-4 text-left', kind === k.kind ? 'border-accent-text bg-accent-soft' : 'hover:bg-sunken')}><span className="text-lg font-semibold">{k.title}</span><span className="mt-1 block text-[0.95rem] text-muted">{k.text}</span></button>)}</div>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented label="IELTS type" value={type} onChange={setType} options={[{ value: 'academic', label: 'Academic' }, { value: 'general', label: 'General Training' }]} />
          {kind === 'single' && <Segmented label="Skill" value={single} onChange={(v) => setSingle(v as Skill)} options={EXAM_ORDER.map((s) => ({ value: s, label: label(s) }))} />}
          {kind === 'custom' && <div className="flex flex-wrap gap-2" role="group" aria-label="Parts">{EXAM_ORDER.map((s) => <button key={s} type="button" role="checkbox" aria-checked={skills.includes(s)} onClick={() => toggle(s)} className={cn('flex min-h-10 items-center gap-2 rounded-lg border px-3 font-semibold', skills.includes(s) ? 'border-accent-text bg-accent-soft' : 'text-muted hover:bg-sunken')}>{skills.includes(s) && <Check className="size-4" aria-hidden />}{label(s)}</button>)}</div>}
          <Button size="lg" className="ml-auto" busy={create.isPending} disabled={kind === 'custom' && !skills.length} onClick={() => create.mutate()}>Prepare exam</Button>
        </div>
      </Card>
      <h2 className="mt-10 mb-4 text-xl font-semibold">Your exams</h2>
      <Loaded of={list}>{(rows) => !rows.length ? <Empty title="No mock exams yet">Your exams and reports are kept here.</Empty> : (
        <ul className="divide-y rounded-card border bg-surface">{rows.map((m) => (
          <li key={m.id}><Link to={`/mock-exams/${m.id}`} className="grid gap-x-6 gap-y-1 px-5 py-4 hover:bg-sunken md:grid-cols-[minmax(0,1fr)_auto_7rem] md:items-center">
            <span><span className="font-semibold">{m.title}</span><span className="tnum block text-sm text-muted">{dateTime(m.started_at)} · {m.ielts_type === 'academic' ? 'Academic' : 'General Training'}</span></span>
            <span className="tnum flex flex-wrap gap-x-5 text-[0.95rem]">{m.skills.map((s) => <span key={s} className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: COLORS[s] }} aria-hidden />{label(s)} <strong>{band(m.bands[s])}</strong></span>)}</span>
            <span className="md:text-right">{m.status === 'in_progress' ? <Badge tone="warn">Continue</Badge> : m.status === 'abandoned' ? <Badge>Stopped</Badge> : m.overall !== null ? <strong className="tnum text-2xl">{band(m.overall)}</strong> : <Badge tone="good">Finished</Badge>}</span>
          </Link></li>))}</ul>
      )}</Loaded>
    </>
  )
}

export function MockPage() {
  const { id } = useParams()
  const client = useQueryClient()
  const navigate = useNavigate()
  const refresh = useRefreshProgress()
  usePageTitle('Mock exam')
  const key = useMemo(() => ['mock', id], [id])
  const data = useQuery({ queryKey: key, queryFn: () => api.get<MockExam>(`/mocks/${id}`), staleTime: 0, gcTime: 0, refetchOnWindowFocus: false, refetchOnReconnect: false })
  const [busy, setBusy] = useState(false)
  const mock = data.data
  const stage = mock?.status === 'in_progress' ? mock.stages[mock.stage_index] : undefined
  useFocusMode(stage?.status === 'running')
  const send = useCallback(async (path: string, body?: object) => {
    setBusy(true)
    try { client.setQueryData(key, await api.post<MockExam>(`/mocks/${id}/${path}`, body)); window.scrollTo(0, 0); void client.invalidateQueries({ queryKey: ['mocks'] }) } catch (e) { toast.error(message(e)); void client.invalidateQueries({ queryKey: key }) } finally { setBusy(false) }
  }, [client, id, key])
  const complete = async () => { await send('complete', { method: 'auto' }); refresh('mocks', 'speaking', 'writing', 'listening', 'reading', 'grammar') }
  const abandon = async () => { await api.post(`/mocks/${id}/abandon`).catch((e) => toast.error(message(e))); void client.invalidateQueries({ queryKey: key }); void client.invalidateQueries({ queryKey: ['mocks'] }) }
  const remove = async () => { try { await api.delete(`/mocks/${id}`); refresh('mocks'); toast.success('The exam was moved to the recycle bin.'); navigate('/mock-exams') } catch (e) { toast.error(message(e)) } }
  return (
    <Loaded of={data}>{(m) => {
      if (busy && stage && stage.status !== 'pending') return <Card className="mx-auto mt-10 max-w-lg text-center"><Spinner label={m.ai_ready && ['writing', 'speaking'].includes(stage.skill) ? 'The AI examiner is reading your answers' : 'Marking your answers'} /><p className="text-muted">Everything is saved. {m.ai_ready && ['writing', 'speaking'].includes(stage.skill) ? 'This can take one or two minutes.' : ''}</p></Card>
      if (stage?.status === 'assessing') return <Card className="mx-auto mt-10 max-w-lg"><h1 className="text-xl font-semibold">Your answers are saved</h1><p className="mt-1 text-muted">The assessment of the {label(stage.skill)} part was interrupted.</p><Button className="mt-4" onClick={() => void complete()}>Finish the assessment</Button></Card>
      if (stage?.status === 'running') {
        const title = `${label(stage.skill)} · ${m.title}`
        if (stage.skill === 'listening' || stage.skill === 'reading') return <TestRunner key={m.material.id} attempt={m.material} title={title} submitLabel={`Finish ${label(stage.skill)}`} onFinished={() => void complete()} />
        if (stage.skill === 'writing') return <WritingStage key={m.stage_index} mock={m} stage={stage} title={title} onFinish={complete} />
        return <SpeakingStage key={m.stage_index} mock={m} title={title} onFinish={complete} />
      }
      const report = m.report
      return (
        <>
          <PageHead back={{ to: '/mock-exams', label: 'Mock exams' }} title={m.title} note={`${dateTime(m.started_at)} · ${m.ielts_type === 'academic' ? 'Academic' : 'General Training'}`}>
            {report && <Button variant="outline" onClick={() => window.print()}><Printer aria-hidden />Print report</Button>}
            {m.status === 'in_progress' ? <Confirm danger title="Stop this exam?" action="Stop exam" onConfirm={abandon} trigger={<Button variant="ghost">Stop exam</Button>}>Finished parts keep their results. The remaining parts cannot be taken later.</Confirm> : <Confirm danger title="Delete this exam?" action="Delete exam" onConfirm={remove} trigger={<Button variant="ghost">Delete</Button>}>The exam and its results move to the recycle bin in Settings.</Confirm>}
          </PageHead>
          {stage && <NextStage mock={m} stage={stage} busy={busy} onStart={() => void send('start')} />}
          {m.status === 'abandoned' && <Notice className="mb-5">This exam was stopped before the end.</Notice>}
          {report ? <ReportView mock={m} onReassess={(skill, method) => send(`reassess/${skill}`, { method })} busy={busy} /> : !stage && <Empty title="No results">No part of this exam was finished.</Empty>}
        </>
      )
    }}</Loaded>
  )
}

const RULES: Record<Skill, string[]> = {
  listening: ['The recording starts immediately and plays only once. It cannot be paused.', 'You have two minutes at the end to check your answers.', 'Spelling counts. Answers over the word limit are wrong.'],
  reading: ['40 questions in 60 minutes. There is no extra time for transfer.', 'You can highlight text and flag questions.', 'The dictionary is switched off.'],
  writing: ['60 minutes for both tasks. Plan about 20 minutes for Task 1 and 40 minutes for Task 2.', 'Task 2 counts twice as much as Task 1.', 'Your text is saved while you type and submitted when the time is over.'],
  speaking: ['Part 1, Part 2 with one minute of preparation, and Part 3.', 'Record your answers one after another. You can also type them.', 'After the last question you check the transcripts. Without a transcript an answer cannot be assessed.'],
}
function NextStage({ mock, stage, busy, onStart }: { mock: MockExam; stage: MockStage; busy: boolean; onStart: () => void }) {
  return (
    <Card className="mb-6 grid gap-8 p-6 md:grid-cols-[15rem_minmax(0,1fr)]">
      <ol className="space-y-1">{mock.stages.map((s, i) => <li key={s.skill} className={cn('flex items-center gap-3 rounded-lg px-3 py-2', i === mock.stage_index ? 'bg-accent-soft font-semibold' : 'text-muted')}><span className="tnum grid size-6 shrink-0 place-items-center rounded-full border text-sm">{s.status === 'completed' ? <Check className="size-4 text-good" strokeWidth={3} aria-label="finished" /> : i + 1}</span><span className="flex-1">{label(s.skill)}</span><span className="tnum text-sm">{s.skill === 'speaking' ? TIMES.speaking : `${s.minutes} min`}</span></li>)}</ol>
      <div><h2 className="text-2xl font-semibold">{mock.stage_index > 0 ? 'Next: ' : ''}{label(stage.skill)}</h2><ul className="mt-3 list-disc space-y-1 pl-5">{RULES[stage.skill].map((r) => <li key={r}>{r}</li>)}</ul>
        {(stage.skill === 'writing' || stage.skill === 'speaking') && !mock.ai_ready && <p className="mt-3 text-muted">No AI service is set up, so this part gets the offline check. You can assess it again with AI later.</p>}
        <Button size="lg" className="mt-5" busy={busy} onClick={onStart}>Start {label(stage.skill)}<ArrowRight aria-hidden /></Button></div>
    </Card>
  )
}

/* ----------------------------------------------------------------- writing */
function WritingStage({ mock, stage, title, onFinish }: { mock: MockExam; stage: MockStage; title: string; onFinish: () => Promise<void> }) {
  const [one, two] = mock.material as WritingAnswer[]
  const [task, setTask] = useState('0')
  const first = useWriting(one, task === '0')
  const second = useWriting(two, task === '1')
  const done = useRef(false)
  const finish = async () => {
    if (done.current) return
    done.current = true
    await Promise.all([first.autosave.flush(), second.autosave.flush()])
    await onFinish()
  }
  const left = useDeadline(stage.deadline, mock.server_now, () => void finish())
  const answer = task === '0' ? one : two
  const writing = task === '0' ? first : second
  const counts = [countWords(first.text), countWords(second.text)]
  const short = [one, two].filter((a, i) => counts[i] < writingGoal(a.question.task, a.question.ielts_type).min).map((a) => `Task ${a.question.task}`)
  return (
    <>
      <div className="sticky top-15 z-20 -mx-4 mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 border-b bg-bg px-4 py-3 sm:-mx-6 sm:px-6">
        <h1 className="text-lg font-semibold">{title}</h1>
        <Segmented label="Task" value={task} onChange={setTask} options={[one, two].map((a, i) => ({ value: String(i), label: `Task ${a.question.task} · ${counts[i]} words` }))} />
        <span role="timer" aria-label="Time left" className={cn('tnum ml-auto text-xl font-semibold', left !== null && left < 300 && 'text-warn', left !== null && left < 60 && 'text-bad')}>{clock(left ?? 0)}</span>
        <Confirm title="Finish Writing?" action="Finish Writing" onConfirm={finish} trigger={<Button>Finish Writing</Button>}>{short.length > 0 && `${short.join(' and ')} ${short.length === 1 ? 'is' : 'are'} below the minimum length. `}You cannot change your texts afterwards.</Confirm>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Card className="lg:max-h-[calc(100dvh-10rem)] lg:overflow-y-auto"><TaskPrompt question={answer.question} /></Card>
        <Card key={answer.id}><WritingEditor writing={writing} question={answer.question} /></Card>
      </div>
    </>
  )
}

/* ---------------------------------------------------------------- speaking */
interface SpokenItem { id: number; transcript: string; words: number; input_mode: 'typed' | 'recorded'; recorded: boolean; question: SpeakingQuestion }
const LIMIT: Record<number, number> = { 1: 60, 2: 120, 3: 120 }
const asAnswer = (m: SpokenItem) => ({ id: m.id, transcript: m.transcript, input_mode: m.input_mode, question: m.question, recordings: [], assessment: null, words: m.words }) as unknown as SpeakingAnswer

function SpeakingStage({ mock, title, onFinish }: { mock: MockExam; title: string; onFinish: () => Promise<void> }) {
  const items = mock.material as SpokenItem[]
  const started = items.findIndex((m) => !m.recorded && !m.words)
  const [index, setIndex] = useState(started < 0 ? items.length : started)
  const item = items[index]
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center gap-4 border-b pb-3"><h1 className="text-lg font-semibold">{title}</h1><span className="tnum text-muted">{item ? `Part ${item.question.part} · question ${index + 1} of ${items.length}` : 'Check your transcripts'}</span>{item && <Confirm title="Go to the transcripts?" action="Finish questions" onConfirm={() => setIndex(items.length)} trigger={<Button variant="ghost" className="ml-auto">Skip the remaining questions</Button>}>Questions without an answer are not assessed.</Confirm>}</div>
      {item ? <SpokenQuestion key={item.id} item={item} last={index === items.length - 1} onNext={() => { setIndex(index + 1); window.scrollTo(0, 0) }} /> : <TranscriptCheck items={items} onBack={() => setIndex(Math.max(0, started))} canGoBack={started >= 0} onFinish={onFinish} />}
    </>
  )
}
function SpokenQuestion({ item, last, onNext }: { item: SpokenItem; last: boolean; onNext: () => void }) {
  const q = item.question
  const [answer] = useState(() => asAnswer(item))
  const session = useSpeakingAnswer(q, { answer, maxSeconds: LIMIT[q.part] })
  const { recorder } = session
  const busy = recorder.phase !== 'idle'
  const timing = usePart2Timing(recorder.start, busy)
  const [typing, setTyping] = useState(false)
  const [notes, setNotes] = useState('')
  useEffect(() => { if (q.part !== 2) speak(q.question, 1); return () => { if ('speechSynthesis' in window) speechSynthesis.cancel() } }, [q])
  const recorded = (session.answer?.recordings.length ?? 0) > 0
  const next = async () => { if (await session.autosave.flush()) onNext() }
  const answered = recorded || countWords(session.text) > 0
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      {q.part === 2 ? <CueCard question={q} /> : <div className="flex items-start gap-3"><h2 className="font-serif text-3xl leading-snug">{q.question}</h2><Button variant="ghost" size="iconSm" aria-label="Repeat the question" onClick={() => { if (!speak(q.question, 1)) toast.error('No English voice is installed on this computer.') }}><Volume2 /></Button></div>}
      <Card className="space-y-4">
        {q.part === 2 && timing.stage === 'prepare' ? <><div className="flex items-center justify-between"><p className="font-semibold">Preparation</p><span role="timer" aria-label="Preparation time left" className="tnum text-3xl font-semibold">{clock(timing.left)}</span></div><textarea aria-label="Notes" rows={5} autoFocus value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Your notes" className="w-full rounded-lg border border-line-strong bg-surface p-3" /><Button onClick={timing.talk}>Start speaking now</Button></>
          : q.part === 2 && !answered && !typing && !busy && timing.stage === 'ready' ? <div className="flex flex-wrap items-center gap-3"><Button size="lg" onClick={timing.prepare}>Start one minute of preparation</Button><Button variant="ghost" onClick={() => setTyping(true)}>Type instead</Button></div>
          : <>{!typing && <RecorderPanel recorder={recorder} maxSeconds={LIMIT[q.part]} startLabel={recorded ? 'Record again' : 'Record my answer'} />}{notes && q.part === 2 && busy && <p className="whitespace-pre-wrap text-muted">{notes}</p>}{recorded && !busy && <p className="flex items-center gap-2 font-semibold text-good"><Check className="size-5" aria-hidden />Your answer is saved.</p>}{typing && <TranscriptEditor session={session} />}{!typing && !busy && !recorded && <Button variant="ghost" onClick={() => setTyping(true)}>Type instead</Button>}</>}
        <div className="flex justify-end border-t pt-4"><Button disabled={!answered || busy} onClick={() => void next()}>{last ? 'Check transcripts' : 'Next question'}<ArrowRight aria-hidden /></Button></div>
      </Card>
    </div>
  )
}
function TranscriptCheck({ items, onBack, canGoBack, onFinish }: { items: SpokenItem[]; onBack: () => void; canGoBack: boolean; onFinish: () => Promise<void> }) {
  const flushers = useRef(new Map<number, () => Promise<boolean>>())
  const answers = useQuery({ queryKey: ['mock-speaking', items.map((i) => i.id).join()], queryFn: () => Promise.all(items.map((i) => api.get<SpeakingAnswer>(`/speaking/answers/${i.id}`))), staleTime: 0, gcTime: 0, refetchOnWindowFocus: false })
  const [words, setWords] = useState<Record<number, number>>({})
  const missing = (answers.data ?? []).filter((a) => (a.recordings.length > 0 || a.words > 0) && (words[a.id] ?? a.words) < 3).length
  const finish = async () => { const ok = await Promise.all([...flushers.current.values()].map((f) => f())); if (ok.every(Boolean)) await onFinish(); else toast.error('Not every transcript could be saved. Please try again.') }
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Notice title="Check what was written down">Listen to your answers and correct the transcripts. Write exactly what you said, with every mistake: the assessment uses these texts.</Notice>
      <Loaded of={answers}>{(list) => <>{list.filter((a) => a.recordings.length > 0 || a.words > 0).map((a) => <CheckItem key={a.id} answer={a} register={(f) => flushers.current.set(a.id, f)} onWords={(n) => setWords((w) => (w[a.id] === n ? w : { ...w, [a.id]: n }))} />)}
        <div className="flex flex-wrap items-center justify-end gap-3 border-t pt-4">{missing > 0 && <span className="mr-auto text-warn">{missing} {missing === 1 ? 'answer has' : 'answers have'} no transcript yet.</span>}{canGoBack && <Button variant="outline" onClick={onBack}>Back to the questions</Button>}<Confirm title="Finish Speaking?" action="Finish Speaking" onConfirm={finish} trigger={<Button>Finish Speaking</Button>}>{missing > 0 ? 'Answers without a transcript are not assessed. ' : ''}You cannot change your answers afterwards.</Confirm></div></>}</Loaded>
    </div>
  )
}
function CheckItem({ answer, register, onWords }: { answer: SpeakingAnswer; register: (flush: () => Promise<boolean>) => void; onWords: (count: number) => void }) {
  const session = useSpeakingAnswer(answer.question, { answer })
  useEffect(() => { register(session.autosave.flush); onWords(countWords(session.text)) })
  return <Card><p className="mb-3 font-semibold"><span className="text-muted">Part {answer.question.part}. </span>{answer.question.question}</p><TranscriptEditor session={session} rows={answer.question.part === 1 ? 3 : 6} /></Card>
}

/* ------------------------------------------------------------------ report */
function ReportView({ mock, onReassess, busy }: { mock: MockExam; onReassess: (skill: Skill, method: Method) => void; busy: boolean }) {
  const report = mock.report!
  const results = EXAM_ORDER.map((s) => report.results.find((r) => r.skill === s)).filter((r) => r !== undefined)
  const speaking = results.find((r) => r.skill === 'speaking')?.details
  return (
    <div className="space-y-5">
      <Card className="p-6">
        <div className="grid gap-8 md:grid-cols-[13rem_minmax(0,1fr)]">
          <div><h2 className="font-semibold">Estimated overall band</h2><p className="tnum text-7xl leading-none font-semibold tracking-tighter">{band(mock.overall)}</p><p className="mt-3 text-muted">{mock.overall === null ? 'An overall band needs all four parts.' : `Your target: ${band(report.targets.overall)}`}</p></div>
          <table className="tnum w-full self-start"><thead><tr className="text-left text-sm text-muted"><th className="pb-2 font-semibold">Part</th><th className="pb-2 text-right font-semibold">Raw score</th><th className="pb-2 text-right font-semibold">Band</th><th className="pb-2 text-right font-semibold">Target</th><th className="pb-2 text-right font-semibold">Difference</th></tr></thead>
            <tbody>{results.map((r) => { const gap = r.band === null ? null : r.band - report.targets[r.skill]; return <tr key={r.skill} className="border-t"><td className="py-2.5 font-semibold"><span className="mr-2 inline-block size-2.5 rounded-full" style={{ background: COLORS[r.skill] }} aria-hidden />{label(r.skill)}</td><td className="text-right">{r.raw_score === null ? '–' : `${r.raw_score}/${r.details.total}`}</td><td className="text-right text-xl font-semibold">{band(r.band)}</td><td className="text-right text-muted">{band(report.targets[r.skill])}</td><td className="text-right">{gap === null ? '–' : gap >= 0 ? <span className="text-good">+{gap.toFixed(1)}</span> : `−${Math.abs(gap).toFixed(1)}`}</td></tr> })}</tbody></table>
        </div>
        <p className="mt-5 border-t pt-4 text-sm text-muted">{report.disclaimer}</p>
      </Card>
      {report.recommendations.length > 0 && <Card><h2 className="mb-2 text-lg font-semibold">What to do next</h2><ol className="list-decimal space-y-1 pl-5 marker:text-muted">{report.recommendations.map((r) => <li key={r}>{r}</li>)}</ol></Card>}
      <Tabs print items={results.map((r) => ({ value: r.skill, label: label(r.skill), content: r.skill === 'listening' || r.skill === 'reading' ? (
        <Card><CardHead title={`${r.raw_score} of ${r.details.total} correct`} note={r.details.minutes ? minutes(r.details.minutes) : undefined}><LinkButton variant="outline" to={`/${r.skill}/attempts/${r.details.attempt_id}`}>Answers and explanations</LinkButton></CardHead>
          <div className="grid gap-8 md:grid-cols-2"><div><h3 className="mb-3 font-semibold">By question type</h3><RankList max={1} format={percent} color={COLORS[r.skill]} items={[...r.details.by_type].sort((a: any, b: any) => a.accuracy - b.accuracy).map((t: any) => ({ key: t.type, label: label(t.type), value: t.accuracy, note: `${t.correct}/${t.answered}` }))} /></div><div><h3 className="mb-3 font-semibold">By section</h3><RankList max={1} format={percent} color={COLORS[r.skill]} items={r.details.by_section.map((s: any) => ({ key: String(s.section), label: `${s.section}. ${s.title}`, value: s.total ? s.correct / s.total : 0, note: `${s.correct}/${s.total}` }))} /></div></div></Card>
      ) : r.skill === 'writing' ? (
        <div className="space-y-4">{mock.ai_ready && <Button variant="outline" busy={busy} onClick={() => onReassess('writing', 'ai')}><Sparkles aria-hidden />Assess both tasks with AI</Button>}
          {r.details.tasks.map((t: any) => <Card key={t.answer_id}><CardHead title={`Task ${t.task}: ${t.title}`} note={`${t.words} words · ${t.method === 'ai' ? 'AI examiner' : t.method === 'local' ? 'Offline check' : 'Not enough text to assess'}`}><strong className="tnum text-3xl">{band(t.band)}</strong><LinkButton variant="outline" to={`/writing/answers/${t.answer_id}`}>Full feedback</LinkButton></CardHead>{t.notice && <Notice tone="warn" className="mb-3">{t.notice}</Notice>}<ul className="tnum grid gap-x-10 sm:grid-cols-2">{Object.entries(t.criteria).map(([k, v]) => <li key={k} className="flex justify-between border-b py-1.5"><span>{k === 'task_achievement' && t.task === 2 ? 'Task Response' : label(k)}</span><strong>{band(v as number)}</strong></li>)}</ul></Card>)}
          <p className="text-sm text-muted">Task 2 counts twice as much as Task 1.</p></div>
      ) : (
        <div className="space-y-4">{r.details.note && <Notice tone="warn">{r.details.note}</Notice>}{r.details.answered < r.details.questions && <Notice>{r.details.answered} of {r.details.questions} questions had an answer with a transcript.</Notice>}
          {speaking?.assessment && <AssessmentView assessment={{ details: speaking.assessment, created_at: r.completed_at }} text={(speaking.text as string) ?? ''} actions={mock.ai_ready ? <Button size="sm" variant="outline" busy={busy} onClick={() => onReassess('speaking', 'ai')}><Sparkles aria-hidden />Assess again with AI</Button> : undefined} />}
          <Card><h2 className="mb-2 font-semibold">Your answers</h2><ul className="divide-y">{r.details.answers.map((a: any) => <li key={a.answer_id}><Link to={`/speaking/answers/${a.answer_id}`} className="flex justify-between gap-4 py-2 hover:underline"><span>Part {a.part}: {a.question}</span><span className="tnum shrink-0 text-muted">{a.words} words</span></Link></li>)}</ul></Card></div>
      ) }))} />
    </div>
  )
}
