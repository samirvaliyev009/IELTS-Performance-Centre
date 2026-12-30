import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Pause, Play, Plus, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { AiHint, AssessmentView, ModelText, RevealButton } from '@/components/assessment'
import { VisualView } from '@/components/visuals'
import { Badge, Button, Card, CardHead, Confirm, Dialog, Empty, Field, Input, Loaded, NotConfigured, Notice, PageHead, Pager, SaveStatus, Segmented, Select, Spinner, Textarea } from '@/components/ui'
import { api, message, query } from '@/lib/api'
import { useAutosave, useDebounced, usePageTitle, useRefreshProgress, useSettings, useStopwatch } from '@/lib/hooks'
import type { IeltsType, Method, WritingAnswer, WritingQuestion } from '@/lib/types'
import { band, clock, cn, countWords, dateTime, minutes } from '@/lib/utils'

const BACK = { to: '/writing', label: 'Writing' }
interface Categories { task1_academic: string[]; task1_general: string[]; task2: string[] }
export const writingGoal = (task: number, type = 'academic') => (task === 2 ? { min: 250, low: 270, high: 290, limit: 40 } : { min: 150, low: 160, high: type === 'general' ? 200 : 190, limit: 20 })

export function WritingPage() {
  usePageTitle('Writing')
  const { data: settings } = useSettings()
  const general = settings?.ielts_type === 'general'
  const parts = [
    { to: '/writing/task1', title: general ? 'Task 1: Letter' : 'Task 1: Report', text: general ? 'Formal, semi-formal and informal letters. At least 150 words in 20 minutes.' : 'Describe a chart, table, map or process. At least 150 words in 20 minutes.' },
    { to: '/writing/task2', title: 'Task 2: Essay', text: 'Six essay types. At least 250 words in 40 minutes; practise with 270 to 290.' },
  ]
  return (
    <>
      <PageHead title="Writing" note="Every change is saved while you type. After submission you get four criterion bands, corrections and a model answer." />
      <div className="grid gap-4 sm:grid-cols-2">{parts.map((p) => <Link key={p.to} to={p.to} className="group rounded-card border bg-surface p-5 transition-colors hover:border-accent-text"><h2 className="flex items-center justify-between text-xl font-semibold">{p.title}<ArrowRight className="size-5 text-faint group-hover:text-accent-text" aria-hidden /></h2><p className="mt-1 text-muted">{p.text}</p></Link>)}</div>
      <History className="mt-10" />
    </>
  )
}
export function WritingHistoryPage() {
  usePageTitle('Writing history')
  return <><PageHead back={BACK} title="Submission history" note="Drafts and assessed answers" /><History /></>
}

function History({ className }: { className?: string }) {
  const [task, setTask] = useState('')
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  const search = useDebounced(q)
  useEffect(() => setOffset(0), [task, status, search])
  const answers = useQuery({ queryKey: ['writing', 'answers', task, status, search, offset], queryFn: () => api.get<{ total: number; items: WritingAnswer[] }>(`/writing/answers${query({ task, status, q: search, offset, limit: 10 })}`), placeholderData: (p) => p })
  const filtered = Boolean(task || status || q)
  return (
    <section className={className}>
      <CardHead title="Your answers">
        <Segmented label="Task" value={task} onChange={setTask} options={[{ value: '', label: 'All' }, { value: '1', label: 'Task 1' }, { value: '2', label: 'Task 2' }]} />
        <Segmented label="Status" value={status} onChange={setStatus} options={[{ value: '', label: 'Any' }, { value: 'draft', label: 'Drafts' }, { value: 'assessed', label: 'Assessed' }]} />
        <Input aria-label="Search answers" placeholder="Search" className="w-40" value={q} onChange={(e) => setQ(e.target.value)} />
      </CardHead>
      <Loaded of={answers}>{(d) => d.total === 0 ? <Empty title={filtered ? 'No answers match' : 'No answers yet'}>{filtered ? 'Try another search.' : 'Open Task 1 or Task 2 and choose a question.'}</Empty> : (
        <><ul className="divide-y rounded-card border bg-surface">{d.items.map((a) => (
          <li key={a.id}><Link to={`/writing/answers/${a.id}`} className="flex items-center gap-4 px-5 py-3 hover:bg-sunken">
            <span className="min-w-0 flex-1"><span className="font-semibold">{a.question.title}</span><span className="line-clamp-1 text-[0.95rem] text-muted">{a.excerpt}</span><span className="tnum text-sm text-muted">Task {a.question.task}, {a.question.category} · {dateTime(a.updated_at)} · {a.word_count} words{a.time_spent_seconds > 59 && ` · ${minutes(a.time_spent_seconds / 60)}`}{a.mock_id && ' · mock exam'}</span></span>
            {a.status === 'draft' ? <Badge tone="warn">Draft</Badge> : a.overall === null ? <Badge>Submitted</Badge> : <span className="tnum text-xl font-semibold">{band(a.overall)}</span>}
          </Link></li>))}</ul><Pager total={d.total} offset={offset} limit={10} onChange={setOffset} /></>
      )}</Loaded>
    </section>
  )
}

