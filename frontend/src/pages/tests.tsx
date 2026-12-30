import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'
import { ChartFrame, COLORS, RankList, TimeLines } from '@/components/charts'
import { ModeBadge, NoteDialog, TestResult, TestRunner } from '@/components/test-player'
import { Badge, Button, Card, CardHead, Confirm, Dialog, Empty, Field, Input, Loaded, NotConfigured, Notice, PageHead, Pager, Segmented, Select, Tabs } from '@/components/ui'
import { api, message, query } from '@/lib/api'
import { useFocusMode, usePageTitle, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { Attempt, Highlight, TestSummary, TypeStat } from '@/lib/types'
import { band, dateTime, label, minutes, percent } from '@/lib/utils'

type Kind = 'listening' | 'reading'
interface AttemptRow { id: number; title: string; section: number | null; mode: string; status: string; started_at: string; completed_at: string | null; raw_score: number | null; total: number | null; band: number | null; time_spent_seconds: number; mock_id: number | null }

export function TestsPage({ skill }: { skill: Kind }) {
  usePageTitle(label(skill))
  const { data: settings } = useSettings()
  const reading = skill === 'reading'
  const [chosen, setType] = useState('')
  const type = chosen || settings?.ielts_type || 'academic'
  const [starting, setStarting] = useState<{ test: TestSummary; section: string } | null>(null)
  const [creating, setCreating] = useState(false)
  const tests = useQuery({ queryKey: [skill, 'tests', reading ? type : ''], queryFn: () => api.get<TestSummary[]>(`/${skill}/tests${query({ ielts_type: reading ? type : undefined })}`), enabled: Boolean(settings) })
  const name = reading ? 'Part' : 'Section'
  return (
    <>
      <PageHead title={label(skill)} note={reading ? 'Complete tests with 40 questions, or single passages. You can highlight, look up words and save passages.' : 'Four sections with 40 questions. Practise with replay and transcripts, or take the test under exam conditions.'}>
        {reading && <><Segmented label="IELTS type" value={type} onChange={setType} options={[{ value: 'academic', label: 'Academic' }, { value: 'general', label: 'General Training' }]} /><Button variant="outline" onClick={() => setCreating(true)}><Sparkles aria-hidden />New passage with AI</Button></>}
      </PageHead>
      <Loaded of={tests}>{(list) => (
        <div className="space-y-5">{list.map((t) => (
          <Card key={t.id}>
            <CardHead title={t.title} note={t.description || (t.source === 'ai' ? 'Created with AI' : undefined)}>
              {t.best_band !== null && <span className="tnum text-muted">Best band <strong className="text-ink">{band(t.best_band)}</strong></span>}
              {t.in_progress && <Link to={`/${skill}/attempts/${t.in_progress}`} className="font-semibold text-accent-text underline underline-offset-4">Continue</Link>}
              {t.source === 'ai' && t.attempts === 0 && <DeleteTest id={t.id} />}
              <Button onClick={() => setStarting({ test: t, section: '' })}>{t.sections.length > 1 ? 'Start full test' : 'Start'}</Button>
            </CardHead>
            {t.sections.length > 1 && <ul className="divide-y">{t.sections.map((s) => (
              <li key={s.number} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                <span className="min-w-0 flex-1 basis-64"><span className="font-semibold">{name} {s.number}. {s.title}</span><span className="block text-sm text-muted">{s.questions} questions{s.seconds ? `, ${minutes(s.seconds / 60)} audio` : ''}{s.words ? `, ${s.words.toLocaleString('en-GB')} words` : ''} · {s.types.map((x) => label(x).toLowerCase()).join(', ')}</span></span>
                {s.best_accuracy !== null && <span className="tnum text-sm text-muted">best {percent(s.best_accuracy)}</span>}
                <Button size="sm" variant="outline" onClick={() => setStarting({ test: t, section: String(s.number) })}>Practise</Button>
              </li>))}</ul>}
          </Card>
        ))}</div>
      )}</Loaded>
      <div className="mt-10"><Tabs items={[
        { value: 'history', label: 'Results', content: <Results skill={skill} /> },
        { value: 'types', label: 'Question types', content: <Types skill={skill} /> },
        ...(reading ? [{ value: 'passages', label: 'Saved passages', content: <Passages /> }] : []),
      ]} /></div>
      {starting && <StartDialog skill={skill} {...starting} onClose={() => setStarting(null)} />}
      {creating && <CreatePassage type={type} onClose={() => setCreating(false)} />}
    </>
  )
}
function DeleteTest({ id }: { id: number }) {
  const client = useQueryClient()
  return <Confirm danger title="Delete this passage?" action="Delete passage" onConfirm={async () => { try { await api.delete(`/reading/tests/${id}`); void client.invalidateQueries({ queryKey: ['reading'] }) } catch (e) { toast.error(message(e)) } }} trigger={<Button variant="ghost">Delete</Button>}>The passage and its questions are removed for good.</Confirm>
}

function StartDialog({ skill, test, section, onClose }: { skill: Kind; test: TestSummary; section: string; onClose: () => void }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [part, setPart] = useState(section)
  const [mode, setMode] = useState(section ? 'practice' : 'exam')
  const listening = skill === 'listening'
  const seconds = test.sections.filter((s) => !part || String(s.number) === part).reduce((sum, s) => sum + (s.seconds ?? 0), 0)
  const start = useMutation({ mutationFn: () => api.post<Attempt>('/attempts', { skill, test_id: test.id, section: part ? Number(part) : null, mode }), onSuccess: (a) => { client.setQueryData([skill, 'attempt', String(a.id)], a); void client.invalidateQueries({ queryKey: [skill, 'tests'] }); navigate(`/${skill}/attempts/${a.id}`) } })
  const time = listening ? `about ${minutes(seconds / 60 + 2)}` : part || test.sections.length === 1 ? '20 min' : '60 min'
  return (
    <Dialog open onClose={onClose} title={test.title}>
      <div className="space-y-5">
        {test.sections.length > 1 && <Field label="What do you want to do?">{(i) => <Select id={i} value={part} onChange={setPart} options={[{ value: '', label: `Full test, ${test.total_questions} questions` }, ...test.sections.map((s) => ({ value: String(s.number), label: `${listening ? 'Section' : 'Part'} ${s.number}: ${s.title}` }))]} />}</Field>}
        <div role="radiogroup" aria-label="Mode" className="grid gap-3 sm:grid-cols-2">
          {[['practice', 'Practice', listening ? 'Pause, repeat and change the speed. No time limit.' : 'No time limit. Dictionary and highlights are available.'], ['exam', 'Exam', listening ? `The recording plays once. Automatic submission after ${time}.` : `Countdown of ${time}, then automatic submission. No dictionary.`]].map(([v, title, text]) => (
            <button key={v} type="button" role="radio" aria-checked={mode === v} onClick={() => setMode(v)} className={`rounded-lg border p-4 text-left ${mode === v ? 'border-accent-text bg-accent-soft' : 'hover:bg-sunken'}`}><span className="font-semibold">{title}</span><span className="mt-1 block text-sm text-muted">{text}</span></button>
          ))}
        </div>
        {listening && mode === 'exam' && <Notice>Check your headphones first. The recording starts immediately.</Notice>}
        {start.error && <Notice tone="bad">{message(start.error)}</Notice>}
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button busy={start.isPending} onClick={() => start.mutate()}><Clock aria-hidden />Start {mode === 'exam' ? 'exam' : 'practice'}</Button></div>
      </div>
    </Dialog>
  )
}

function CreatePassage({ type, onClose }: { type: string; onClose: () => void }) {
  const client = useQueryClient()
  const { data: settings } = useSettings()
  const [topic, setTopic] = useState('')
  const create = useMutation({ mutationFn: () => api.post('/reading/generate', { ielts_type: type, topic }), onSuccess: () => { toast.success('The new passage is ready.'); void client.invalidateQueries({ queryKey: ['reading'] }); onClose() } })
  return (
    <Dialog open onClose={onClose} title="New passage with AI" description="An original passage with 13 questions and explanations">
      {!settings?.ai_ready ? <NotConfigured what="Creating new passages" /> : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
          <Field label="Topic (optional)" hint="For example: the history of glass">{(i) => <Input id={i} value={topic} maxLength={120} onChange={(e) => setTopic(e.target.value)} />}</Field>
          {create.isPending && <p className="text-sm text-muted" role="status">The AI service is writing the passage. This can take one or two minutes.</p>}
          {create.error && <Notice tone="bad">{message(create.error)}</Notice>}
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" busy={create.isPending}>Create passage</Button></div>
        </form>
      )}
    </Dialog>
  )
}

