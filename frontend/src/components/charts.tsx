import { Table2 } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Report } from '@/lib/types'
import { cn, isoDay, label, longDate, shortDate, SKILLS, toDate } from '@/lib/utils'
import { Button } from './ui'

export interface Series { key: string; label: string; color: string; strong?: boolean }
type Row = Record<string, any>

/** A colour belongs to a skill everywhere in the application and never to a rank. */
export const COLORS: Record<string, string> = { overall: 'var(--ink)', speaking: 'var(--s1)', writing: 'var(--s2)', listening: 'var(--s3)', reading: 'var(--s4)', vocabulary: 'var(--s5)', grammar: 'var(--s7)', mock: 'var(--s8)' }
export const BAND_SERIES: Series[] = [{ key: 'overall', label: 'Overall', color: COLORS.overall, strong: true }, ...SKILLS.map((s) => ({ key: s, label: label(s), color: COLORS[s] }))]
export const SPEAKING_CRITERIA: Series[] = [['fluency_coherence', '--s1'], ['lexical_resource', '--s2'], ['grammatical_range', '--s3'], ['pronunciation', '--s4']].map(([key, c]) => ({ key, label: label(key), color: `var(${c})` }))
export const WRITING_CRITERIA: Series[] = [['task_achievement', '--s1'], ['coherence_cohesion', '--s2'], ['lexical_resource', '--s3'], ['grammatical_range', '--s4']].map(([key, c]) => ({ key, label: key === 'task_achievement' ? 'Task Achievement / Response' : label(key), color: `var(${c})` }))

const AXIS = { stroke: 'var(--line-strong)', tick: { fill: 'var(--muted)', fontSize: 12.5 }, tickLine: false } as const
const show = (value: unknown, digits: number) => (typeof value === 'number' ? value.toLocaleString('en-GB', { maximumFractionDigits: digits, minimumFractionDigits: digits === 1 && !Number.isInteger(value * 10) ? 1 : 0 }) : '–')

export function Legend({ series }: { series: Series[] }) {
  if (series.length < 2) return null
  return <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">{series.map((s) => <li key={s.key} className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: s.color, height: s.strong ? 3 : 2 }} aria-hidden />{s.label}</li>)}</ul>
}