export function WritingTasksPage({ task }: { task: 1 | 2 }) {
  usePageTitle(`Writing Task ${task}`)
  const client = useQueryClient()
  const navigate = useNavigate()
  const { data: settings } = useSettings()
  const [params, setParams] = useSearchParams()
  const type = (params.get('type') ?? settings?.ielts_type ?? 'academic') as IeltsType
  const category = params.get('category') ?? ''
  const set = (key: string, value: string) => setParams((p) => { if (value) p.set(key, value); else p.delete(key); if (key === 'type') p.delete('category'); return p }, { replace: true })
  const categories = useQuery({ queryKey: ['writing', 'categories'], queryFn: () => api.get<Categories>('/writing/categories'), staleTime: Infinity })
  const names = categories.data ? (task === 2 ? categories.data.task2 : type === 'academic' ? categories.data.task1_academic : categories.data.task1_general) : []
  const questions = useQuery({ queryKey: ['writing', 'questions', task, task === 1 ? type : '', category], queryFn: () => api.get<WritingQuestion[]>(`/writing/questions${query({ task, ielts_type: task === 1 ? type : undefined, category })}`), enabled: Boolean(settings) })
  const [adding, setAdding] = useState<'custom' | 'ai' | null>(null)
  const open = useMutation({ mutationFn: (id: number) => api.post<WritingAnswer>('/writing/answers', { question_id: id, fresh: false }), onSuccess: (a) => { client.setQueryData(['writing', 'answer', String(a.id)], a); navigate(`/writing/answers/${a.id}`) }, onError: (e) => toast.error(message(e)) })
  return (
    <>
      <PageHead back={BACK} title={task === 2 ? 'Task 2: Essay' : type === 'general' ? 'Task 1: Letter' : 'Task 1: Report'} note={task === 2 ? 'Choose a question. Practice target: 270 to 290 words in 40 minutes.' : 'Choose a question. Write at least 150 words in 20 minutes.'}>
        <Button variant="outline" onClick={() => setAdding('custom')}><Plus aria-hidden />Add my own question</Button>
        <Button variant="outline" onClick={() => setAdding('ai')}><Sparkles aria-hidden />New question with AI</Button>
      </PageHead>
      <div className="mb-5 flex flex-wrap gap-3">
        {task === 1 && <Segmented label="IELTS type" value={type} onChange={(v) => set('type', v)} options={[{ value: 'academic', label: 'Academic' }, { value: 'general', label: 'General Training' }]} />}
        <Select aria-label="Question type" className="w-60" value={category} onChange={(v) => set('category', v)} options={[{ value: '', label: 'All question types' }, ...names.map((n) => ({ value: n, label: n }))]} />
      </div>
      <Loaded of={questions}>{(list) => list.length === 0 ? <Empty title="No questions of this type">Choose another type, or add your own question.</Empty> : (
        <ul className="grid gap-3 md:grid-cols-2">{list.map((q) => (
          <li key={q.id}><button type="button" disabled={open.isPending} onClick={() => open.mutate(q.id)} className="flex h-full w-full items-start justify-between gap-4 rounded-card border bg-surface p-5 text-left hover:border-accent-text">
            <span className="min-w-0"><span className="text-sm text-muted">{q.category}{q.source === 'ai' && ' · created with AI'}{q.source === 'user' && ' · your question'}</span><span className="block text-lg leading-snug font-semibold">{q.title}</span><span className="mt-1 line-clamp-2 text-[0.95rem] text-muted">{q.prompt}</span></span>
            {q.draft ? <Badge tone="warn">Draft</Badge> : q.best_band ? <span className="tnum text-right text-xl font-semibold">{band(q.best_band)}<span className="block text-xs font-normal text-muted">best</span></span> : null}
          </button></li>
        ))}</ul>
      )}</Loaded>
      {adding && <AddQuestion key={adding} kind={adding} task={task} type={type} names={names} start={category || names[0]} onClose={() => setAdding(null)} onDone={(q) => { setAdding(null); void client.invalidateQueries({ queryKey: ['writing', 'questions'] }); open.mutate(q.id) }} />}
    </>
  )
}
function AddQuestion({ kind, task, type, names, start, onClose, onDone }: { kind: 'custom' | 'ai'; task: 1 | 2; type: IeltsType; names: string[]; start: string; onClose: () => void; onDone: (q: WritingQuestion) => void }) {
  const { data: settings } = useSettings()
  const [category, setCategory] = useState(start)
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const save = useMutation({ mutationFn: () => kind === 'ai' ? api.post<WritingQuestion>('/writing/generate', { task, ielts_type: type, category, topic: title }) : api.post<WritingQuestion>('/writing/questions', { task, ielts_type: type, category, title, prompt: text }), onSuccess: onDone })
  const noVisual = kind === 'ai' && ['Map', 'Process diagram', 'Mixed charts'].includes(category)
  return (
    <Dialog open wide={kind === 'custom'} onClose={onClose} title={kind === 'ai' ? 'New question with AI' : 'Add your own question'}>
      {kind === 'ai' && !settings?.ai_ready ? <NotConfigured what="Creating new questions" /> : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
          <Field label="Question type">{(i) => <Select id={i} value={category} onChange={setCategory} options={names.map((n) => ({ value: n, label: n }))} />}</Field>
          <Field label={kind === 'ai' ? 'Topic (optional)' : 'Short title'} hint={kind === 'ai' ? 'For example: public transport' : undefined}>{(i) => <Input id={i} value={title} maxLength={kind === 'ai' ? 120 : 200} onChange={(e) => setTitle(e.target.value)} />}</Field>
          {kind === 'custom' && <Field label="Question" hint={task === 1 && type === 'academic' ? 'Describe the chart in words or type its data. Pictures cannot be added.' : undefined}>{(i) => <Textarea id={i} rows={6} required minLength={20} maxLength={4000} value={text} onChange={(e) => setText(e.target.value)} />}</Field>}
          {noVisual && <Notice>AI can create line graphs, bar charts, pie charts and tables. Maps, processes and mixed charts come from the built-in set.</Notice>}
          {save.error && <Notice tone="bad">{message(save.error)}</Notice>}
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" busy={save.isPending} disabled={noVisual}>{kind === 'ai' ? 'Create question' : 'Add and start writing'}</Button></div>
          {save.isPending && kind === 'ai' && <p className="text-sm text-muted" role="status">The AI service is writing the question. This can take a minute.</p>}
        </form>
      )}
    </Dialog>
  )
}