function Results({ skill }: { skill: Kind }) {
  const [offset, setOffset] = useState(0)
  const rows = useQuery({ queryKey: [skill, 'attempts', offset], queryFn: () => api.get<{ total: number; items: AttemptRow[] }>(`/attempts${query({ skill, offset, limit: 10 })}`), placeholderData: (p) => p })
  const recent = useQuery({ queryKey: [skill, 'attempts', 'chart'], queryFn: () => api.get<{ items: AttemptRow[] }>(`/attempts${query({ skill, limit: 100 })}`) })
  const points = (recent.data?.items ?? []).filter((a) => a.status === 'completed' && a.total && a.completed_at).reverse().map((a) => ({ date: a.completed_at!, share: (a.raw_score! / a.total!) * 100, title: a.title, raw: `${a.raw_score}/${a.total}` }))
  return (
    <Loaded of={rows}>{(d) => d.total === 0 ? <Empty title="No results yet">Your scores, bands and times appear here after the first test.</Empty> : (
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div><ul className="divide-y rounded-card border bg-surface">{d.items.map((a) => (
          <li key={a.id}><Link to={`/${skill}/attempts/${a.id}`} className="flex items-center gap-4 px-5 py-3 hover:bg-sunken">
            <span className="min-w-0 flex-1"><span className="font-semibold">{a.title}{a.section ? `, ${skill === 'reading' ? 'part' : 'section'} ${a.section}` : ''}</span><span className="tnum block text-sm text-muted">{dateTime(a.completed_at ?? a.started_at)}{a.time_spent_seconds > 59 && ` · ${minutes(a.time_spent_seconds / 60)}`}{a.mock_id && ' · mock exam'}</span></span>
            <ModeBadge mode={a.mode} />
            {a.status === 'in_progress' ? <Badge tone="warn">Not finished</Badge> : <span className="tnum w-20 text-right"><strong className="text-lg">{a.raw_score}</strong>/{a.total}<span className="block text-sm text-muted">{a.band !== null ? `band ${band(a.band)}` : percent(a.raw_score! / a.total!)}</span></span>}
          </Link></li>))}</ul><Pager total={d.total} offset={offset} limit={10} onChange={setOffset} /></div>
        <ChartFrame title="Accuracy over time" note="Share of correct answers in every finished attempt" rows={points} empty={!points.length && 'Finish an attempt to see your accuracy over time.'} columns={[{ key: 'date', label: 'Date' }, { key: 'title', label: 'Test', format: (v) => v }, { key: 'raw', label: 'Score', format: (v) => v }, { key: 'share', label: 'Correct %', digits: 0 }]}>
          <TimeLines data={points} series={[{ key: 'share', label: 'Correct', color: COLORS[skill] }]} domain={[0, 100]} digits={0} unit="%" title={(r) => `${r.title}, ${r.raw}`} />
        </ChartFrame>
      </div>
    )}</Loaded>
  )
}
function Types({ skill }: { skill: Kind }) {
  const data = useQuery({ queryKey: [skill, 'types'], queryFn: () => api.get<TypeStat[]>(`/question-types/${skill}`) })
  return <Loaded of={data}>{(list) => !list.length ? <Empty title="No statistics yet">Finish a test to see which question types cost you the most points.</Empty> : <Card className="max-w-3xl"><CardHead title="Accuracy by question type" note="All finished attempts, weakest type first" /><RankList max={1} format={percent} color={COLORS[skill]} items={[...list].sort((a, b) => a.accuracy - b.accuracy).map((t) => ({ key: t.type, label: label(t.type), value: t.accuracy, note: `${t.correct} of ${t.answered}` }))} /></Card>}</Loaded>
}
function Passages() {
  const client = useQueryClient()
  const [open, setOpen] = useState<Highlight | null>(null)
  const list = useQuery({ queryKey: ['passages'], queryFn: () => api.get<Highlight[]>('/highlights?kind=passage') })
  const reload = () => { setOpen(null); void client.invalidateQueries({ queryKey: ['passages'] }); void client.invalidateQueries({ queryKey: ['highlights'] }) }
  return (
    <Loaded of={list}>{(rows) => !rows.length ? <Empty title="No saved passages">Select text in a reading passage and choose “Save passage”.</Empty> : (
      <><ul className="grid gap-3 md:grid-cols-2">{rows.map((h) => <li key={h.id}><button type="button" onClick={() => setOpen(h)} className="h-full w-full rounded-card border bg-surface p-5 text-left hover:border-accent-text"><span className="line-clamp-4 font-serif text-lg">{h.text}</span>{h.note && <span className="mt-2 block">{h.note}</span>}<span className="mt-2 block text-sm text-muted">{h.title}, part {h.section}</span></button></li>)}</ul>
        {open && <NoteDialog key={open.id} row={open} onClose={() => setOpen(null)} onSaved={reload} onDelete={async () => { try { await api.delete(`/highlights/${open.id}`); reload() } catch (e) { toast.error(message(e)) } }} />}</>
    )}</Loaded>
  )
}

