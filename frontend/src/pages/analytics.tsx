import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { BAND_AXIS, BandChart, Bars, ChartFrame, COLORS, Growth, grouped, RankList, SPEAKING_CRITERIA, TimeLines, WRITING_CRITERIA } from '@/components/charts'
import { Badge, Card, CardHead, Empty, Field, Input, Loaded, PageHead, Pager, Segmented, Select, Tabs } from '@/components/ui'
import { api, query } from '@/lib/api'
import { usePageTitle, useSettings } from '@/lib/hooks'
import type { ErrorTrend, Report, Skill } from '@/lib/types'
import { addDays, band, dateTime, isoDay, label, longDate, minutes, percent, shortDate, SKILLS } from '@/lib/utils'
import { TrendBadge } from './grammar'

const RANGES = [{ value: '7', label: '7 days' }, { value: '30', label: '30 days' }, { value: '90', label: '90 days' }, { value: '180', label: '6 months' }, { value: 'all', label: 'All time' }, { value: 'custom', label: 'Custom' }]

export function AnalyticsPage() {
  usePageTitle('Analytics')
  const { data: settings } = useSettings()
  const [params, setParams] = useSearchParams()
  const today = isoDay(new Date())
  const range = params.get('range') ?? '30'
  const start = params.get('start') ?? addDays(today, -13)
  const end = params.get('end') ?? today
  const valid = range !== 'custom' || (start <= end && Boolean(start && end))
  const set = (values: Record<string, string>) => setParams((p) => { for (const [k, v] of Object.entries(values)) p.set(k, v); return p }, { replace: true })
  const data = useQuery({ queryKey: ['analytics', range, range === 'custom' ? start : '', range === 'custom' ? end : ''], queryFn: () => api.get<Report>(`/analytics${query({ range, start: range === 'custom' ? start : undefined, end: range === 'custom' ? end : undefined })}`), enabled: valid, placeholderData: (p) => p })
  return (
    <>
      <PageHead title="Analytics" note={data.data ? `${longDate(data.data.from)} to ${longDate(data.data.to)}` : 'Results from your own practice'} />
      <div className="sticky top-15 z-20 -mx-4 mb-6 flex flex-wrap items-end gap-3 border-b bg-bg px-4 py-3 sm:-mx-6 sm:px-6">
        <Segmented label="Period" value={range} onChange={(v) => set({ range: v })} options={RANGES} />
        {range === 'custom' && <><Field label="From" className="w-40">{(i) => <Input id={i} type="date" max={end} value={start} onChange={(e) => set({ start: e.target.value })} />}</Field><Field label="To" className="w-40">{(i) => <Input id={i} type="date" min={start} max={today} value={end} onChange={(e) => set({ end: e.target.value })} />}</Field></>}
        {!valid && <p className="text-bad">The first day must be before the last day.</p>}
      </div>
      {valid && <Loaded of={data}>{(r) => <Charts r={r} target={settings?.target_overall ?? 7.5} />}</Loaded>}
    </>
  )
}

