import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronLeft, ChevronRight, Circle, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { COLORS } from '@/components/charts'
import { Badge, Button, Card, CardHead, Confirm, Dialog, Field, Input, Loaded, Notice, PageHead, Progress, Select, Textarea } from '@/components/ui'
import { api, message } from '@/lib/api'
import { usePageTitle } from '@/lib/hooks'
import type { PlanItem, Recommendation, Task } from '@/lib/types'
import { addDays, cn, label, longDate, minutes, plural, shortDate } from '@/lib/utils'

interface Overview { plan: { name: string; template: Record<string, PlanItem[]> } | null; default_template: Record<string, PlanItem[]>; today: string; exam_date: string | null; days_left: number | null; daily_study_minutes: number; overdue: Task[]; recommendations: Recommendation[] }
interface Week { start: string; days: { date: string; tasks: Task[] }[]; planned_minutes: number; completed_minutes: number }
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const AREAS = ['speaking', 'writing', 'listening', 'reading', 'vocabulary', 'grammar', 'mock', 'analytics', 'general']
const LINKS: Record<string, string> = { speaking: '/speaking', writing: '/writing', listening: '/listening', reading: '/reading', vocabulary: '/vocabulary/practice', grammar: '/grammar', mock: '/mock-exams', analytics: '/analytics', general: '' }
const areas = AREAS.map((a) => ({ value: a, label: label(a) }))