export function AttemptPage({ skill }: { skill: Kind }) {
  const { id } = useParams()
  const client = useQueryClient()
  const navigate = useNavigate()
  const refresh = useRefreshProgress()
  usePageTitle(`${label(skill)} test`)
  const data = useQuery({ queryKey: [skill, 'attempt', id], queryFn: () => api.get<Attempt>(`/attempts/${id}`), staleTime: 0, gcTime: 0, refetchOnWindowFocus: false, refetchOnReconnect: false })
  const running = data.data?.status === 'in_progress'
  useFocusMode(running && data.data?.mode === 'exam')
  const back = { to: `/${skill}`, label: label(skill) }
  const remove = async () => { try { await api.delete(`/attempts/${id}`); refresh(skill); toast.success('The attempt was moved to the recycle bin.'); navigate(`/${skill}`) } catch (e) { toast.error(message(e)) } }
  return (
    <Loaded of={data}>{(a) => a.status === 'in_progress'
      ? <>{a.mode === 'practice' && <Link to={back.to} className="text-sm font-semibold text-accent-text underline-offset-4 hover:underline">← {back.label} (your answers are saved)</Link>}<TestRunner key={a.id} attempt={a} onFinished={(done, automatic) => { client.setQueryData([skill, 'attempt', id], done); refresh(skill); window.scrollTo(0, 0); if (automatic) toast('The time is over. Your answers were submitted.') }} /></>
      : <><PageHead back={back} title={`${a.test.title}${a.section ? `, ${skill === 'reading' ? 'part' : 'section'} ${a.section}` : ''}`} note={dateTime(a.completed_at ?? a.started_at)}>{!a.mock_id && <Confirm danger title="Delete this result?" action="Delete result" onConfirm={remove} trigger={<Button variant="outline">Delete</Button>}>The result moves to the recycle bin and no longer counts for your progress.</Confirm>}</PageHead><TestResult attempt={a} /></>}
    </Loaded>
  )
}
