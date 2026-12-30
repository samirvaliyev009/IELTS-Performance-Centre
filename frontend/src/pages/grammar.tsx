import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, Plus, Sparkles, TrendingDown, TrendingUp, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { Badge, Button, Card, CardHead, Confirm, Dialog, Empty, Field, Input, LinkButton, Loaded, NotConfigured, Notice, PageHead, Pager, Progress, Segmented, Select, Spinner, Switch, Textarea } from '@/components/ui'
import { api, message, query } from '@/lib/api'
import { useDebounced, usePageTitle, useRefreshProgress, useSettings } from '@/lib/hooks'
import type { ErrorTrend, Exercise, GrammarError, GrammarTopic, GrammarTopicDetail } from '@/lib/types'
import { cn, dateTime, label, longDate, percent, plural } from '@/lib/utils'

const BACK = { to: '/grammar', label: 'Grammar' }
interface Summary { categories: { category: string; count: number; topic_slug: string }[]; trends: ErrorTrend[]; all_categories: string[] }
const KINDS: Record<string, string> = { choice: 'Choose', gap: 'Fill the gap', correction: 'Correct the mistake', transformation: 'Rewrite' }

export function GrammarPage() {
  usePageTitle('Grammar')
  const topics = useQuery({ queryKey: ['grammar', 'topics'], queryFn: () => api.get<GrammarTopic[]>('/grammar/topics') })
  const summary = useQuery({ queryKey: ['grammar', 'summary'], queryFn: () => api.get<Summary>('/grammar/errors/summary') })
  const top = summary.data?.categories.slice(0, 3) ?? []
  return (
    <>
      <PageHead title="Grammar" note="16 topics with rules, common mistakes and checked exercises."><LinkButton to="/grammar/errors" variant="outline">My mistakes</LinkButton></PageHead>
      {top.length > 0 && <Notice className="mb-6" title="Your most frequent mistakes in Speaking and Writing"><ul className="mt-1 flex flex-wrap gap-x-6 gap-y-1">{top.map((c) => <li key={c.category}>{c.category} <span className="tnum text-muted">{c.count}×</span>{c.topic_slug && <> · <Link to={`/grammar/${c.topic_slug}?practice=10`} className="font-semibold text-accent-text underline underline-offset-4">practise</Link></>}</li>)}</ul></Notice>}
      <Loaded of={topics}>{(list) => <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{list.map((t) => (
        <li key={t.slug}><Link to={`/grammar/${t.slug}`} className="block h-full rounded-card border bg-surface px-5 py-4 hover:border-accent-text"><span className="flex items-baseline justify-between gap-2"><span className="text-lg font-semibold">{t.title}</span>{t.accuracy !== null && <span className="tnum font-semibold">{percent(t.accuracy)}</span>}</span><span className="text-sm text-muted">{t.exercises} exercises{t.answered > 0 && `, ${t.answered} answered`}{t.own_errors > 0 && ` · ${plural(t.own_errors, 'mistake')} of yours`}</span>{t.accuracy !== null && <Progress className="mt-2 h-1.5" value={t.accuracy * 100} label={`${t.title}: correct answers`} />}</Link></li>
      ))}</ul>}</Loaded>
      <History />
    </>
  )
}

interface HistoryRow { id: number; answer: string; is_correct: boolean; answered_at: string; prompt: string; answers: string[]; explanation: string; exercise_type: string; topic: string }
function History() {
  const [wrong, setWrong] = useState('')
  const [offset, setOffset] = useState(0)
  const data = useQuery({ queryKey: ['grammar', 'history', wrong, offset], queryFn: () => api.get<{ total: number; items: HistoryRow[] }>(`/grammar/history${query({ wrong_only: wrong ? 'true' : undefined, offset, limit: 10 })}`), placeholderData: (p) => p })
  return (
    <section className="mt-10">
      <CardHead title="Exercise history"><Segmented label="Answers" value={wrong} onChange={(v) => { setWrong(v); setOffset(0) }} options={[{ value: '', label: 'All answers' }, { value: '1', label: 'Mistakes only' }]} /></CardHead>
      <Loaded of={data}>{(d) => !d.total ? <Empty title={wrong ? 'No mistakes' : 'No exercises yet'}>{wrong ? 'Every answer so far was correct.' : 'Your answers are kept here with their explanations.'}</Empty> : <><ul className="divide-y rounded-card border bg-surface">{d.items.map((a) => <li key={a.id} className="flex gap-3 px-5 py-3">{a.is_correct ? <Check className="mt-1 size-4 shrink-0 text-good" strokeWidth={3} aria-label="correct" /> : <X className="mt-1 size-4 shrink-0 text-bad" strokeWidth={3} aria-label="wrong" />}<div className="min-w-0"><p>{a.prompt}</p><p className="text-[0.95rem]">{a.is_correct ? <strong>{a.answer}</strong> : <><span className="text-muted line-through">{a.answer}</span> <strong>{a.answers[0]}</strong></>}</p>{!a.is_correct && <p className="text-[0.95rem] text-muted">{a.explanation}</p>}<p className="text-sm text-muted">{a.topic} · {dateTime(a.answered_at)}</p></div></li>)}</ul><Pager total={d.total} offset={offset} limit={10} onChange={setOffset} /></>}</Loaded>
    </section>
  )
}