/* ------------------------------------------------------------------ editor */
export function TaskPrompt({ question }: { question: WritingQuestion }) {
  return <div className="space-y-5"><p className="prose-exam whitespace-pre-wrap" data-lookup="writing">{question.prompt}</p><VisualView visual={question.visual} /></div>
}

/** Text area with word count and autosave. Mock exams use the same editor. */
export function useWriting(answer: WritingAnswer, running = true) {
  const [text, setText] = useState(answer.text)
  const [seconds] = useStopwatch(running, answer.time_spent_seconds)
  const revision = useRef(answer.revision)
  const time = useRef(seconds)
  time.current = seconds
  const autosave = useAutosave<string>(async (value, leaving) => { const saved = await api.patch<{ revision: number }>(`/writing/answers/${answer.id}`, { text: value, time_spent_seconds: Math.round(time.current), revision: revision.current }, leaving); revision.current = saved.revision })
  return { text, seconds, autosave, write: (value: string) => { setText(value); autosave.change(value) } }
}
export function WritingEditor({ writing, question, rows = 20, paused, children }: { writing: ReturnType<typeof useWriting>; question: WritingQuestion; rows?: number; paused?: boolean; children?: ReactNode }) {
  const words = countWords(writing.text)
  const goal = writingGoal(question.task, question.ielts_type)
  const paragraphs = writing.text.split(/\n+/).filter((p) => p.trim()).length
  return (
    <div className="flex min-w-0 flex-col">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">{children ?? <label htmlFor="essay" className="font-semibold">Your answer</label>}<SaveStatus state={writing.autosave.state} problem={writing.autosave.problem} /></div>
      <Textarea id="essay" aria-label="Your answer" rows={rows} value={writing.text} readOnly={paused} onChange={(e) => writing.write(e.target.value)} spellCheck={false} autoCorrect="off" className="prose-exam flex-1 resize-y p-4" placeholder={paused ? 'Continue the timer to write.' : 'Start writing here.'} />
      <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1">
        <span className="tnum"><strong className={cn('text-xl', words >= goal.min ? 'text-good' : 'text-ink')}>{words}</strong> words</span>
        <span className="text-sm text-muted">{words < goal.min ? `${goal.min - words} more to reach the minimum of ${goal.min}` : words < goal.low ? `Minimum reached; practice target ${goal.low}–${goal.high}` : words <= goal.high ? 'Within the practice target' : `Above the target of ${goal.low}–${goal.high}. Leave time to check your work.`}</span>
        <span className="tnum ml-auto text-sm text-muted">{paragraphs} {paragraphs === 1 ? 'paragraph' : 'paragraphs'}</span>
      </div>
    </div>
  )
}