function Charts({ r, target }: { r: Report; target: number }) {
  const daily = useMemo(() => grouped(r.daily, 'minutes'), [r.daily])
  const exercises = useMemo(() => grouped(r.daily, 'exercises'), [r.daily])
  const recorded = useMemo(() => grouped(r.recording_minutes, 'minutes'), [r.recording_minutes])
  const words = useMemo(() => grouped(r.writing_words, 'words'), [r.writing_words])
  const per = r.daily.length > 21 ? 'per week' : 'per day'
  const any = (rows: any[], key: string) => rows.some((x) => x[key] > 0)
  const criteria = SPEAKING_CRITERIA.filter((c) => r.speaking.some((s) => (s as any)[c.key] !== null))
  const fluency = r.speaking.filter((s) => s.wpm !== null)
  const fillers = r.speaking.filter((s) => s.fillers_per_100 !== null)
  const skillSeries = (skill: Skill) => ({ key: 'band', label: label(skill), color: COLORS[skill] })
  const totals = Object.entries(r.exercise_totals).sort((a, b) => b[1] - a[1])
  const tests = (skill: 'listening' | 'reading') => r.tests.filter((t) => t.skill === skill).map((t) => ({ ...t, share: t.accuracy * 100 }))
  const date = { key: 'date', label: 'Date' }
  return (
    <Tabs items={[
      { value: 'overview', label: 'Overview', content: (
        <div className="grid gap-5 lg:grid-cols-2">
          <BandChart bands={r.bands} target={target} className="lg:col-span-2" height={320} />
          <Comparison r={r} />
          <ChartFrame title="Study time" note={`Minutes ${per}`} rows={daily} columns={[{ key: 'full', label: 'Period', format: (v) => v }, { key: 'minutes', label: 'Minutes', digits: 0 }]} empty={!any(daily, 'minutes') && 'No study time was recorded in this period.'}><Bars data={daily} series={{ key: 'minutes', label: 'Study time', color: 'var(--s1)' }} unit=" min" /></ChartFrame>
          <ChartFrame title="Completed exercises" note={`Answers, tests and exercises ${per}`} rows={exercises} columns={[{ key: 'full', label: 'Period', format: (v) => v }, { key: 'exercises', label: 'Exercises', digits: 0 }]} empty={!any(exercises, 'exercises') && 'No exercises were completed in this period.'}><Bars data={exercises} series={{ key: 'exercises', label: 'Exercises', color: 'var(--s2)' }} /></ChartFrame>
          <Card><CardHead title="Exercises by area" />{totals.length ? <RankList format={(v) => String(v)} items={totals.map(([k, v]) => ({ key: k, label: label(k), value: v, color: COLORS[k] ?? 'var(--muted)' }))} /> : <p className="text-muted">No exercises were completed in this period.</p>}</Card>
          <Card><CardHead title="Study plan" note="Planned tasks in this period" />{r.plan.planned ? <><p className="tnum text-5xl font-semibold tracking-tighter">{percent(r.plan.completed / r.plan.planned)}</p><p className="mt-1 text-muted">{r.plan.completed} of {r.plan.planned} planned tasks completed{r.plan.skipped > 0 && `, ${r.plan.skipped} skipped`}</p></> : <p className="text-muted">No tasks were planned. <Link to="/planner" className="font-semibold text-accent-text underline underline-offset-4">Create a weekly plan</Link></p>}</Card>
        </div>) },
      { value: 'speaking', label: 'Speaking', content: (
        <div className="grid gap-5 lg:grid-cols-2">
          <ChartFrame className="lg:col-span-2" title="Speaking criteria" note="Only criteria that could be assessed" rows={r.speaking} legend={criteria} columns={[date, { key: 'part', label: 'Part', digits: 0 }, ...SPEAKING_CRITERIA.map((c) => ({ key: c.key, label: c.label })), { key: 'band', label: 'Band' }]} empty={!r.speaking.length && 'No speaking answers were assessed in this period.'}><TimeLines data={r.speaking} series={criteria} domain={BAND_AXIS} title={(x) => `${longDate(x.date)} · Part ${x.part}`} /></ChartFrame>
          <ChartFrame title="Speaking speed" note="Words per minute in recorded answers" rows={fluency} columns={[date, { key: 'part', label: 'Part', digits: 0 }, { key: 'wpm', label: 'Words per minute', digits: 0 }]} empty={!fluency.length && 'No recorded answers were assessed in this period.'}><TimeLines data={fluency} series={[{ key: 'wpm', label: 'Words per minute', color: COLORS.speaking }]} domain={[0, 'auto']} digits={0} title={(x) => `${longDate(x.date)} · Part ${x.part}`} /></ChartFrame>
          <ChartFrame title="Fillers" note="Um, er, like, you know: per 100 words" rows={fillers} columns={[date, { key: 'part', label: 'Part', digits: 0 }, { key: 'fillers_per_100', label: 'Per 100 words' }]} empty={!fillers.length && 'No speaking answers were assessed in this period.'}><TimeLines data={fillers} series={[{ key: 'fillers_per_100', label: 'Fillers per 100 words', color: COLORS.speaking }]} domain={[0, 'auto']} title={(x) => `${longDate(x.date)} · Part ${x.part}`} /></ChartFrame>
          <ChartFrame className="lg:col-span-2" title="Recording time" note={`Minutes ${per}`} rows={recorded} columns={[{ key: 'full', label: 'Period', format: (v) => v }, { key: 'minutes', label: 'Minutes' }]} empty={!any(recorded, 'minutes') && 'Nothing was recorded in this period.'}><Bars data={recorded} series={{ key: 'minutes', label: 'Recorded', color: COLORS.speaking }} unit=" min" digits={1} /></ChartFrame>
          <History skill="speaking" />
        </div>) },
      { value: 'writing', label: 'Writing', content: (
        <div className="grid gap-5 lg:grid-cols-2">
          <ChartFrame className="lg:col-span-2" title="Writing criteria" rows={r.writing} legend={WRITING_CRITERIA} columns={[date, { key: 'task', label: 'Task', digits: 0 }, ...WRITING_CRITERIA.map((c) => ({ key: c.key, label: c.label })), { key: 'band', label: 'Band' }]} empty={!r.writing.length && 'No writing answers were assessed in this period.'}><TimeLines data={r.writing} series={WRITING_CRITERIA} domain={BAND_AXIS} title={(x) => `${longDate(x.date)} · Task ${x.task}, ${x.category}`} /></ChartFrame>
          <ChartFrame title="Words written" note={per} rows={words} columns={[{ key: 'full', label: 'Period', format: (v) => v }, { key: 'words', label: 'Words', digits: 0 }]} empty={!any(words, 'words') && 'Nothing was written in this period.'}><Bars data={words} series={{ key: 'words', label: 'Words', color: COLORS.writing }} /></ChartFrame>
          <ChartFrame title="Length of each answer" note="Words per submitted answer" rows={r.writing} columns={[date, { key: 'task', label: 'Task', digits: 0 }, { key: 'words', label: 'Words', digits: 0 }]} empty={!r.writing.length && 'No writing answers were assessed in this period.'}><TimeLines data={r.writing} series={[{ key: 'words', label: 'Words', color: COLORS.writing }]} domain={[0, 'auto']} digits={0} title={(x) => `${longDate(x.date)} · Task ${x.task}`} /></ChartFrame>
          <History skill="writing" />
        </div>) },
      ...(['listening', 'reading'] as const).map((skill) => ({ value: skill, label: label(skill), content: (() => {
        const rows = tests(skill)
        const full = rows.filter((x) => x.band !== null)
        return (
          <div className="grid gap-5 lg:grid-cols-2">
            <ChartFrame title="Accuracy" note="Share of correct answers in each attempt" rows={rows} columns={[date, { key: 'raw', label: 'Correct', digits: 0 }, { key: 'total', label: 'Questions', digits: 0 }, { key: 'share', label: '%', digits: 0 }]} empty={!rows.length && 'No tests were finished in this period.'}><TimeLines data={rows} series={[{ key: 'share', label: 'Correct', color: COLORS[skill] }]} domain={[0, 100]} digits={0} unit="%" title={(x) => `${longDate(x.date)}, ${x.raw}/${x.total}`} /></ChartFrame>
            <ChartFrame title="Bands in full tests" note="Tests with 40 questions" rows={full} columns={[date, { key: 'raw', label: 'Raw score', digits: 0 }, { key: 'minutes', label: 'Minutes', digits: 0 }, { key: 'band', label: 'Band' }]} empty={!full.length && 'Finish a complete test to get a band.'}><TimeLines data={full} series={[skillSeries(skill)]} domain={BAND_AXIS} title={(x) => `${longDate(x.date)}, ${x.raw}/${x.total}`} /></ChartFrame>
            <Card className="lg:col-span-2"><CardHead title="Accuracy by question type" note="Weakest type first" />{r.question_types[skill].length ? <div className="max-w-3xl"><RankList max={1} format={percent} color={COLORS[skill]} items={[...r.question_types[skill]].sort((a, b) => a.accuracy - b.accuracy).map((t) => ({ key: t.type, label: label(t.type), value: t.accuracy, note: `${t.correct} of ${t.answered}` }))} /></div> : <p className="text-muted">No tests were finished in this period.</p>}</Card>
          </div>
        ) })() })),
      { value: 'language', label: 'Vocabulary and grammar', content: (
        <div className="grid gap-5 lg:grid-cols-2">
          <ChartFrame title="Vocabulary growth" rows={r.vocabulary} legend={VOCABULARY} columns={[date, ...VOCABULARY.map((v) => ({ key: v.key, label: v.label, digits: 0 }))]} empty={!r.vocabulary.length && 'Your vocabulary list is empty.'}><Growth data={r.vocabulary} series={VOCABULARY} /></ChartFrame>
          <ChartFrame title="Grammar accuracy" note="Correct answers per day" rows={r.grammar.map((g) => ({ ...g, share: g.accuracy * 100 }))} columns={[date, { key: 'answered', label: 'Answered', digits: 0 }, { key: 'share', label: 'Correct %', digits: 0 }]} empty={!r.grammar.length && 'No grammar exercises were answered in this period.'}><TimeLines data={r.grammar.map((g) => ({ ...g, share: g.accuracy * 100 }))} series={[{ key: 'share', label: 'Correct', color: COLORS.grammar }]} domain={[0, 100]} digits={0} unit="%" title={(x) => `${longDate(x.date)}, ${x.answered} answered`} /></ChartFrame>
          <Card><CardHead title="Vocabulary status" note="All words today" /><RankList format={(v) => String(v)} color={COLORS.vocabulary} items={['new', 'learning', 'reviewing', 'mastered'].map((s) => ({ key: s, label: label(s), value: r.vocabulary_status[s] ?? 0 }))} /></Card>
          <Card><CardHead title="Grammar topics" note="Accuracy in this period, weakest first" />{r.grammar_topics.length ? <RankList max={1} format={percent} color={COLORS.grammar} items={r.grammar_topics.slice(0, 8).map((t) => ({ key: t.slug, label: <Link className="underline-offset-4 hover:underline" to={`/grammar/${t.slug}`}>{t.title}</Link>, value: t.accuracy, note: `${t.answered} answered` }))} /> : <p className="text-muted">No grammar exercises were answered in this period.</p>}</Card>
        </div>) },
      { value: 'errors', label: 'Mistakes', content: <Mistakes r={r} /> },
    ]} />
  )
}
const VOCABULARY = [{ key: 'saved', label: 'In your list', color: 'var(--s1)' }, { key: 'studied', label: 'Practised', color: 'var(--s2)' }]