export function GrammarTopicPage() {
  const { slug } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: settings } = useSettings()
  const practice = Number(params.get('practice')) || 0
  const topic = useQuery({ queryKey: ['grammar', 'topic', slug], queryFn: () => api.get<GrammarTopicDetail>(`/grammar/topics/${slug}`) })
  const [creating, setCreating] = useState(false)
  const [asked, setAsked] = useState(false)
  usePageTitle(topic.data?.title ?? 'Grammar')
  const language = settings?.explanation_language ?? 'en'
  const generate = async () => {
    if (!settings?.ai_ready) { setAsked(true); return }
    setCreating(true)
    try { const list = await api.post<Exercise[]>(`/grammar/topics/${slug}/generate`, { count: 8 }); toast.success(`${plural(list.length, 'new exercise')} created.`); setParams({ practice: String(list.length), source: 'ai' }) } catch (e) { toast.error(message(e)) } finally { setCreating(false) }
  }
  return (
    <Loaded of={topic}>{(t) => (
      <>
        <PageHead back={BACK} title={t.title}>{practice ? <Button variant="outline" onClick={() => setParams({})}>Back to the explanation</Button> : <><Button variant="outline" busy={creating} onClick={() => void generate()}><Sparkles aria-hidden />New exercises with AI</Button><Button onClick={() => setParams({ practice: '10' })}>Practise 10 exercises</Button></>}</PageHead>
        {asked && !settings?.ai_ready && <div className="mb-5"><NotConfigured what="Creating new exercises" /></div>}
        {practice ? <Practice key={`${slug}-${practice}-${params.get('source')}`} slug={slug!} count={Math.min(50, practice)} source={params.get('source') ?? ''} /> : (
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <div className="space-y-5">
              <Card>
                {language !== 'az' && <p className="text-lg leading-relaxed">{t.explanation}</p>}
                {language !== 'en' && t.explanation_az && <p lang="az" className={cn('text-lg leading-relaxed', language === 'both' && 'mt-4 border-t pt-4')}>{t.explanation_az}</p>}
                <h2 className="mt-6 mb-2 text-lg font-semibold">Rules</h2><ol className="list-decimal space-y-2 pl-5 marker:font-semibold marker:text-muted">{t.rules.map((r) => <li key={r}>{r}</li>)}</ol>
              </Card>
              <Card><h2 className="mb-2 text-lg font-semibold">Common mistakes</h2><ul className="divide-y">{t.common_mistakes.map((m) => <li key={m[0]} className="py-3"><p className="flex gap-2"><X className="mt-1 size-4 shrink-0 text-bad" strokeWidth={3} aria-label="wrong" />{m[0]}</p><p className="flex gap-2 font-semibold"><Check className="mt-1 size-4 shrink-0 text-good" strokeWidth={3} aria-label="correct" />{m[1]}</p>{m[2] && <p className="pl-6 text-[0.95rem] text-muted">{m[2]}</p>}</li>)}</ul></Card>
            </div>
            <div className="space-y-5">
              <Card><h2 className="mb-2 text-lg font-semibold">Examples</h2><ul className="space-y-2 font-serif text-lg" data-lookup="grammar">{t.examples.map((e) => <li key={e}>{e}</li>)}</ul></Card>
              {t.own_errors.length > 0 && <Card><h2 className="mb-2 text-lg font-semibold">From your own answers</h2><ul className="space-y-2">{t.own_errors.map((e) => <li key={e.id}><span className="line-through decoration-bad">{e.original}</span> → <strong>{e.corrected}</strong>{e.occurrences > 1 && <span className="tnum text-muted"> {e.occurrences}×</span>}</li>)}</ul></Card>}
            </div>
          </div>
        )}
      </>
    )}</Loaded>
  )
}