export function WritingAnswerPage() {
  const { id } = useParams()
  usePageTitle('Writing answer')
  const data = useQuery({ queryKey: ['writing', 'answer', id], queryFn: () => api.get<WritingAnswer>(`/writing/answers/${id}`), staleTime: 0, gcTime: 0, refetchOnWindowFocus: false })
  return <Loaded of={data}>{(a) => (a.status === 'draft' && !a.mock_id ? <Draft key={`${a.id}-draft`} answer={a} /> : <Submitted key={a.id} answer={a} />)}</Loaded>
}

function Draft({ answer }: { answer: WritingAnswer }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const refresh = useRefreshProgress()
  const { data: settings } = useSettings()
  const [paused, setPaused] = useState(false)
  const [busy, setBusy] = useState<Method | null>(null)
  const writing = useWriting(answer, !paused && busy === null)
  const q = answer.question
  const goal = writingGoal(q.task, q.ielts_type)
  const left = goal.limit * 60 - writing.seconds
  const words = countWords(writing.text)
  const back = { to: `/writing/task${q.task}`, label: `Task ${q.task} questions` }
  const submit = async (method: Method) => {
    setBusy(method)
    try {
      writing.autosave.change(writing.text) // also stores the final time
      if (!(await writing.autosave.flush())) return
      const result = await api.post<WritingAnswer>(`/writing/answers/${answer.id}/submit`, { method })
      refresh('writing', 'grammar')
      client.setQueryData(['writing', 'answer', String(answer.id)], result)
      window.scrollTo(0, 0)
    } catch (e) {
      toast.error(message(e))
      void client.invalidateQueries({ queryKey: ['writing', 'answer', String(answer.id)] })
    } finally { setBusy(null) }
  }
  const remove = async () => { writing.autosave.discard(); try { await api.delete(`/writing/answers/${answer.id}`); void client.invalidateQueries({ queryKey: ['writing'] }); toast.success('The draft was moved to the recycle bin.'); navigate(back.to) } catch (e) { toast.error(message(e)) } }
  const send = (method: Method, text: string, variant: 'primary' | 'outline') => words < goal.min
    ? <Confirm title={`Submit with ${words} words?`} action="Submit anyway" onConfirm={() => submit(method)} trigger={<Button variant={variant} disabled={words < 20 || busy !== null} busy={busy === method}>{text}</Button>}>The minimum is {goal.min} words. A short answer lowers the band for the first criterion.</Confirm>
    : <Button variant={variant} disabled={busy !== null} busy={busy === method} onClick={() => void submit(method)}>{text}</Button>
  return (
    <>
      <PageHead back={back} title={q.title} note={`Task ${q.task} · ${q.category}`}>
        <span role="timer" aria-label="Time" className={cn('tnum text-2xl font-semibold', left < 0 ? 'text-bad' : left < 300 && 'text-warn')}>{left >= 0 ? clock(left) : `+${clock(-left)}`}</span>
        <span className="text-sm text-muted">{left >= 0 ? `left of ${goal.limit} min` : 'over the time limit'}</span>
        <Button variant="outline" size="sm" onClick={() => setPaused(!paused)}>{paused ? <><Play aria-hidden />Continue</> : <><Pause aria-hidden />Pause</>}</Button>
      </PageHead>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Card className="lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6.5rem)] lg:overflow-y-auto"><TaskPrompt question={q} /></Card>
        <Card><WritingEditor writing={writing} question={q} paused={paused || busy !== null} rows={q.task === 2 ? 22 : 17} />
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t pt-4">{send('auto', 'Submit for assessment', 'primary')}{settings?.ai_ready && send('local', 'Offline check only', 'outline')}
            <Confirm danger title="Delete this draft?" action="Delete draft" onConfirm={remove} trigger={<Button variant="ghost" className="ml-auto" disabled={busy !== null}>Delete draft</Button>}>It moves to the recycle bin in Settings, where you can restore it.</Confirm></div>
          {busy && settings?.ai_ready && busy !== 'local' && <p className="mt-3 text-sm text-muted" role="status">The AI examiner is reading your answer. This can take a minute. Your text is already saved.</p>}
        </Card>
      </div>
    </>
  )
}