function Mistakes({ r }: { r: Report }) {
  const top = r.error_trends.slice(0, 5)
  if (!r.errors.length) return <Empty title="No mistakes in this period">Mistakes are collected when a speaking or writing answer is assessed.</Empty>
  const rate = (v: number | null) => (v === null ? '–' : v.toFixed(1))
  return (
    <div className="space-y-5">
      <Card><CardHead title="Top 5 recurring mistakes" note="Rate per 1,000 words, first half of the period compared with the second half" />
        <div className="overflow-x-auto"><table className="tnum w-full min-w-xl"><thead><tr className="text-left text-sm text-muted"><th className="pb-2 font-semibold">Category</th><th className="pb-2 text-right font-semibold">Total</th><th className="pb-2 text-right font-semibold">Before</th><th className="pb-2 text-right font-semibold">Now</th><th className="pb-2 pl-6 font-semibold">Trend</th></tr></thead><tbody>{top.map((t: ErrorTrend) => <tr key={t.category} className="border-t"><td className="py-2.5"><Link to={`/grammar/errors?category=${encodeURIComponent(t.category)}`} className="font-semibold underline-offset-4 hover:underline">{t.category}</Link></td><td className="text-right">{t.count}</td><td className="text-right">{rate(t.rate_before)}</td><td className="text-right">{rate(t.rate_after)}</td><td className="pl-6"><TrendBadge trend={t.trend} /></td></tr>)}</tbody></table></div>
      </Card>
      <Card><CardHead title="All categories" note="Number of mistakes in this period" /><div className="max-w-3xl"><RankList format={(v) => String(v)} color="var(--s1)" items={r.errors.map((e) => ({ key: e.category, label: e.category, value: e.count }))} /></div></Card>
    </div>
  )
}