function Practice({ slug, count, source }: { slug: string; count: number; source: string }) {
  const refresh = useRefreshProgress()
  const client = useQueryClient()
  const [round, setRound] = useState(0)
  const [kind, setKind] = useState('')
  const [index, setIndex] = useState(0)
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState<{ is_correct: boolean; answers: string[]; explanation: string } | null>(null)
  const [score, setScore] = useState(0)
  const list = useQuery({ queryKey: ['exercises', slug, count, kind, source, round], queryFn: () => api.get<Exercise[]>(`/grammar/topics/${slug}/exercises${query({ count, kind, source })}`), staleTime: Infinity, gcTime: 0, refetchOnWindowFocus: false })
  useEffect(() => { setIndex(0); setScore(0); setAnswer(''); setResult(null) }, [kind, round])
  const check = useMutation({ mutationFn: ({ id, text }: { id: number; text: string }) => api.post<NonNullable<typeof result>>(`/grammar/exercises/${id}/answer`, { answer: text }), onSuccess: (r) => { setResult(r); if (r.is_correct) setScore((s) => s + 1); refresh('grammar') }, onError: (e) => toast.error(message(e)) })
  const next = () => { setIndex(index + 1); setAnswer(''); setResult(null) }
  const filter = <Segmented label="Exercise type" value={kind} onChange={setKind} options={[{ value: '', label: 'Mixed' }, ...Object.entries(KINDS).map(([value, l]) => ({ value, label: l }))]} />
  if (list.isPending) return <Spinner />
  if (list.error) return <Notice tone="bad">{message(list.error)}</Notice>
  if (!list.data.length) return <div className="space-y-4">{filter}<Empty title="No exercises of this type">Choose another type.</Empty></div>
  const e = list.data[index]
  if (!e) return <Card className="max-w-2xl"><h2 className="text-2xl font-semibold">{score} of {list.data.length} correct</h2><p className="mt-1 text-muted">{score === list.data.length ? 'Excellent. Try another topic, or come back in a few days.' : 'Exercises that you answered wrongly come first in the next round.'}</p><div className="mt-5 flex gap-2"><Button onClick={() => { void client.invalidateQueries({ queryKey: ['grammar'] }); setRound(round + 1) }}>Next round</Button><LinkButton to="/grammar" variant="outline">Other topics</LinkButton></div></Card>
  const single = e.exercise_type === 'gap'
  return (
    <div className="max-w-3xl space-y-4">
      {index === 0 && !result && filter}
      <Progress value={index} max={list.data.length} label="Progress" />
      <Card className="space-y-5 p-6">
        <p className="tnum text-sm text-muted">{KINDS[e.exercise_type]} · {index + 1} of {list.data.length}{e.difficulty && ` · ${e.difficulty}`}</p>
        <p className="font-serif text-2xl leading-snug">{e.prompt}</p>
        {e.exercise_type === 'choice' ? (
          <ul className="grid gap-2 sm:grid-cols-2">{e.options.map((o) => <li key={o}><button type="button" disabled={result !== null || check.isPending} onClick={() => { setAnswer(o); check.mutate({ id: e.id, text: o }) }} className={cn('w-full rounded-lg border px-4 py-2.5 text-left font-semibold enabled:hover:bg-sunken', result?.answers.includes(o) && 'border-good bg-good-soft', result && o === answer && !result.is_correct && 'border-bad bg-bad-soft')}>{o}</button></li>)}</ul>
        ) : (
          <form className="space-y-3" onSubmit={(ev) => { ev.preventDefault(); if (result) next(); else if (answer.trim()) check.mutate({ id: e.id, text: answer }) }}>
            {single ? <Input key={e.id} aria-label="Your answer" autoFocus autoComplete="off" spellCheck={false} className="max-w-sm" value={answer} readOnly={result !== null} onChange={(ev) => setAnswer(ev.target.value)} /> : <Textarea key={e.id} aria-label="Your answer" autoFocus spellCheck={false} className="min-h-20" placeholder="Write the complete sentence" value={answer} readOnly={result !== null} onChange={(ev) => setAnswer(ev.target.value)} onKeyDown={(ev) => { if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); ev.currentTarget.form?.requestSubmit() } }} />}
            {!result && <Button type="submit" busy={check.isPending} disabled={!answer.trim()}>Check</Button>}
          </form>
        )}
        {result && <div role="status" className={cn('rounded-lg p-4', result.is_correct ? 'bg-good-soft' : 'bg-bad-soft')}><p className="flex items-center gap-2 font-semibold">{result.is_correct ? <><Check className="size-5 text-good" strokeWidth={3} aria-hidden />Correct</> : <><X className="size-5 text-bad" strokeWidth={3} aria-hidden />Not correct</>}</p>{!result.is_correct && <p className="mt-1">Answer: <strong>{result.answers.join(' / ')}</strong></p>}<p className="mt-1">{result.explanation}</p></div>}
        {result && <Button autoFocus onClick={next}>{index + 1 < list.data.length ? 'Next' : 'Show result'}<ArrowRight aria-hidden /></Button>}
      </Card>
    </div>
  )
}