/** Title, optional table view of the same numbers, and an honest empty state. */
export function ChartFrame({ title, note, empty, rows, columns, children, className, legend }: {
  title: string; note?: ReactNode; empty?: string | false; rows: Row[]; columns: { key: string; label: string; digits?: number; format?: (value: any, row: Row) => string }[]; children: ReactNode; className?: string; legend?: Series[]
}) {
  const [table, setTable] = useState(false)
  return (
    <figure className={cn('m-0 flex min-w-0 flex-col rounded-card border bg-surface p-5', className)}>
      <figcaption className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0"><h3 className="text-[1.05rem] leading-snug font-semibold">{title}</h3>{note && <p className="text-sm text-muted">{note}</p>}</div>
        {!empty && <Button variant="ghost" size="sm" className="-my-1 -mr-2" aria-pressed={table} onClick={() => setTable(!table)}><Table2 aria-hidden />{table ? 'Chart' : 'Table'}</Button>}
      </figcaption>
      {empty ? <p className="flex min-h-40 flex-1 items-center rounded-lg bg-sunken px-5 text-muted">{empty}</p>
        : table ? (
          <div className="max-h-72 overflow-auto">
            <table className="tnum w-full text-sm">
              <thead className="sticky top-0 bg-surface text-left text-muted"><tr>{columns.map((c, i) => <th key={c.key} className={cn('border-b py-1.5 pr-3 font-semibold', i > 0 && 'text-right')}>{c.label}</th>)}</tr></thead>
              <tbody>{[...rows].reverse().map((r, i) => <tr key={i}>{columns.map((c, j) => <td key={c.key} className={cn('border-b py-1.5 pr-3', j > 0 && 'text-right')}>{c.format ? c.format(r[c.key], r) : c.key === 'date' ? longDate(r.date) : show(r[c.key], c.digits ?? 1)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        ) : <>{legend && <Legend series={legend} />}<div className="min-w-0 flex-1">{children}</div></>}
    </figure>
  )
}

function Tip({ active, payload, title, series, digits, unit }: { active?: boolean; payload?: readonly any[]; title: (row: Row) => string; series: Series[]; digits: number; unit: string }) {
  const row: Row | undefined = payload?.[0]?.payload
  if (!active || !row) return null
  const lines = series.filter((s) => typeof row[s.key] === 'number')
  if (!lines.length) return null
  return (
    <div className="rounded-lg border bg-raised px-3 py-2 text-sm shadow-lg">
      <p className="mb-1 font-semibold">{title(row)}</p>
      {lines.map((s) => <p key={s.key} className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: s.color }} aria-hidden /><span className="text-muted">{s.label}</span><span className="tnum ml-auto pl-4 font-semibold">{show(row[s.key], digits)}{unit}</span></p>)}
    </div>
  )
}

const withTime = (data: Row[]) => {
  const seen = new Map<number, number>()
  return data.map((r) => { const t = toDate(r.date).getTime(); const n = seen.get(t) ?? 0; seen.set(t, n + 1); return { ...r, t: t + n * 3_600_000 } }) // several results on one day stay visible
}
const timeAxis = (data: Row[]) => {
  const first = data[0]?.t ?? 0
  const last = data.at(-1)?.t ?? 0
  const day = 86_400_000
  return last - first < day ? { domain: [first - day, last + day] as [number, number], ticks: [first] } : { domain: ['dataMin', 'dataMax'] as [string, string] }
}

/** Results over time. One value axis; days without results are bridged, not filled with zeros. */
/** Several results of one day become one point: their average. */
function perDay(data: Row[], series: Series[]): Row[] {
  const days = new Map<string, Row[]>()
  for (const row of data) days.set(row.date, [...(days.get(row.date) ?? []), row])
  return [...days.values()].map((rows) => rows.length === 1 ? rows[0] : {
    ...rows[0], results: rows.length, ...Object.fromEntries(series.map((s) => { const v = rows.map((r) => r[s.key]).filter((x) => typeof x === 'number'); return [s.key, v.length ? v.reduce((a, b) => a + b, 0) / v.length : null] })),
  })
}
export const BAND_AXIS = 'band'
/** Whole bands from just below the lowest result up to 9, so that grid lines are evenly spaced. */
const bandTicks = (data: Row[], series: Series[]) => {
  const values = data.flatMap((r) => series.map((s) => r[s.key])).filter((v): v is number => typeof v === 'number')
  const low = Math.max(0, Math.min(6, Math.floor(Math.min(9, ...values) - 0.5)))
  return Array.from({ length: 10 - low }, (_, i) => low + i)
}
export function TimeLines({ data, series, domain, digits = 1, unit = '', target, height = 250, title }: { data: Row[]; series: Series[]; domain?: typeof BAND_AXIS | [number, number | 'auto']; digits?: number; unit?: string; target?: { value: number; label: string }; height?: number; title?: (row: Row) => string }) {
  const rows = useMemo(() => withTime(perDay(data, series)), [data, series])
  const dots = rows.length <= 25
  const ticks = domain === BAND_AXIS ? bandTicks(rows, series) : domain?.[1] === 100 ? [0, 25, 50, 75, 100] : undefined
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: -14 }}>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="t" type="number" scale="time" {...timeAxis(rows)} tickFormatter={(t) => shortDate(isoDay(new Date(t)))} minTickGap={36} {...AXIS} />
        <YAxis domain={ticks ? [ticks[0], ticks[ticks.length - 1]] : (domain as [number, number] | undefined) ?? ['auto', 'auto']} ticks={ticks} interval={0} width={unit.trim() ? 58 : 48} allowDecimals={digits > 0} {...AXIS} axisLine={false} unit={unit.trim()} />
        <Tooltip cursor={{ stroke: 'var(--line-strong)' }} isAnimationActive={false} content={(p: any) => <Tip active={p.active} payload={p.payload} title={(r) => (r.results ? `${longDate(r.date)} · average of ${r.results} results` : title ? title(r) : longDate(r.date))} series={series} digits={digits} unit={unit} />} />
        {target && <ReferenceLine y={target.value} stroke="var(--muted)" strokeDasharray="5 4" strokeWidth={1.5} label={{ value: target.label, position: 'insideTopLeft', fill: 'var(--muted)', fontSize: 12.5 }} />}
        {series.map((s) => <Line key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={s.strong ? 3 : 2} connectNulls isAnimationActive={false} dot={dots ? { r: rows.length === 1 ? 5 : s.strong ? 4 : 3.5, fill: s.color, stroke: 'var(--surface)', strokeWidth: 1.5 } : false} activeDot={{ r: 5, stroke: 'var(--surface)', strokeWidth: 2 }} />)}
      </LineChart>
    </ResponsiveContainer>
  )
}

