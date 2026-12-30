import type { ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Line, LineChart, Pie, PieChart, ResponsiveContainer, XAxis, YAxis } from 'recharts'

/** Charts, tables, maps and processes of Writing Task 1. They look like exam material: every value can be read without a pointer. */
const PALETTE = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)', 'var(--s7)', 'var(--s8)']
const TICK = { fill: 'var(--muted)', fontSize: 13 }

function Frame({ title, note, children }: { title?: string; note?: string; children: ReactNode }) {
  return <figure className="m-0">{title && <figcaption className="mb-2 text-center font-semibold">{title}</figcaption>}{children}{note && <p className="mt-1 text-center text-sm text-muted">{note}</p>}</figure>
}
const Key = ({ names }: { names: string[] }) => <ul className="mb-2 flex flex-wrap justify-center gap-x-4 gap-y-1 text-sm">{names.map((n, i) => <li key={n} className="flex items-center gap-1.5"><span className="size-3 rounded-sm" style={{ background: PALETTE[i % 8] }} aria-hidden />{n}</li>)}</ul>

function Series({ v }: { v: any }) {
  const names: string[] = v.series
  const axes = <><CartesianGrid vertical={false} stroke="var(--grid)" /><XAxis dataKey={v.x} tick={TICK} stroke="var(--line-strong)" tickLine={false} interval={0} /><YAxis tick={TICK} stroke="var(--line-strong)" axisLine={false} tickLine={false} width={52} label={v.yLabel ? { value: v.yLabel, angle: -90, position: 'insideLeft', offset: 12, fill: 'var(--muted)', fontSize: 13, style: { textAnchor: 'middle' } } : undefined} /></>
  return (
    <Frame title={v.title} note={v.unit && !v.yLabel ? `Unit: ${v.unit}` : undefined}>
      {names.length > 1 && <Key names={names} />}
      <div className="overflow-x-auto"><div style={{ minWidth: `${Math.max(22, v.data.length * (v.type === 'line' ? 3 : 6.4))}rem` }}>
        <ResponsiveContainer width="100%" height={300}>
          {v.type === 'line'
            ? <LineChart data={v.data} margin={{ top: 14, right: 18, bottom: 0, left: 4 }}>{axes}{names.map((n, i) => <Line key={n} dataKey={n} type="linear" stroke={PALETTE[i % 8]} strokeWidth={2} dot={{ r: 3.5, fill: PALETTE[i % 8] }} isAnimationActive={false} />)}</LineChart>
            : <BarChart data={v.data} margin={{ top: 18, right: 8, bottom: 0, left: 4 }} barGap={2} barCategoryGap="18%">{axes}{names.map((n, i) => <Bar key={n} dataKey={n} fill={PALETTE[i % 8]} maxBarSize={34} radius={[4, 4, 0, 0]} isAnimationActive={false}><LabelList dataKey={n} position="top" fill="var(--muted)" fontSize={12} /></Bar>)}</BarChart>}
        </ResponsiveContainer>
      </div></div>
    </Frame>
  )
}
function Pies({ v }: { v: any }) {
  const names: string[] = [...new Set<string>(v.pies.flatMap((p: any) => p.data.map((d: any) => d.name)))]
  return (
    <Frame title={v.title}>
      <Key names={names} />
      <div className="flex flex-wrap justify-center gap-4">
        {v.pies.map((p: any) => (
          <div key={p.title} className="w-64 text-center">
            <PieChart width={256} height={216}>
              <Pie data={p.data} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={76} stroke="var(--surface)" strokeWidth={2} isAnimationActive={false} label={({ value, x, y, textAnchor }: any) => <text x={x} y={y} textAnchor={textAnchor} dominantBaseline="central" fill="var(--ink)" fontSize={13} fontWeight={600}>{value}{v.unit === '%' || !v.unit ? '%' : ''}</text>} labelLine={{ stroke: 'var(--line-strong)' }}>
                {p.data.map((d: any) => <Cell key={d.name} fill={PALETTE[names.indexOf(d.name) % 8]} />)}
              </Pie>
            </PieChart>
            <p className="font-semibold">{p.title}</p>
          </div>
        ))}
      </div>
    </Frame>
  )
}
function DataTable({ v }: { v: any }) {
  return (
    <Frame title={v.title} note={v.unit ? `Unit: ${v.unit}` : undefined}>
      <div className="overflow-x-auto"><table className="tnum mx-auto w-full max-w-2xl text-[0.95rem]">
        <thead><tr>{v.columns.map((c: string, i: number) => <th key={i} className={`border-b-2 border-line-strong px-3 py-2 font-semibold ${i ? 'text-right' : 'text-left'}`}>{c}</th>)}</tr></thead>
        <tbody>{v.rows.map((r: any[], i: number) => <tr key={i} className="border-b">{r.map((c, j) => <td key={j} className={`px-3 py-2 ${j ? 'text-right' : 'text-left font-medium whitespace-nowrap'}`}>{typeof c === 'number' ? c.toLocaleString('en-GB') : c}</td>)}</tr>)}</tbody>
      </table></div>
    </Frame>
  )
}