function Submitted({ answer }: { answer: WritingAnswer }) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const refresh = useRefreshProgress()
  const { data: settings } = useSettings()
  const q = answer.question
  const again = useMutation({
    mutationFn: (method: Method) => api.post<WritingAnswer>(`/writing/answers/${answer.id}/submit`, { method }),
    onSuccess: (a) => { client.setQueryData(['writing', 'answer', String(a.id)], a); refresh('writing', 'grammar'); toast.success('The new assessment is ready.') }, onError: (e) => toast.error(message(e)),
  })
  const start = async (path: string, body: object) => { try { const a = await api.post<WritingAnswer>(path, body); void client.invalidateQueries({ queryKey: ['writing', 'questions'] }); navigate(`/writing/answers/${a.id}`) } catch (e) { toast.error(message(e)) } }
  const remove = async () => { try { await api.delete(`/writing/answers/${answer.id}`); refresh('writing'); toast.success('The answer was moved to the recycle bin.'); navigate('/writing') } catch (e) { toast.error(message(e)) } }
  return (
    <>
      <PageHead back={BACK} title={q.title} note={`Task ${q.task} · ${q.category} · ${answer.word_count} words${answer.time_spent_seconds > 59 ? ` in ${minutes(answer.time_spent_seconds / 60)}` : ''} · ${dateTime(answer.submitted_at ?? answer.updated_at)}`}>
        {!answer.mock_id && <Button onClick={() => void start(`/writing/answers/${answer.id}/revise`, {})}>Improve this answer</Button>}
        <Button variant="outline" onClick={() => void start('/writing/answers', { question_id: q.id, fresh: true })}>Write again from zero</Button>
        <Confirm danger title="Delete this answer?" action="Delete answer" onConfirm={remove} trigger={<Button variant="ghost">Delete</Button>}>It moves to the recycle bin in Settings, where you can restore it.</Confirm>
      </PageHead>
      <div className="space-y-5">
        {answer.assessment ? (
          <><AssessmentView assessment={answer.assessment} text={answer.text} task={q.task} actions={<>{settings?.ai_ready && <Button variant="outline" size="sm" busy={again.isPending && again.variables === 'ai'} disabled={again.isPending} onClick={() => again.mutate('ai')}><Sparkles aria-hidden />{answer.assessment.method === 'ai' ? 'Assess again with AI' : 'Assess with AI'}</Button>}{answer.assessment_count > 1 && <AssessmentHistory path={`/writing/answers/${answer.id}/assessments`} count={answer.assessment_count} />}</>} /><AiHint ready={settings?.ai_ready} /></>
        ) : <Notice tone="warn" title="This answer is not assessed yet"><div className="mt-2"><Button size="sm" busy={again.isPending} onClick={() => again.mutate('auto')}>Assess now</Button></div></Notice>}
        <div className="grid items-start gap-5 lg:grid-cols-2">
          <Card><h2 className="mb-3 text-lg font-semibold">Question</h2><TaskPrompt question={q} /></Card>
          <Card><h2 className="mb-3 text-lg font-semibold">Your answer</h2><p className="prose-exam whitespace-pre-wrap">{answer.text}</p></Card>
        </div>
        <WritingModel question={q} />
      </div>
    </>
  )
}