export function Growth({ data, series, unit = '', height = 250 }: { data: Row[]; series: Series[]; unit?: string; height?: number }) {
  const rows = useMemo(() => { const first = data.findIndex((r) => series.some((s) => r[s.key] > 0)); return withTime(data.slice(Math.max(0, first))) }, [data, series])
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: -14 }}>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="t" type="number" scale="time" {...timeAxis(rows)} tickFormatter={(t) => shortDate(isoDay(new Date(t)))} minTickGap={36} {...AXIS} />
        <YAxis width={48} allowDecimals={false} {...AXIS} axisLine={false} />
        <Tooltip cursor={{ stroke: 'var(--line-strong)' }} isAnimationActive={false} content={(p: any) => <Tip active={p.active} payload={p.payload} title={(r) => longDate(r.date)} series={series} digits={0} unit={unit} />} />
        {series.map((s) => <Area key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={2} fill={s.color} fillOpacity={0.1} isAnimationActive={false} dot={rows.length <= 12 ? { r: 3.5, fill: s.color, fillOpacity: 1, stroke: 'var(--surface)' } : false} />)}
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function Bars({ data, series, unit = '', digits = 0, height = 250, target }: { data: Row[]; series: Series; unit?: string; digits?: number; height?: number; target?: { value: number; label: string } }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -14 }} barCategoryGap="22%">
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="label" minTickGap={14} {...AXIS} />
        <YAxis width={48} allowDecimals={false} {...AXIS} axisLine={false} />
        <Tooltip cursor={{ fill: 'var(--sunken)' }} isAnimationActive={false} content={(p: any) => <Tip active={p.active} payload={p.payload} title={(r) => r.full ?? r.label} series={[series]} digits={digits} unit={unit} />} />
        {target && <ReferenceLine y={target.value} stroke="var(--muted)" strokeDasharray="5 4" strokeWidth={1.5} label={{ value: target.label, position: 'insideTopLeft', fill: 'var(--muted)', fontSize: 12.5 }} />}
        <Bar dataKey={series.key} name={series.label} fill={series.color} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

/** Up to three weeks are shown day by day, longer periods as weeks starting on Monday. */
export function grouped(data: Row[], key: string): Row[] {
  if (data.length <= 21) return data.map((r) => ({ ...r, label: data.length <= 8 ? toDate(r.date).toLocaleDateString('en-GB', { weekday: 'short' }) : shortDate(r.date), full: longDate(r.date) }))
  const weeks = new Map<string, Row>()
  for (const r of data) {
    const d = toDate(r.date)
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
    const monday = isoDay(d)
    const week = weeks.get(monday) ?? { date: monday, label: shortDate(monday), full: `Week of ${longDate(monday)}`, [key]: 0 }
    week[key] += r[key]
    weeks.set(monday, week)
  }
  return [...weeks.values()]
}

/** Ranked values with their own scale, readable without colour. */
export function RankList({ items, format, max, color = 'var(--s1)' }: { items: { key: string; label: ReactNode; value: number; note?: ReactNode; color?: string }[]; format: (value: number) => string; max?: number; color?: string }) {
  const top = max ?? Math.max(1, ...items.map((i) => i.value))
  return (
    <ul className="space-y-3">
      {items.map((i) => (
        <li key={i.key}>
          <div className="flex items-baseline justify-between gap-3 text-[0.95rem]"><span className="min-w-0">{i.label}</span><span className="tnum shrink-0 font-semibold">{format(i.value)}{i.note && <span className="ml-2 font-normal text-muted">{i.note}</span>}</span></div>
          <div className="mt-1 h-2 rounded-r bg-sunken"><div className="h-2 rounded-r" style={{ width: `${Math.max(i.value > 0 ? 1.5 : 0, (i.value / top) * 100)}%`, background: i.color ?? color }} /></div>
        </li>
      ))}
    </ul>
  )
}

export function BandChart({ bands, target, height, className }: { bands: Report['bands']; target: number; height?: number; className?: string }) {
  const used = BAND_SERIES.filter((s) => bands.some((b) => b[s.key as 'overall'] !== null))
  // half-band steps would hide lines behind each other, so the chart shows the unrounded estimates; overall is drawn last, on top
  const lines = used.map((s) => ({ ...s, key: `${s.key}_raw` })).reverse()
  return (
    <ChartFrame title="Estimated bands over time" note="Practice estimates before rounding to half bands" className={className} rows={bands} legend={used} empty={!bands.length && 'Your band history starts with the first assessed answer or completed test.'}
      columns={[{ key: 'date', label: 'Date' }, ...BAND_SERIES.map((s) => ({ key: s.key, label: s.label, digits: 1 }))]}>
      <TimeLines data={bands} series={lines} domain={BAND_AXIS} target={{ value: target, label: `Target ${target.toFixed(1)}` }} height={height ?? 290} />
    </ChartFrame>
  )
}