const FILL: Record<string, [string, string]> = {
  water: ['#cfe3f6', '#7fb0dc'], green: ['#d9ecd6', '#8dbf86'], field: ['#eef0cf', '#c3c884'], building: ['#e3e1e6', '#8f8b99'], road: ['#d5d8dc', '#d5d8dc'], path: ['#efe6d6', '#d9c9a8'], parking: ['#e2e6ec', '#a9b2be'], new: ['#fbe0cd', '#e39a63'], sand: ['#f6ebcf', '#dcc78f'],
}
/** Maps keep paper colours in dark mode, like a printed plan. */
export function PlanMap({ map }: { map: any }) {
  const items: any[] = map.items ?? []
  const width = Math.max(420, ...items.map((i) => Math.max((i.x ?? 0) + (i.w ?? 0), i.x2 ?? 0, ...(i.points ?? []).map((p: number[]) => p[0])) + 10))
  const height = Math.max(300, ...items.map((i) => Math.max((i.y ?? 0) + (i.h ?? 0), i.y2 ?? 0, ...(i.points ?? []).map((p: number[]) => p[1])) + 10))
  const text = (x: number, y: number, value: string, room = 90, size = 13) => {
    const words = value.split(' ')
    const lines: string[] = ['']
    for (const w of words) { const line = lines[lines.length - 1]; if (line && (line.length + w.length + 1) * size * 0.52 > room) lines.push(w); else lines[lines.length - 1] = line ? `${line} ${w}` : w }
    return <text x={x} y={y - ((lines.length - 1) * (size + 1)) / 2} textAnchor="middle" dominantBaseline="central" fontSize={size} fill="#1d2733">{lines.map((l, n) => <tspan key={n} x={x} dy={n ? size + 1 : 0}>{l}</tspan>)}</text>
  }
  return (
    <figure className="m-0 min-w-0">
      {map.title && <figcaption className="mb-1 text-center font-semibold">{map.title}</figcaption>}
      <svg viewBox={`0 0 ${width} ${height}`} className="block h-auto w-full rounded-lg border" style={{ background: '#fbfaf6' }} role="img" aria-label={`Map: ${map.title ?? ''}. ${items.map((i) => i.label ?? i.text).filter(Boolean).join(', ')}`}>
        {items.map((i, n) => {
          const [fill, stroke] = FILL[i.k] ?? FILL.building
          if (i.t === 'line' || i.t === 'path') {
            const points = i.points ?? [[i.x ?? i.x1, i.y ?? i.y1], [i.x2, i.y2]]
            return <g key={n}><polyline points={points.map((p: number[]) => p.join(',')).join(' ')} fill="none" stroke={fill} strokeWidth={i.w ?? (i.k === 'path' ? 6 : 14)} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={i.dash ? '7 6' : undefined} />{i.label && text((points[0][0] + points.at(-1)[0]) / 2, (points[0][1] + points.at(-1)[1]) / 2, i.label, 160)}</g>
          }
          if (i.t === 'tree') return <circle key={n} cx={i.x} cy={i.y} r={i.r ?? 7} fill="#9ccb95" stroke="#6da565" />
          if (i.t === 'mark') return <g key={n}><circle cx={i.x} cy={i.y} r={12} fill="#14406b" /><text x={i.x} y={i.y} textAnchor="middle" dominantBaseline="central" fontSize={13} fontWeight={700} fill="#fff">{i.label ?? i.text}</text></g>
          if (i.t === 'text') return <g key={n}>{text(i.x, i.y, i.label ?? i.text ?? '', i.w ?? 200, i.size ?? 13)}</g>
          if (i.t === 'circle') return <g key={n}><circle cx={i.x} cy={i.y} r={i.r} fill={fill} stroke={stroke} />{i.label && text(i.x, i.y, i.label, i.r * 1.8)}</g>
          return <g key={n}><rect x={i.x} y={i.y} width={i.w} height={i.h} rx={i.k === 'road' || i.k === 'path' ? 0 : 4} fill={fill} stroke={stroke} />{i.label && (i.w < 34 && i.h > 70 ? <g transform={`rotate(-90 ${i.x + i.w / 2} ${i.y + i.h / 2})`}>{text(i.x + i.w / 2, i.y + i.h / 2, i.label, i.h - 8)}</g> : text(i.x + i.w / 2, i.y + i.h / 2, i.label, i.w - 6))}</g>
        })}
        {map.north && <g transform={`translate(${width - 22} 24)`}><path d="M0 -14 L5 4 L0 0 L-5 4Z" fill="#1d2733" /><text y={15} textAnchor="middle" fontSize={11} fontWeight={700} fill="#1d2733">N</text></g>}
      </svg>
    </figure>
  )
}
function Process({ v }: { v: any }) {
  return (
    <Frame title={v.title}>
      <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {v.steps.map((s: any, i: number) => (
          <li key={i} className="relative rounded-lg border border-line-strong bg-surface p-3 text-[0.95rem]">
            <span className="mb-1 inline-grid size-6 place-items-center rounded-full bg-accent text-sm font-bold text-accent-ink">{i + 1}</span>
            <p className="font-semibold">{s.label}</p>{s.detail && <p className="text-sm text-muted">{s.detail}</p>}
          </li>
        ))}
      </ol>
      <p className="mt-2 text-center text-sm text-muted">{v.cyclical ? `The process is a cycle: stage ${v.steps.length} leads back to stage 1.` : `Read the ${v.steps.length} stages in the order of their numbers.`}</p>
    </Frame>
  )
}

export function VisualView({ visual }: { visual: any }): ReactNode {
  if (!visual) return null
  switch (visual.type) {
    case 'line': case 'bar': return <Series v={visual} />
    case 'pie': return <Pies v={visual} />
    case 'table': return <DataTable v={visual} />
    case 'map': return <Frame title={visual.title}><div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,24rem),1fr))] gap-4">{visual.maps.map((m: any, i: number) => <PlanMap key={i} map={m} />)}</div></Frame>
    case 'process': return <Process v={visual} />
    case 'mixed': return <div className="space-y-6">{visual.title && <p className="text-center font-semibold">{visual.title}</p>}{visual.visuals.map((x: any, i: number) => <VisualView key={i} visual={x} />)}</div>
    default: return null
  }
}