/* ---------------------------------------------------------- error database */
export function TrendBadge({ trend }: { trend: ErrorTrend['trend'] }) {
  if (trend === 'improving') return <Badge tone="good"><TrendingDown className="size-3.5" aria-hidden />Fewer mistakes</Badge>
  if (trend === 'worsening') return <Badge tone="bad"><TrendingUp className="size-3.5" aria-hidden />More mistakes</Badge>
  return <Badge>{trend === 'stable' ? 'No change' : 'Not enough data'}</Badge>
}
export function GrammarErrorsPage() {
  usePageTitle('My mistakes')
  const client = useQueryClient()
  const summary = useQuery({ queryKey: ['grammar', 'summary'], queryFn: () => api.get<Summary>('/grammar/errors/summary') })
  const [params, setParams] = useSearchParams()
  const category = params.get('category') ?? ''
  const [q, setQ] = useState('')
  const [resolved, setResolved] = useState(false)
  const [sort, setSort] = useState('frequent')
  const [offset, setOffset] = useState(0)
  const [adding, setAdding] = useState(false)
  const [open, setOpen] = useState<GrammarError | null>(null)
  const search = useDebounced(q)
  useEffect(() => setOffset(0), [category, search, resolved, sort])
  const errors = useQuery({ queryKey: ['grammar', 'errors', category, search, resolved, sort, offset], queryFn: () => api.get<{ total: number; items: GrammarError[] }>(`/grammar/errors${query({ category, q: search, resolved: resolved ? undefined : 'false', sort, offset, limit: 15 })}`), placeholderData: (p) => p })
  const reload = () => { void client.invalidateQueries({ queryKey: ['grammar'] }); void client.invalidateQueries({ queryKey: ['analytics'] }) }
  const patch = async (e: GrammarError) => { try { await api.patch(`/grammar/errors/${e.id}`, { resolved: !e.resolved }); reload(); toast.success(e.resolved ? 'The mistake is active again.' : 'Marked as learnt.') } catch (x) { toast.error(message(x)) } }
  const remove = async (e: GrammarError) => { try { await api.delete(`/grammar/errors/${e.id}`); reload(); toast.success('The mistake was moved to the recycle bin.') } catch (x) { toast.error(message(x)) } }
  return (
    <>
      <PageHead back={BACK} title="My mistakes" note="Collected from your speaking and writing assessments. Repeated mistakes are counted together."><Button variant="outline" onClick={() => setAdding(true)}><Plus aria-hidden />Add a mistake</Button></PageHead>
      <div className="grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <Card><h2 className="mb-2 font-semibold">Categories</h2><Loaded of={summary}>{(s) => !s.categories.length ? <p className="text-muted">No mistakes recorded yet.</p> : <ul className="space-y-0.5">{s.categories.map((c) => { const trend = s.trends.find((t) => t.category === c.category)?.trend; return <li key={c.category}><button type="button" aria-pressed={category === c.category} onClick={() => setParams(category === c.category ? {} : { category: c.category })} className={cn('w-full rounded-lg px-3 py-2 text-left', category === c.category ? 'bg-accent-soft' : 'hover:bg-sunken')}><span className="flex justify-between gap-2"><span className="font-semibold">{c.category}</span><span className="tnum">{c.count}</span></span>{trend && trend !== 'not enough data' && <span className="mt-1 block"><TrendBadge trend={trend} /></span>}</button></li> })}</ul>}</Loaded></Card>
        <div>
          <div className="mb-4 flex flex-wrap items-center gap-3"><Input aria-label="Search mistakes" placeholder="Search" className="w-48" value={q} onChange={(e) => setQ(e.target.value)} /><Segmented label="Order" value={sort} onChange={setSort} options={[{ value: 'frequent', label: 'Most frequent' }, { value: 'recent', label: 'Most recent' }]} /><div className="ml-auto"><Switch checked={resolved} onChange={setResolved} label="Show learnt mistakes" /></div></div>
          <Loaded of={errors}>{(d) => !d.total ? <Empty title="No mistakes here">{category || q ? 'Change the filter.' : 'Assess a speaking or writing answer, or add a mistake yourself.'}</Empty> : <><ul className="divide-y rounded-card border bg-surface">{d.items.map((e) => (
            <li key={e.id} className="px-5 py-4">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-lg"><span className="line-through decoration-bad">{e.original}</span><ArrowRight className="size-4 text-muted" aria-label="corrected to" /><strong>{e.corrected || '(leave out)'}</strong>{e.resolved && <Badge tone="good"><Check className="size-3.5" aria-hidden />Learnt</Badge>}</p>
              <p className="text-[0.95rem] text-muted">{e.explanation}</p>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted"><Badge>{e.category}</Badge><button type="button" className="tnum underline underline-offset-4" onClick={() => setOpen(e)}>{plural(e.occurrences, 'time')}, last on {longDate(e.last_seen_at)}</button><span className="ml-auto flex gap-1">{e.topic_slug && <LinkButton size="sm" variant="ghost" to={`/grammar/${e.topic_slug}`}>Study topic</LinkButton>}<Button size="sm" variant="ghost" onClick={() => void patch(e)}>{e.resolved ? 'Not learnt yet' : 'I have learnt this'}</Button><Confirm danger title="Delete this mistake?" action="Delete mistake" onConfirm={() => remove(e)} trigger={<Button size="sm" variant="ghost">Delete</Button>}>It moves to the recycle bin and no longer counts in your statistics.</Confirm></span></div>
            </li>))}</ul><Pager total={d.total} offset={offset} limit={15} onChange={setOffset} /></>}</Loaded>
        </div>
      </div>
      {adding && summary.data && <AddError categories={summary.data.all_categories} onClose={() => setAdding(false)} onDone={() => { setAdding(false); reload() }} />}
      {open && <Events error={open} onClose={() => setOpen(null)} />}
    </>
  )
}
function Events({ error, onClose }: { error: GrammarError; onClose: () => void }) {
  const list = useQuery({ queryKey: ['grammar', 'events', error.id], queryFn: () => api.get<{ source_type: string; source_id: number | null; occurred_at: string }[]>(`/grammar/errors/${error.id}/events`) })
  const link = (e: { source_type: string; source_id: number | null }) => (e.source_id && e.source_type.startsWith('speaking') ? `/speaking/answers/${e.source_id}` : e.source_id && e.source_type.startsWith('writing') ? `/writing/answers/${e.source_id}` : e.source_id && e.source_type.startsWith('mock') ? `/mock-exams/${e.source_id}` : null)
  return <Dialog open onClose={onClose} title={`${error.original} → ${error.corrected || '(leave out)'}`} description={error.category}><Loaded of={list}>{(rows) => <ul className="divide-y">{rows.map((e, i) => { const to = link(e); return <li key={i} className="flex justify-between gap-4 py-2"><span>{to ? <Link to={to} className="font-semibold text-accent-text underline underline-offset-4">{e.source_type.startsWith('mock') ? 'Mock exam, Speaking' : `${label(e.source_type)} answer`}</Link> : 'Added by you'}</span><span className="tnum text-muted">{dateTime(e.occurred_at)}</span></li> })}</ul>}</Loaded></Dialog>
}
function AddError({ categories, onClose, onDone }: { categories: string[]; onClose: () => void; onDone: () => void }) {
  const [v, setV] = useState({ original: '', corrected: '', category: categories[0], explanation: '' })
  const save = useMutation({ mutationFn: () => api.post('/grammar/errors', v), onSuccess: onDone })
  return (
    <Dialog open onClose={onClose} title="Add a mistake" description="For example from a lesson or a corrected essay">
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <Field label="What you wrote or said">{(i) => <Input id={i} required maxLength={500} value={v.original} onChange={(e) => setV({ ...v, original: e.target.value })} />}</Field>
        <Field label="Correct version">{(i) => <Input id={i} required maxLength={500} value={v.corrected} onChange={(e) => setV({ ...v, corrected: e.target.value })} />}</Field>
        <Field label="Category">{(i) => <Select id={i} value={v.category} onChange={(category) => setV({ ...v, category })} options={categories.map((c) => ({ value: c, label: c }))} />}</Field>
        <Field label="Explanation (optional)">{(i) => <Textarea id={i} className="min-h-16" maxLength={1000} value={v.explanation} onChange={(e) => setV({ ...v, explanation: e.target.value })} />}</Field>
        {save.error && <Notice tone="bad">{message(save.error)}</Notice>}
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" busy={save.isPending}>Add mistake</Button></div>
      </form>
    </Dialog>
  )
}