export function PlannerPage() {
  usePageTitle('Study planner')
  const client = useQueryClient()
  const overview = useQuery({ queryKey: ['planner', 'overview'], queryFn: () => api.get<Overview>('/planner') })
  const [day, setDay] = useState('')
  const start = day || overview.data?.today
  const week = useQuery({ queryKey: ['planner', 'week', start], queryFn: () => api.get<Week>(`/planner/week?start=${start}`), enabled: Boolean(start), placeholderData: (p) => p })
  const [editing, setEditing] = useState<Partial<Task> | null>(null)
  const [template, setTemplate] = useState(false)
  const reload = () => { void client.invalidateQueries({ queryKey: ['planner'] }); void client.invalidateQueries({ queryKey: ['dashboard'] }); void client.invalidateQueries({ queryKey: ['analytics'] }) }
  const move = useMutation({ mutationFn: (strategy: string) => api.post<{ moved: number }>('/planner/reschedule-overdue', { strategy }), onSuccess: (r) => { toast.success(`${plural(r.moved, 'task')} rescheduled.`); reload() }, onError: (e) => toast.error(message(e)) })
  const status = async (t: Task) => { try { await api.patch(`/planner/tasks/${t.id}`, { status: t.status === 'completed' ? 'pending' : 'completed' }); reload() } catch (e) { toast.error(message(e)) } }
  const add = async (r: Recommendation, date: string) => { try { await api.post('/planner/tasks', { title: r.title, skill: AREAS.includes(r.skill) ? r.skill : 'general', minutes: r.minutes, link: r.link, notes: r.reason, scheduled_date: date, source: 'recommendation' }); toast.success('Added to today’s tasks.'); reload() } catch (e) { toast.error(message(e)) } }
  return (
    <Loaded of={overview}>{(o) => (
      <>
        <PageHead title="Study planner" note={o.days_left !== null ? `${o.days_left === 0 ? 'Your exam is today' : `${plural(o.days_left, 'day')} until your exam`} on ${longDate(o.exam_date!)}` : <>No exam date set. <Link to="/settings#goals" className="font-semibold text-accent-text underline underline-offset-4">Set it in Settings</Link></>}>
          <Button variant="outline" onClick={() => setTemplate(true)}>{o.plan ? 'Edit weekly plan' : 'Create weekly plan'}</Button><Button onClick={() => setEditing({ scheduled_date: o.today })}><Plus aria-hidden />Add a task</Button>
        </PageHead>
        {!o.plan && <Notice tone="accent" className="mb-5" title="Start with a weekly plan"><p>The suggested plan fits {minutes(o.daily_study_minutes)} a day and ends each week with a mock exam and a review. You can change every entry.</p><Button size="sm" className="mt-2" onClick={() => setTemplate(true)}>Look at the suggested plan</Button></Notice>}
        {o.overdue.length > 0 && <Notice tone="warn" className="mb-5" title={`${plural(o.overdue.length, 'task')} not finished on time`}><p>{o.overdue.slice(0, 4).map((t) => t.title).join(', ')}{o.overdue.length > 4 && ' …'}</p><div className="mt-2 flex flex-wrap gap-2"><Button size="sm" busy={move.isPending && move.variables === 'spread'} onClick={() => move.mutate('spread')}>Spread over the next days</Button><Button size="sm" variant="outline" busy={move.isPending && move.variables === 'today'} onClick={() => move.mutate('today')}>Move all to today</Button></div></Notice>}
        <Loaded of={week}>{(w) => (
          <Card className="p-0">
            <div className="flex flex-wrap items-center gap-3 border-b px-5 py-3">
              <Button size="iconSm" variant="outline" aria-label="Previous week" onClick={() => setDay(addDays(w.start, -7))}><ChevronLeft /></Button><Button size="iconSm" variant="outline" aria-label="Next week" onClick={() => setDay(addDays(w.start, 7))}><ChevronRight /></Button>
              <h2 className="text-lg font-semibold">{shortDate(w.start)} – {shortDate(addDays(w.start, 6))}</h2>{(o.today < w.start || o.today > addDays(w.start, 6)) && <Button size="sm" variant="ghost" onClick={() => setDay('')}>This week</Button>}
              <div className="ml-auto w-56"><p className="tnum flex justify-between text-sm text-muted"><span>Completed</span><span>{minutes(w.completed_minutes)} of {minutes(w.planned_minutes)}</span></p><Progress className="mt-1" value={w.completed_minutes} max={w.planned_minutes || 1} label="Completed this week" tone="bg-good" /></div>
            </div>
            <ol className="grid divide-y xl:grid-cols-7 xl:divide-x xl:divide-y-0">{w.days.map((d, i) => (
              <li key={d.date} className={cn('group/day min-w-0 p-3 xl:min-h-64', d.date === o.today && 'bg-accent-soft/50')}>
                <p className="mb-2 flex items-center justify-between"><span className={cn('font-semibold', d.date === o.today && 'text-accent-text')}>{DAYS[i].slice(0, 3)} <span className="tnum font-normal text-muted">{shortDate(d.date)}</span></span><Button size="iconSm" variant="ghost" aria-label={`Add a task on ${DAYS[i]}`} onClick={() => setEditing({ scheduled_date: d.date })}><Plus /></Button></p>
                <ul className="space-y-1.5">{d.tasks.map((t) => (
                  <li key={t.id} className={cn('flex items-start gap-1.5 rounded-lg border bg-surface p-2', t.status !== 'pending' && 'opacity-70')}>
                    <button type="button" role="checkbox" aria-checked={t.status === 'completed'} aria-label={`${t.title}: completed`} onClick={() => void status(t)} className="-m-1 shrink-0 p-1">{t.status === 'completed' ? <span className="grid size-5 place-items-center rounded-full bg-good text-surface"><Check className="size-3.5" strokeWidth={3} /></span> : <Circle className="size-5 text-faint" />}</button>
                    <button type="button" onClick={() => setEditing(t)} className="min-w-0 flex-1 text-left leading-snug hover:underline"><span className={cn('text-[0.95rem] font-semibold break-words', t.status === 'completed' && 'line-through')}>{t.title}</span><span className="tnum flex items-center gap-1.5 text-[0.8125rem] text-muted"><span className="size-2 shrink-0 rounded-full" style={{ background: COLORS[t.skill] ?? 'var(--muted)' }} aria-hidden />{t.minutes} min{t.status === 'skipped' && ', skipped'}{t.original_date !== t.scheduled_date && ', moved'}</span></button>
                  </li>))}{!d.tasks.length && <li className="text-sm text-faint">Free</li>}</ul>
              </li>))}</ol>
          </Card>
        )}</Loaded>
        {o.recommendations.length > 0 && <Card className="mt-5"><CardHead title="Recommended tasks" note="From your weakest results" /><ul className="divide-y">{o.recommendations.map((r) => <li key={r.title} className="flex flex-wrap items-center gap-3 py-3"><span className="min-w-0 flex-1 basis-64"><Link to={r.link} className="font-semibold underline-offset-4 hover:underline">{r.title}</Link><span className="block text-[0.95rem] text-muted">{r.reason}</span></span><span className="tnum text-sm text-muted">{r.minutes} min</span><Button size="sm" variant="outline" onClick={() => void add(r, o.today)}>Add to today</Button></li>)}</ul></Card>}
        {editing && <TaskDialog key={editing.id ?? 'new'} task={editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); reload() }} />}
        {template && <TemplateDialog overview={o} onClose={() => setTemplate(false)} onDone={() => { setTemplate(false); reload(); toast.success('Your weekly plan is saved.') }} />}
      </>
    )}</Loaded>
  )
}