/** Earlier assessments stay available; the newest one counts. */
export function AssessmentHistory({ path, count }: { path: string; count: number }) {
  const [open, setOpen] = useState(false)
  const list = useQuery({ queryKey: ['assessments', path, count], queryFn: () => api.get<{ id: number; method: string; overall: number | null; created_at: string; details: { model?: string } }[]>(path), enabled: open })
  return (
    <><Button variant="ghost" size="sm" onClick={() => setOpen(true)}>{count} assessments</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="All assessments of this answer" description="The newest assessment is shown on the page and counts for your progress."><Loaded of={list}>{(items) => <ul className="divide-y">{[...items].reverse().map((a) => <li key={a.id} className="flex items-center justify-between gap-3 py-2"><span>{dateTime(a.created_at)} · {a.method === 'ai' ? `AI examiner${a.details.model ? ` (${a.details.model})` : ''}` : 'Offline check'}</span><span className="tnum text-lg font-semibold">{band(a.overall)}</span></li>)}</ul>}</Loaded></Dialog></>
  )
}

export function WritingModel({ question }: { question: WritingQuestion }) {
  const [open, setOpen] = useState(false)
  const model = useQuery({ queryKey: ['writing', 'model', question.id], queryFn: () => api.get<{ model_answer: string; words: number; vocabulary: string[][] }>(`/writing/questions/${question.id}/model`), enabled: open, staleTime: Infinity })
  if (question.source === 'user') return <p className="text-sm text-muted">Questions that you added yourself have no model answer. With an AI service, the assessment includes an improved version of your own text.</p>
  return (
    <div>
      <RevealButton open={open} onClick={() => setOpen(!open)}>{open ? 'Hide model answer' : 'Show model answer'}</RevealButton>
      {open && <Card className="mt-3"><p className="mb-3 text-sm text-muted">Band 7–8 model{model.data ? `, ${model.data.words} words` : ''}. Marked expressions are C1 vocabulary: hold the pointer over one to see its meaning. They work because they fit the idea; using rare words alone does not raise a band.</p>{model.isPending ? <Spinner /> : model.error ? <Notice tone="bad">{message(model.error)}</Notice> : <ModelText text={model.data.model_answer} vocabulary={model.data.vocabulary} source="writing" />}</Card>}
    </div>
  )
}