/** This period next to the one before it, with the same length. */
function Comparison({ r }: { r: Report }) {
  const [unit, setUnit] = useState<'week' | 'month'>('week')
  const { current, previous } = r.comparisons[unit]
  const rows: { name: string; now: number | undefined; before: number | undefined; format: (v: number) => string; change?: (d: number) => string }[] = [
    { name: 'Study time', now: current.minutes, before: previous.minutes, format: minutes }, { name: 'Exercises', now: current.exercises, before: previous.exercises, format: String }, { name: 'Vocabulary reviews', now: current.reviews, before: previous.reviews, format: String }, { name: 'New words', now: current.new_words, before: previous.new_words, format: String },
    ...SKILLS.map((s) => ({ name: `${label(s)} band`, now: current.bands[s], before: previous.bands[s], format: (v: number) => v.toFixed(1) })),
    ...Object.keys({ ...current.accuracy, ...previous.accuracy }).map((k) => ({ name: `${label(k)} accuracy`, now: current.accuracy[k], before: previous.accuracy[k], format: percent, change: (d: number) => `${Math.abs(Math.round(d * 100))} points` })),
  ].filter((x) => x.now !== undefined && x.now !== null || (x.before !== undefined && x.before !== null))
  const change = ({ now, before, format, change }: (typeof rows)[number]) => {
    if (now === undefined || now === null || before === undefined || before === null) return '–'
    const text = (change ?? ((d: number) => format(Math.abs(d))))(now - before)
    return !/[1-9]/.test(text) ? 'no change' : `${now > before ? '+' : '−'}${text}`
  }
  return (
    <Card className="lg:col-span-2"><CardHead title="Comparison" note={`${shortDate(current.from)} – ${shortDate(current.to)} and ${shortDate(previous.from)} – ${shortDate(previous.to)}`}><Segmented label="Compare" value={unit} onChange={(v) => setUnit(v as 'week' | 'month')} options={[{ value: 'week', label: 'Week' }, { value: 'month', label: 'Month' }]} /></CardHead>
      <table className="tnum w-full"><thead><tr className="text-left text-sm text-muted"><th className="pb-2 font-semibold">Measure</th><th className="pb-2 text-right font-semibold">Previous {unit}</th><th className="pb-2 text-right font-semibold">This {unit}</th><th className="pb-2 text-right font-semibold">Change</th></tr></thead><tbody>{rows.map((x) => <tr key={x.name} className="border-t"><td className="py-2">{x.name}</td><td className="text-right text-muted">{x.before === undefined || x.before === null ? '–' : x.format(x.before)}</td><td className="text-right font-semibold">{x.now === undefined || x.now === null ? '–' : x.format(x.now)}</td><td className="text-right">{change(x)}</td></tr>)}</tbody></table>
    </Card>
  )
}