function TaskDialog({ task, onClose, onDone }: { task: Partial<Task>; onClose: () => void; onDone: () => void }) {
  const [v, setV] = useState({ title: task.title ?? '', notes: task.notes ?? '', skill: task.skill ?? 'speaking', minutes: String(task.minutes ?? 30), scheduled_date: task.scheduled_date ?? '' })
  const body = { ...v, minutes: Number(v.minutes) }
  const save = useMutation({ mutationFn: () => task.id ? api.patch(`/planner/tasks/${task.id}`, body) : api.post('/planner/tasks', { ...body, link: LINKS[v.skill], source: 'personal' }), onSuccess: onDone })
  const act = async (run: () => Promise<unknown>) => { try { await run(); onDone() } catch (e) { toast.error(message(e)) } }
  return (
    <Dialog open onClose={onClose} title={task.id ? 'Edit task' : 'Add a task'} description={task.original_date && task.original_date !== task.scheduled_date ? `First planned for ${longDate(task.original_date)}` : undefined}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <Field label="Task">{(i) => <Input id={i} required maxLength={300} autoFocus value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} />}</Field>
        <div className="grid gap-4 sm:grid-cols-3"><Field label="Area">{(i) => <Select id={i} value={v.skill} onChange={(skill) => setV({ ...v, skill })} options={areas} />}</Field><Field label="Date">{(i) => <Input id={i} type="date" required value={v.scheduled_date} onChange={(e) => setV({ ...v, scheduled_date: e.target.value })} />}</Field><Field label="Minutes">{(i) => <Input id={i} type="number" required min={5} max={480} step={5} value={v.minutes} onChange={(e) => setV({ ...v, minutes: e.target.value })} />}</Field></div>
        <Field label="Notes">{(i) => <Textarea id={i} className="min-h-16" maxLength={4000} value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} />}</Field>
        {save.error && <Notice tone="bad">{message(save.error)}</Notice>}
        <div className="flex flex-wrap gap-2">
          {task.id && <><Confirm danger title="Delete this task?" action="Delete task" onConfirm={() => act(() => api.delete(`/planner/tasks/${task.id}`))} trigger={<Button variant="ghost">Delete</Button>}>It moves to the recycle bin in Settings.</Confirm><Button variant="ghost" onClick={() => void act(() => api.patch(`/planner/tasks/${task.id}`, { status: task.status === 'skipped' ? 'pending' : 'skipped' }))}>{task.status === 'skipped' ? 'Plan again' : 'Skip'}</Button>{task.link && <Link to={task.link} className="self-center font-semibold text-accent-text underline underline-offset-4">Open exercise</Link>}</>}
          <span className="ml-auto flex gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" busy={save.isPending}>{task.id ? 'Save' : 'Add task'}</Button></span>
        </div>
      </form>
    </Dialog>
  )
}

function TemplateDialog({ overview, onClose, onDone }: { overview: Overview; onClose: () => void; onDone: () => void }) {
  const [plan, setPlan] = useState<Record<string, PlanItem[]>>(() => structuredClone(overview.plan?.template ?? overview.default_template))
  const save = useMutation({ mutationFn: () => api.put('/planner/plan', { name: overview.plan?.name ?? 'My weekly plan', template: Object.fromEntries(DAYS.map((_, i) => [i, plan[i] ?? []])) }), onSuccess: onDone })
  const change = (day: number, index: number, value: Partial<PlanItem> | null) => setPlan((p) => ({ ...p, [day]: value === null ? p[day].filter((_, i) => i !== index) : p[day].map((x, i) => (i === index ? { ...x, ...value } : x)) }))
  const total = Object.values(plan).flat().reduce((sum, i) => sum + (Number(i.minutes) || 0), 0)
  return (
    <Dialog open wide onClose={onClose} title="Weekly plan" description="Tasks are created for the next two weeks. Finished tasks and your own tasks are not changed.">
      <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        <div className="space-y-5">{DAYS.map((name, d) => (
          <fieldset key={name}><legend className="mb-1.5 flex w-full items-center justify-between font-semibold">{name}<span className="tnum text-sm font-normal text-muted">{minutes((plan[d] ?? []).reduce((s, i) => s + (Number(i.minutes) || 0), 0))}</span></legend>
            <div className="space-y-2">{(plan[d] ?? []).map((item, i) => (
              <div key={i} className="grid grid-cols-[minmax(0,1fr)_5rem_auto] gap-2 sm:grid-cols-[minmax(0,1fr)_9rem_5rem_auto]">
                <Input aria-label={`${name}: task`} required maxLength={300} value={item.title} onChange={(e) => change(d, i, { title: e.target.value })} className="max-sm:col-span-3" />
                <Select aria-label={`${name}: area`} value={item.skill} onChange={(skill) => change(d, i, { skill, link: LINKS[skill] })} options={areas} />
                <Input aria-label={`${name}: minutes`} type="number" required min={5} max={480} step={5} value={item.minutes || ''} onChange={(e) => change(d, i, { minutes: Number(e.target.value) })} />
                <Button variant="ghost" size="icon" aria-label={`Remove “${item.title}”`} onClick={() => change(d, i, null)}><Trash2 /></Button>
              </div>))}
              <Button variant="ghost" size="sm" onClick={() => setPlan((p) => ({ ...p, [d]: [...(p[d] ?? []), { title: '', skill: 'speaking', minutes: 30, link: '/speaking' }] }))}><Plus aria-hidden />Add</Button></div>
          </fieldset>))}</div>
        {save.error && <Notice tone="bad" className="mt-4">{message(save.error)}</Notice>}
        <div className="sticky -bottom-6 -mx-6 mt-5 -mb-6 flex flex-wrap items-center gap-2 border-t bg-raised px-6 py-4"><Badge>{minutes(total)} per week</Badge>{overview.plan && <Button variant="ghost" size="sm" onClick={() => setPlan(structuredClone(overview.default_template))}>Use the suggested plan</Button>}<span className="ml-auto flex gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" busy={save.isPending}>Save plan</Button></span></div>
      </form>
    </Dialog>
  )
}
