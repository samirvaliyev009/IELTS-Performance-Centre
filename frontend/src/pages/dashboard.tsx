import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, Circle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { BAND_AXIS, BandChart, Bars, ChartFrame, COLORS, Growth, grouped, SPEAKING_CRITERIA, TimeLines, WRITING_CRITERIA } from '@/components/charts'
import { Badge, Card, CardHead, Hint, LinkButton, Loaded, PageHead, Progress } from '@/components/ui'
import { api, message } from '@/lib/api'
import { usePageTitle } from '@/lib/hooks'
import type { Dashboard, Skill, Task } from '@/lib/types'
import { band, cn, label, longDate, minutes, plural, SKILLS } from '@/lib/utils'

export function DashboardPage() {
  usePageTitle('Dashboard')
  const data = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get<Dashboard>('/dashboard') })
  return <Loaded of={data}>{(d) => <View d={d} />}</Loaded>
}

function View({ d }: { d: Dashboard }) {
  const charts = d.charts
  const done = d.checklist.tasks.filter((t) => t.status === 'completed').length
  const fluency = charts.speaking.filter((s) => s.wpm !== null)
  const days = grouped(charts.daily.slice(-7), 'minutes')
  return (
    <>
      <PageHead title={`Hello, ${d.user.display_name}`} note={`${longDate(d.today)}${d.days_left !== null ? ` · ${d.days_left === 0 ? 'your exam is today' : `${plural(d.days_left, 'day')} until your exam`}` : ''}`}>
        {d.exam_date === null && <LinkButton to="/settings#goals" variant="outline">Set exam date and targets</LinkButton>}
        <LinkButton to="/mock-exams">Take a mock exam</LinkButton>
      </PageHead>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <BandPanel d={d} />
          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-card border bg-line sm:grid-cols-4">
            {[['Study time', minutes(d.study_minutes), `${minutes(d.study_minutes_today)} today`], ['Completed exercises', d.exercises.total.toLocaleString('en-GB'), `in ${plural(Object.keys(d.exercises.by_skill).length, 'area')}`], ['Current streak', plural(d.streak.current, 'day'), d.streak.active_today ? 'Today is counted' : 'Not active today yet'], ['Longest streak', plural(d.streak.longest, 'day'), 'Your record']].map(([name, value, note]) => (
              <div key={name} className="bg-surface px-5 py-4"><dt className="text-sm text-muted">{name}</dt><dd className="tnum mt-0.5 text-2xl font-semibold tracking-tight">{value}</dd><dd className="text-sm text-muted">{note}</dd></div>
            ))}
          </dl>
          <BandChart bands={charts.bands} target={d.targets.overall} />
          <ChartFrame title="Study time this week" note="Minutes per day" className="flex-1" rows={days} columns={[{ key: 'full', label: 'Day', format: (v) => v }, { key: 'minutes', label: 'Minutes', digits: 0 }]} empty={!days.some((r) => r.minutes > 0) && 'Study time is measured while you work on a practice page. Nothing was recorded in the last seven days.'}>
            <Bars data={days} series={{ key: 'minutes', label: 'Study time', color: 'var(--s1)' }} unit=" min" />
          </ChartFrame>
        </div>
        <div className="min-w-0 space-y-5">
          <Card>
            <CardHead title="Today" note={d.checklist.tasks.length ? `${done} of ${plural(d.checklist.tasks.length, 'task')} done` : 'No tasks are planned for today'}><LinkButton to="/planner" variant="quiet" size="text">Open planner</LinkButton></CardHead>
            <Checklist tasks={d.checklist.tasks} />
            <ul className="mt-4 space-y-3 border-t pt-4">
              {d.checklist.goals.map((g) => {
                const reached = g.done >= g.target
                const text = <span className="flex items-baseline justify-between gap-3"><span className="font-semibold">{g.title}</span><span className="tnum text-sm text-muted">{g.target === 0 ? 'nothing due' : `${g.done} of ${g.target} ${g.unit}`}{reached && g.target > 0 && <Check className="ml-1 inline size-4 text-good" aria-label="reached" />}</span></span>
                return <li key={g.key}>{g.link ? <Link to={g.link} className="block hover:underline underline-offset-4">{text}</Link> : text}{g.target > 0 && <Progress className="mt-1" value={g.done} max={g.target} label={g.title} tone={reached ? 'bg-good' : undefined} />}</li>
              })}
            </ul>
          </Card>
          <Card>
            <CardHead title="Recommended for you" note="Based on your weakest results and the distance to your targets" />
            <ul className="-mx-2 space-y-1">
              {d.recommendations.map((r) => (
                <li key={r.title}>
                  <Link to={r.link} className="group flex gap-3 rounded-lg p-2 hover:bg-sunken">
                    <span className="mt-2 size-2.5 shrink-0 rounded-full" style={{ background: COLORS[r.skill] ?? 'var(--muted)' }} aria-hidden />
                    <span className="min-w-0 flex-1"><span className="font-semibold">{r.title}</span><span className="block text-[0.95rem] text-muted">{r.reason}</span><span className="tnum text-sm text-muted">{label(r.skill)} · {r.minutes} min</span></span>
                    <ArrowRight className="mt-1 size-4 shrink-0 text-faint group-hover:text-ink" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <ChartFrame title="Vocabulary growth" note="Words in your list and words you have started to learn" rows={charts.vocabulary} legend={[{ key: 'saved', label: 'In your list', color: 'var(--s1)' }, { key: 'studied', label: 'Practised', color: 'var(--s2)' }]} columns={[{ key: 'date', label: 'Date' }, { key: 'saved', label: 'In list', digits: 0 }, { key: 'studied', label: 'Practised', digits: 0 }]} empty={!charts.vocabulary.length && 'Your vocabulary list is empty.'}>
          <Growth data={charts.vocabulary} series={[{ key: 'saved', label: 'In your list', color: 'var(--s1)' }, { key: 'studied', label: 'Practised', color: 'var(--s2)' }]} />
        </ChartFrame>
        <ChartFrame title="Grammar accuracy" note="Correct answers per day in the grammar exercises" rows={charts.grammar.map((g) => ({ ...g, share: g.accuracy * 100 }))} columns={[{ key: 'date', label: 'Date' }, { key: 'answered', label: 'Answered', digits: 0 }, { key: 'share', label: 'Correct %', digits: 0 }]} empty={!charts.grammar.length && 'Complete a grammar exercise to see your accuracy here.'}>
          <TimeLines data={charts.grammar.map((g) => ({ ...g, share: g.accuracy * 100 }))} series={[{ key: 'share', label: 'Correct', color: COLORS.grammar }]} domain={[0, 100]} digits={0} unit="%" />
        </ChartFrame>
        <ChartFrame title="Speaking fluency" note="Words per minute in recorded answers" rows={fluency} columns={[{ key: 'date', label: 'Date' }, { key: 'part', label: 'Part', digits: 0 }, { key: 'wpm', label: 'Words per minute', digits: 0 }, { key: 'fillers_per_100', label: 'Fillers per 100 words' }]} empty={!fluency.length && 'Record a speaking answer and add its transcript to see your speaking speed.'}>
          <TimeLines data={fluency} series={[{ key: 'wpm', label: 'Words per minute', color: COLORS.speaking }]} domain={[0, 'auto']} digits={0} title={(r) => `${longDate(r.date)} · Part ${r.part}`} />
        </ChartFrame>
        <ChartFrame title="Speaking assessments" note="Band for each criterion that could be assessed" rows={charts.speaking} legend={SPEAKING_CRITERIA.filter((c) => charts.speaking.some((s) => (s as any)[c.key] !== null))} columns={[{ key: 'date', label: 'Date' }, { key: 'part', label: 'Part', digits: 0 }, ...SPEAKING_CRITERIA.map((c) => ({ key: c.key, label: c.label })), { key: 'band', label: 'Band' }]} empty={!charts.speaking.length && 'Assess a speaking answer to see your criteria here.'}>
          <TimeLines data={charts.speaking} series={SPEAKING_CRITERIA.filter((c) => charts.speaking.some((s) => (s as any)[c.key] !== null))} domain={BAND_AXIS} title={(r) => `${longDate(r.date)} · Part ${r.part}`} />
        </ChartFrame>
        <ChartFrame title="Writing assessments" note="Band for each criterion" className="lg:col-span-2" rows={charts.writing} legend={WRITING_CRITERIA} columns={[{ key: 'date', label: 'Date' }, { key: 'category', label: 'Question type', format: (v) => v }, { key: 'words', label: 'Words', digits: 0 }, ...WRITING_CRITERIA.map((c) => ({ key: c.key, label: c.label })), { key: 'band', label: 'Band' }]} empty={!charts.writing.length && 'Submit a Task 1 or Task 2 answer to start your writing history.'}>
          <TimeLines data={charts.writing} series={WRITING_CRITERIA} domain={BAND_AXIS} title={(r) => `${longDate(r.date)} · Task ${r.task}, ${r.category}`} />
        </ChartFrame>
      </div>
    </>
  )
}

/** Overall estimate and one band ruler per skill: starting point, today and target on the same scale. */
function BandPanel({ d }: { d: Dashboard }) {
  const { overall, skills, missing } = d.estimates
  const gap = overall === null ? null : d.targets.overall - overall
  const first = d.first.overall ?? overall
  const share = overall === null || first === null ? 0 : d.targets.overall <= first ? 100 : Math.min(100, Math.max(0, ((overall - first) / (d.targets.overall - first)) * 100))
  return (
    <Card className="grid gap-x-8 gap-y-6 p-6 md:grid-cols-[13rem_minmax(0,1fr)]">
      <div className="flex flex-col">
        <h2 className="font-semibold">Estimated overall band</h2>
        <p className="tnum mt-1 text-7xl leading-none font-semibold tracking-tighter">{band(overall)}</p>
        <p className="mt-3 text-[0.95rem] text-muted">{overall === null ? <>Not enough results yet. Still missing: {missing.map((s) => label(s)).join(', ')}.</> : gap! <= 0 ? <>You have reached your target of {band(d.targets.overall)}.</> : <><strong className="text-ink">{gap!.toFixed(1)}</strong> below your target of {band(d.targets.overall)}</>}</p>
        {overall !== null && <div className="mt-3"><Progress value={share} label="Progress from your first estimate to your target" /><p className="tnum mt-1 text-sm text-muted">{Math.round(share)}% of the way from {band(first)} to {band(d.targets.overall)}</p></div>}
        <p className="mt-auto pt-4 text-sm text-muted">Practice estimate, not an official IELTS result.</p>
      </div>
      <div className="min-w-0">
        <ul className="space-y-4">
          {SKILLS.map((s) => <Ruler key={s} skill={s} value={skills[s].band} start={d.first[s]} target={d.targets[s]} offline={skills[s].offline_only} />)}
        </ul>
        <div className="mt-2 ml-0 flex justify-between text-[0.8125rem] text-muted sm:ml-24 sm:mr-14" aria-hidden>{[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => <span key={n} className="tnum w-3 text-center">{n}</span>)}</div>
        <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted"><span className="flex items-center gap-1.5"><span className="size-3 rounded-full border-2 border-muted" aria-hidden />First estimate</span><span className="flex items-center gap-1.5"><span className="size-3.5 rounded-full bg-muted" aria-hidden />Now</span><span className="flex items-center gap-1.5"><span className="h-4 w-0.5 bg-ink" aria-hidden />Target</span>{SKILLS.some((s) => skills[s].offline_only && skills[s].band !== null) && <span>* offline check only</span>}</p>
      </div>
    </Card>
  )
}
const at = (value: number) => `${(value / 9) * 100}%`
function Ruler({ skill, value, start, target, offline }: { skill: Skill; value: number | null; start: number | null; target: number; offline: boolean }) {
  const colour = COLORS[skill]
  return (
    <li>
      <Link to={`/${skill}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 rounded-md hover:opacity-80 sm:grid-cols-[5rem_minmax(0,1fr)_2.5rem]">
        <span className="font-semibold">{label(skill)}</span>
        <span className="relative order-3 col-span-2 mx-1.5 block h-6 sm:order-none sm:col-span-1" role="img" aria-label={`${label(skill)}: ${value === null ? 'no estimate yet' : `estimated band ${band(value)}`}, target ${band(target)}`}>
          <span className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-sunken" />
          {value !== null && start !== null && value !== start && <span className="absolute top-1/2 h-1.5 -translate-y-1/2" style={{ left: at(Math.min(start, value)), width: at(Math.abs(value - start)), background: colour, opacity: 0.45 }} />}
          {start !== null && start !== value && <span className="absolute top-1/2 size-3 -translate-1/2 rounded-full border-2 bg-surface" style={{ left: at(start), borderColor: colour }} />}
          <span className="absolute top-0.5 h-5 w-0.5 -translate-x-1/2 bg-ink" style={{ left: at(target) }} />
          {value !== null && <span className="absolute top-1/2 size-4 -translate-1/2 rounded-full ring-2 ring-surface" style={{ left: at(value), background: colour }} />}
        </span>
        <span className="tnum text-right text-xl font-semibold">{band(value)}{offline && value !== null && <Hint text="Based only on the offline check, which looks at language and structure but not at ideas in depth."><span className="ml-0.5 align-super text-sm text-muted">*</span></Hint>}</span>
      </Link>
    </li>
  )
}

export function Checklist({ tasks }: { tasks: Task[] }) {
  const client = useQueryClient()
  const change = useMutation({
    mutationFn: (t: Task) => api.patch<Task>(`/planner/tasks/${t.id}`, { status: t.status === 'completed' ? 'pending' : 'completed' }),
    onSettled: () => { for (const key of ['dashboard', 'planner', 'analytics']) void client.invalidateQueries({ queryKey: [key] }) },
    onError: (e) => toast.error(message(e)),
  })
  if (!tasks.length) return <p className="text-muted">Add your own task in the planner, or pick a recommendation below.</p>
  return (
    <ul className="space-y-1">
      {tasks.map((t) => {
        const done = change.isPending && change.variables.id === t.id ? t.status !== 'completed' : t.status === 'completed'
        return (
          <li key={t.id} className="flex items-start gap-3">
            <button type="button" role="checkbox" aria-checked={done} aria-label={`${t.title}: completed`} onClick={() => change.mutate(t)} className="-m-1.5 p-1.5">{done ? <span className="grid size-5 place-items-center rounded-full bg-good text-surface"><Check className="size-3.5" strokeWidth={3} /></span> : <Circle className="size-5 text-faint" />}</button>
            <span className={cn('min-w-0 flex-1 leading-snug', done && 'text-muted line-through')}>{t.link ? <Link to={t.link} className="font-semibold underline-offset-4 hover:underline">{t.title}</Link> : <span className="font-semibold">{t.title}</span>}</span>
            {t.status === 'skipped' ? <Badge>Skipped</Badge> : <span className="tnum shrink-0 text-sm text-muted">{t.minutes} min</span>}
          </li>
        )
      })}
    </ul>
  )
}