interface AuditRow { id: number; skill: string; source_id: number; original_answer: string; estimated_band: number | null; provider: string; model: string; assessment_version: string; created_at: string }
const offline = (a: AuditRow) => !a.provider || a.provider === 'local'
/** Every assessment that was ever made, with its method and version. */
function History({ skill }: { skill: 'speaking' | 'writing' }) {
  const [offset, setOffset] = useState(0)
  const [method, setMethod] = useState('')
  const data = useQuery({ queryKey: ['assessments', skill], queryFn: () => api.get<{ total: number; items: AuditRow[] }>(`/assessments${query({ skill, limit: 200 })}`) })
  return (
    <Card className="lg:col-span-2"><CardHead title="Assessment log" note="All periods, newest first"><Select aria-label="Method" className="w-40" value={method} onChange={(v) => { setMethod(v); setOffset(0) }} options={[{ value: '', label: 'All methods' }, { value: 'ai', label: 'AI examiner' }, { value: 'local', label: 'Offline check' }]} /></CardHead>
      <Loaded of={data}>{(all) => { const rows = all.items.filter((a) => !method || (offline(a) ? 'local' : 'ai') === method); return !rows.length ? <p className="text-muted">No assessments yet.</p> : <><ul className="divide-y">{rows.slice(offset, offset + 8).map((a) => <li key={a.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2"><span className="min-w-0 flex-1 basis-60"><Link to={`/${skill}/answers/${a.source_id}`} className="line-clamp-1 underline-offset-4 hover:underline">{a.original_answer}</Link><span className="block text-sm text-muted">{dateTime(a.created_at)} · version {a.assessment_version}{!offline(a) && ` · ${a.model}`}</span></span><Badge tone={offline(a) ? 'neutral' : 'accent'}>{offline(a) ? 'Offline check' : 'AI examiner'}</Badge><strong className="tnum w-10 text-right text-lg">{band(a.estimated_band)}</strong></li>)}</ul><Pager total={rows.length} offset={offset} limit={8} onChange={setOffset} /></> }}</Loaded>
    </Card>
  )
}
