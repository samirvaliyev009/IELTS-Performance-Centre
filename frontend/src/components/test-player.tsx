import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Flag, Highlighter, Pause, Play, RotateCcw, RotateCw, Trash2, Volume2, X } from 'lucide-react'
import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { toast } from 'sonner'
import { api, message } from '@/lib/api'
import { useAutosave, useDeadline, useStopwatch } from '@/lib/hooks'
import type { Attempt, Highlight, QuestionGroup, Section, TestQuestion } from '@/lib/types'
import { band, clock, cn, label, minutes, optionKey, optionText, percent } from '@/lib/utils'
import { RankList } from './charts'
import { useLookup } from './lookup'
import { Badge, Button, Card, Confirm, Dialog, Notice, SaveStatus, Segmented, Select, Tabs, Textarea } from './ui'
import { PlanMap } from './visuals'

/* --------------------------------------------------------------- questions */
interface Sheet { draft: Record<string, string>; set: (n: number, value: string) => void; flags: number[]; flag: (n: number) => void; done: boolean; byNumber: Map<number, TestQuestion> }
const SheetContext = createContext<Sheet>(null!)

function Mark({ q }: { q: TestQuestion | undefined }) {
  if (!q || q.is_correct === undefined) return null
  return q.is_correct ? <Check className="inline size-4 shrink-0 text-good" strokeWidth={3} aria-label="correct" /> : <X className="inline size-4 shrink-0 text-bad" strokeWidth={3} aria-label="wrong" />
}
const Num = ({ n }: { n: number }) => {
  const { flags, flag, done } = useContext(SheetContext)
  const on = flags.includes(n)
  if (done) return <span className="tnum font-semibold">{n}</span>
  return <button type="button" onClick={() => flag(n)} aria-pressed={on} title={on ? 'Remove the flag' : 'Flag for review'} aria-label={`Question ${n}${on ? ', flagged' : ''}: flag for review`} className={cn('tnum inline-flex min-w-8 items-center justify-center gap-0.5 rounded-md border px-1 text-sm font-semibold leading-6 hover:bg-sunken', on && 'border-warn bg-warn-soft')}>{n}{on && <Flag className="size-3" aria-hidden />}</button>
}
function Gap({ n, wide }: { n: number; wide?: boolean }) {
  const { draft, set, done, byNumber } = useContext(SheetContext)
  const q = byNumber.get(n)
  return (
    <span id={`q-${n}`} className="inline-flex scroll-mt-40 items-center gap-1.5 align-middle whitespace-nowrap">
      <Num n={n} />
      <input aria-label={`Answer ${n}`} value={(done ? q?.given : draft[n]) ?? ''} readOnly={done} maxLength={200} autoComplete="off" autoCorrect="off" autoCapitalize="none" spellCheck={false} onChange={(e) => set(n, e.target.value)}
        className={cn('h-9 rounded-md border border-line-strong bg-surface px-2 font-sans text-base text-ink focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-accent-text', wide ? 'w-64 max-w-full' : 'w-40', done && (q?.is_correct ? 'border-good' : 'border-bad'))} />
      <Mark q={q} />
    </span>
  )
}
/** Text with {12} or {} as places for an answer. */
const withGaps = (text: string, own?: number): ReactNode => text.split(/(\{\d*\})/).map((part, i) => { const m = /^\{(\d*)\}$/.exec(part); return m ? <Gap key={i} n={m[1] ? Number(m[1]) : own!} /> : <Fragment key={i}>{part}</Fragment> })

const FIXED: Record<string, string[]> = { true_false_not_given: ['TRUE', 'FALSE', 'NOT GIVEN'], yes_no_not_given: ['YES', 'NO', 'NOT GIVEN'] }

function Choices({ q, options, inline }: { q: TestQuestion; options: { value: string; text: string }[]; inline?: boolean }) {
  const { draft, set, done } = useContext(SheetContext)
  const value = (done ? q.given : draft[q.number]) ?? ''
  return (
    <div role="radiogroup" aria-label={`Question ${q.number}`} className={cn('mt-2', inline ? 'flex flex-wrap gap-2' : 'space-y-1')}>
      {options.map((o) => {
        const chosen = value === o.value
        const right = done && q.answers?.includes(o.value)
        return (
          <label key={o.value} className={cn('flex items-start gap-2.5 rounded-lg border border-transparent px-2.5 py-1.5', !done && 'cursor-pointer hover:bg-sunken', inline && 'border-line', chosen && !done && 'border-accent-text bg-accent-soft', right && 'border-good bg-good-soft', done && chosen && !right && 'border-bad bg-bad-soft')}>
            <input type="radio" name={`q${q.number}`} checked={chosen} disabled={done} onChange={() => set(q.number, o.value)} onClick={() => { if (chosen && !done) set(q.number, '') }} className="mt-1.5 size-4 accent-(--accent-text)" />
            <span>{!inline && o.text !== o.value && <strong className="mr-2">{o.value}</strong>}{o.text}</span>
          </label>
        )
      })}
    </div>
  )
}
function Pick({ q, options }: { q: TestQuestion; options: string[] }) {
  const { draft, set, done } = useContext(SheetContext)
  if (done) return <span className={cn('tnum inline-flex min-w-14 items-center justify-center gap-1 rounded-md border px-2 py-1 font-semibold', q.is_correct ? 'border-good' : 'border-bad')}>{q.given || '–'}<Mark q={q} /></span>
  return <Select aria-label={`Answer ${q.number}`} className="w-24 shrink-0" value={draft[q.number] ?? ''} onChange={(v) => set(q.number, v)} options={[{ value: '', label: '–' }, ...options.map((o) => ({ value: optionKey(o), label: optionText(o) ? o : optionKey(o) }))]} />
}

// outside of Group: a component created during rendering would be rebuilt at every tick of the clock and lose the focus
const Row = ({ q, children }: { q: TestQuestion; children: ReactNode }) => <li id={`q-${q.number}`} className="scroll-mt-40">{children}</li>
export function Group({ group, questions }: { group: QuestionGroup; questions: TestQuestion[] }) {
  const { done } = useContext(SheetContext)
  const first = questions[0]?.number
  const last = questions.at(-1)?.number
  const options = group.options?.length ? group.options : group.type === 'map_labelling' ? (group.map?.items ?? []).filter((i: any) => i.t === 'mark').map((i: any) => i.label) : []
  let body: ReactNode
  if (group.layout) {
    const gapped = group.layout.lines
    body = (
      <div className="rounded-lg border border-line-strong p-4">
        {group.layout.title && <p className="mb-2 text-center font-semibold">{group.layout.title}</p>}
        {gapped.length === 1 ? <p className="leading-[2.6]">{withGaps(gapped[0])}</p> : <ul className="space-y-2">{gapped.map((l, i) => l.startsWith('# ') ? <li key={i} className="pt-2 font-semibold">{l.slice(2)}</li> : <li key={i} className="leading-[2.4]">{withGaps(l)}</li>)}</ul>}
      </div>
    )
  } else if (group.type === 'multiple_choice') body = <ol className="space-y-5">{questions.map((q) => <Row key={q.id} q={q}><p className="flex gap-2.5"><Num n={q.number} /><span className="font-medium">{q.prompt}</span></p><Choices q={q} options={q.options.map((o) => ({ value: optionKey(o), text: optionText(o) }))} /></Row>)}</ol>
  else if (FIXED[group.type]) body = <ol className="space-y-5">{questions.map((q) => <Row key={q.id} q={q}><p className="flex gap-2.5"><Num n={q.number} /><span>{q.prompt}</span></p><Choices inline q={q} options={FIXED[group.type].map((v) => ({ value: v, text: v }))} /></Row>)}</ol>
  else if (options.length) {
    const texts = options.some((o: string) => optionText(o))
    body = (
      <div className="space-y-4">
        {group.map && <div className="mx-auto max-w-xl"><PlanMap map={group.map} /></div>}
        {texts && <ul className="rounded-lg border border-line-strong p-4">{options.map((o: string) => <li key={o} className="flex gap-3 py-0.5"><strong className="w-7 shrink-0">{optionKey(o)}</strong><span>{optionText(o)}</span></li>)}</ul>}
        <ol className="space-y-2">{questions.map((q) => <Row key={q.id} q={q}><div className="flex items-center gap-2.5"><Num n={q.number} /><span className="min-w-0 flex-1">{q.prompt}</span><Pick q={q} options={options} /></div></Row>)}</ol>
      </div>
    )
  } else body = <ol className="space-y-3">{questions.map((q) => <li key={q.id} className="leading-[2.4]">{q.prompt.includes('{}') ? withGaps(q.prompt, q.number) : <><span className="block leading-normal">{q.prompt}</span><Gap n={q.number} wide /></>}</li>)}</ol>
  return (
    <section className="space-y-3">
      <div><h3 className="tnum font-semibold">{first === last ? `Question ${first}` : `Questions ${first}–${last}`}</h3><p className="text-muted italic">{group.instruction}</p></div>
      {body}
      {done && <ul className="space-y-2 rounded-lg bg-sunken p-4 text-[0.95rem]">{questions.map((q) => <li key={q.id} className="flex gap-2"><Mark q={q} /><span><strong className="tnum">{q.number}</strong> <strong>{q.answers?.join(' / ')}</strong>{!q.is_correct && <span className="text-muted"> · your answer: {q.given || 'none'}</span>}{q.explanation && <span className="block text-muted">{q.explanation}</span>}</span></li>)}</ul>}
    </section>
  )
}
const Groups = ({ section, attempt }: { section: Section; attempt: Attempt }) => <div className="space-y-9">{section.groups.map((g) => <Group key={g.key} group={g} questions={attempt.questions.filter((q) => q.section === section.number && q.group_key === g.key)} />)}</div>

/* ----------------------------------------------------------------- passage */
interface Piece { start: number; end: number; row?: Highlight }
/** Reading passage with lasting highlights and notes. During an exam the dictionary is off, as in the real test. */
export function Passage({ attempt, section, exam }: { attempt: Attempt; section: Section; exam: boolean }) {
  const client = useQueryClient()
  const lookup = useLookup()
  const box = useRef<HTMLDivElement>(null)
  const key = ['highlights', attempt.test.id]
  const { data } = useQuery({ queryKey: key, queryFn: () => api.get<Highlight[]>(`/highlights?reading_test_id=${attempt.test.id}`) })
  const [bar, setBar] = useState<{ x: number; y: number; text: string; spots: { paragraph: number; start: number; end: number }[] } | null>(null)
  const [note, setNote] = useState<Highlight | null>(null)
  const mine = (data ?? []).filter((h) => h.section === section.number && (!exam || h.created_at >= attempt.started_at))

  useEffect(() => {
    const check = () => {
      const s = window.getSelection()
      if (!s || s.isCollapsed || !box.current || !s.anchorNode || !box.current.contains(s.anchorNode) || !box.current.contains(s.focusNode)) { setBar(null); return }
      const range = s.getRangeAt(0)
      const spots: { paragraph: number; start: number; end: number }[] = []
      for (const p of box.current.querySelectorAll<HTMLElement>('[data-paragraph]')) {
        if (!range.intersectsNode(p)) continue
        const measure = document.createRange()
        measure.selectNodeContents(p)
        const length = measure.toString().length
        let start = 0
        let end = length
        if (p.contains(range.startContainer)) { measure.setEnd(range.startContainer, range.startOffset); start = measure.toString().length }
        if (p.contains(range.endContainer)) { measure.selectNodeContents(p); measure.setEnd(range.endContainer, range.endOffset); end = measure.toString().length }
        const chosen = (p.textContent ?? '').slice(start, end)
        start += chosen.length - chosen.trimStart().length
        end -= chosen.length - chosen.trimEnd().length
        if (end > start) spots.push({ paragraph: Number(p.dataset.paragraph), start, end })
      }
      if (!spots.length) { setBar(null); return }
      const r = range.getBoundingClientRect()
      setBar({ x: Math.min(window.innerWidth - 150, Math.max(150, r.left + r.width / 2)), y: Math.min(window.innerHeight - 56, r.bottom + 8), text: s.toString().replace(/\s+/g, ' ').trim(), spots })
    }
    const settle = () => setTimeout(check, 10)
    const hide = () => setBar(null)
    document.addEventListener('pointerup', settle)
    document.addEventListener('keyup', settle)
    window.addEventListener('scroll', hide, true)
    return () => { document.removeEventListener('pointerup', settle); document.removeEventListener('keyup', settle); window.removeEventListener('scroll', hide, true) }
  }, [])
  const save = async (kind: 'highlight' | 'passage') => {
    const spots = bar?.spots ?? []
    setBar(null)
    window.getSelection()?.removeAllRanges()
    try {
      const rows = await Promise.all(spots.map((s) => api.post<Highlight>('/highlights', { reading_test_id: attempt.test.id, section: section.number, kind, note: '', ...s })))
      client.setQueryData<Highlight[]>(key, (old) => [...rows, ...(old ?? [])])
      if (kind === 'passage') { toast.success('Saved. You find it under “Saved passages” on the Reading page.'); void client.invalidateQueries({ queryKey: ['passages'] }) }
    } catch (e) { toast.error(message(e)) }
  }
  const remove = async (h: Highlight) => { setNote(null); try { await api.delete(`/highlights/${h.id}`); client.setQueryData<Highlight[]>(key, (old) => old?.filter((x) => x.id !== h.id)); void client.invalidateQueries({ queryKey: ['passages'] }) } catch (e) { toast.error(message(e)) } }
  const pieces = (text: string, paragraph: number): Piece[] => {
    const rows = mine.filter((h) => h.paragraph === paragraph).sort((a, b) => a.start - b.start)
    const out: Piece[] = []
    let at = 0
    for (const h of rows) { const start = Math.max(h.start, at); if (start >= h.end) continue; if (start > at) out.push({ start: at, end: start }); out.push({ start, end: h.end, row: h }); at = h.end }
    if (at < text.length) out.push({ start: at, end: text.length })
    return out
  }
  return (
    <article>
      <h2 className="font-serif text-2xl leading-snug font-semibold">{section.title}</h2>
      {section.subtitle && <p className="mt-1 font-serif text-lg text-muted italic">{section.subtitle}</p>}
      <div ref={box} className="prose-exam mt-4 space-y-4">
        {section.paragraphs?.map((p, i) => (
          <div key={i} className="flex gap-3">
            {p.label && <span className="w-5 shrink-0 font-sans font-semibold" aria-label={`Paragraph ${p.label}`}>{p.label}</span>}
            <div className="min-w-0">{p.heading && <h3 className="font-semibold">{p.heading}</h3>}
              <p data-paragraph={i} className="whitespace-pre-wrap">{pieces(p.text, i).map((x) => x.row ? <mark key={x.start} tabIndex={0} role="button" aria-label={`Highlight${x.row.note ? ` with note: ${x.row.note}` : ''}`} onClick={() => { if (window.getSelection()?.isCollapsed) setNote(x.row!) }} onKeyDown={(e) => { if (e.key === 'Enter') setNote(x.row!) }} className={cn('cursor-pointer rounded-sm bg-mark text-ink', x.row.note && 'underline decoration-ink decoration-dotted underline-offset-4')}>{p.text.slice(x.start, x.end)}</mark> : <Fragment key={x.start}>{p.text.slice(x.start, x.end)}</Fragment>)}</p>
            </div>
          </div>
        ))}
      </div>
      {bar && (
        <div onPointerDown={(e) => e.preventDefault()} style={{ left: bar.x, top: bar.y }} className="anim-rise fixed z-40 flex -translate-x-1/2 gap-1 rounded-lg bg-ink p-1 text-sm font-semibold text-bg shadow-lg">
          <button type="button" className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 hover:bg-bg/20" onClick={() => void save('highlight')}><Highlighter className="size-4" aria-hidden />Highlight</button>
          {!exam && bar.text.split(' ').length <= 5 && <button type="button" className="rounded-md px-2.5 py-1.5 hover:bg-bg/20" onClick={() => { const p = section.paragraphs![bar.spots[0].paragraph].text; const { start } = bar.spots[0]; const from = Math.max(p.lastIndexOf('. ', start), p.lastIndexOf('? ', start)) + 1; const stop = p.slice(start).search(/[.?!](\s|$)/); setBar(null); lookup(bar.text, 'reading', stop < 0 ? '' : p.slice(from, start + stop + 1).trim()) }}>Look up</button>}
          {!exam && <button type="button" className="rounded-md px-2.5 py-1.5 hover:bg-bg/20" onClick={() => void save('passage')}>Save passage</button>}
        </div>
      )}
      {note && <NoteDialog row={note} onClose={() => setNote(null)} onDelete={() => void remove(note)} onSaved={(h) => { client.setQueryData<Highlight[]>(key, (old) => old?.map((x) => (x.id === h.id ? { ...x, ...h } : x))); setNote(null) }} />}
    </article>
  )
}
export function NoteDialog({ row, onClose, onDelete, onSaved }: { row: Highlight; onClose: () => void; onDelete: () => void; onSaved: (h: Highlight) => void }) {
  const [text, setText] = useState(row.note)
  const save = async () => { try { onSaved(await api.patch<Highlight>(`/highlights/${row.id}`, { note: text })) } catch (e) { toast.error(message(e)) } }
  return (
    <Dialog open onClose={onClose} title={row.kind === 'passage' ? 'Saved passage' : 'Highlight'}>
      <blockquote className="mb-4 max-h-40 overflow-y-auto border-l-2 border-line-strong pl-3 font-serif text-muted">{row.text}</blockquote>
      <Textarea aria-label="Note" placeholder="Write a note" value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} />
      <div className="mt-4 flex justify-between"><Button variant="ghost" onClick={onDelete}><Trash2 aria-hidden />Remove</Button><Button onClick={() => void save()}>Save note</Button></div>
    </Dialog>
  )
}

/* ------------------------------------------------------------------- audio */
const source = (section: Section) => `/api/listening/audio/${section.audio}`

/** Practice and review: full control over the recording. */
function PracticeAudio({ section }: { section: Section }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [at, setAt] = useState(0)
  const [speed, setSpeed] = useState('1')
  const total = section.seconds ?? 0
  useEffect(() => { if (audio.current) audio.current.playbackRate = Number(speed) }, [speed, section.audio])
  const move = (by: number) => { const a = audio.current; if (a) a.currentTime = Math.max(0, Math.min(total, a.currentTime + by)) }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <audio key={section.audio} ref={audio} src={source(section)} preload="auto" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onTimeUpdate={(e) => setAt(e.currentTarget.currentTime)} onLoadedMetadata={() => { setAt(0); setPlaying(false) }} onError={() => toast.error('The recording could not be loaded.')} />
      <Button size="icon" aria-label={playing ? 'Pause' : 'Play'} onClick={() => { const a = audio.current!; if (a.paused) void a.play(); else a.pause() }}>{playing ? <Pause /> : <Play />}</Button>
      <Button size="iconSm" variant="ghost" aria-label="Back 10 seconds" title="Back 10 seconds" onClick={() => move(-10)}><RotateCcw /></Button>
      <Button size="iconSm" variant="ghost" aria-label="Forward 10 seconds" title="Forward 10 seconds" onClick={() => move(10)}><RotateCw /></Button>
      <input type="range" aria-label="Position in the recording" min={0} max={total} step={0.5} value={at} onChange={(e) => { const v = Number(e.target.value); setAt(v); if (audio.current) audio.current.currentTime = v }} className="h-2 min-w-32 flex-1 accent-(--accent-text)" />
      <span className="tnum text-sm text-muted">{clock(at)} / {clock(total)}</span>
      <Select aria-label="Speed" className="w-24" value={speed} onChange={setSpeed} options={['0.75', '0.9', '1', '1.15', '1.25'].map((v) => ({ value: v, label: `${v}×` }))} />
    </div>
  )
}

/** Exam: every recording plays once, without pause or replay. The position is stored, so a restart continues where it stopped. */
function ExamAudio({ sections, playback, onChange, onSection }: { sections: Section[]; playback: Record<string, any>; onChange: (value: Record<string, any>) => void; onSection: (number: number) => void }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [index, setIndex] = useState<number>(Math.min(playback.index ?? 0, sections.length))
  const [at, setAt] = useState<number>(playback.time ?? 0)
  const [state, setState] = useState<'ready' | 'playing' | 'gap' | 'blocked'>('ready')
  const [volume, setVolume] = useState(1)
  const start = useRef<number>(playback.time ?? 0)
  const last = useRef(0)
  const section = sections[index]
  const play = useCallback(() => { audio.current?.play().then(() => setState('playing')).catch(() => setState('blocked')) }, [])
  useEffect(() => { play() }, [index, play])
  useEffect(() => { if (audio.current) audio.current.volume = volume }, [volume, index])
  if (!section) return <p className="font-semibold">The recording is finished. Check your answers until the time is over.</p>
  return (
    <div className="flex flex-wrap items-center gap-3">
      <audio key={section.audio} ref={audio} src={source(section)} preload="auto"
        onLoadedMetadata={(e) => { if (start.current) e.currentTarget.currentTime = start.current; start.current = 0 }}
        onTimeUpdate={(e) => { const t = e.currentTarget.currentTime; setAt(t); if (Math.abs(t - last.current) > 3) { last.current = t; onChange({ index, time: Math.floor(t) }) } }}
        onPause={(e) => { if (!e.currentTarget.ended) setState('blocked') }}
        onEnded={() => { setState('gap'); onChange({ index: index + 1, time: 0 }); setTimeout(() => { setIndex(index + 1); setAt(0); last.current = 0; if (sections[index + 1]) onSection(sections[index + 1].number) }, 3000) }}
        onError={() => toast.error('The recording could not be loaded.')} />
      {state === 'blocked' ? <Button onClick={play}><Play aria-hidden />{at > 1 ? 'Continue the recording' : 'Start the recording'}</Button> : <span className="flex items-center gap-2 font-semibold"><Volume2 className="size-5" aria-hidden />{state === 'gap' ? 'Next section' : `Section ${section.number} is playing`}</span>}
      <span className="h-2 min-w-24 flex-1 overflow-hidden rounded-full bg-sunken" aria-hidden><span className="block h-full bg-accent" style={{ width: `${Math.min(100, (at / (section.seconds || 1)) * 100)}%` }} /></span>
      <label className="flex items-center gap-2 text-sm text-muted">Volume<input type="range" min={0.1} max={1} step={0.05} value={volume} onChange={(e) => setVolume(Number(e.target.value))} className="w-24 accent-(--accent-text)" /></label>
    </div>
  )
}

/* ------------------------------------------------------------------ runner */
export function TestRunner({ attempt, title, onFinished, submitLabel = 'Submit answers' }: { attempt: Attempt; title?: string; onFinished: (attempt: Attempt, automatic: boolean) => void; submitLabel?: string }) {
  const exam = attempt.mode === 'exam'
  const [draft, setDraft] = useState(attempt.draft)
  const [flags, setFlags] = useState(attempt.flags)
  const [current, setCurrent] = useState(attempt.sections[attempt.skill === 'listening' && exam ? Math.min(attempt.playback.index ?? 0, attempt.sections.length - 1) : 0].number)
  const [pane, setPane] = useState('text')
  const [busy, setBusy] = useState(false)
  const [seconds] = useStopwatch(!busy, attempt.time_spent_seconds)
  const latest = useRef<Record<string, any>>({})
  const time = useRef(0)
  time.current = Math.round(seconds)
  const autosave = useAutosave<Record<string, any>>((_, leaving) => api.patch(`/attempts/${attempt.id}`, { ...latest.current, time_spent_seconds: time.current }, leaving), 800)
  const push = (part: Record<string, any>) => { latest.current = { ...latest.current, ...part }; autosave.change(latest.current) }
  const set = (n: number, value: string) => setDraft((d) => { const next = { ...d, [n]: value }; push({ draft: next }); return next })
  const flag = (n: number) => setFlags((f) => { const next = f.includes(n) ? f.filter((x) => x !== n) : [...f, n]; push({ flags: next }); return next })
  const submitted = useRef(false)
  const submit = async (automatic = false) => {
    if (submitted.current) return
    submitted.current = true
    setBusy(true)
    autosave.discard()
    for (let tries = 0; ; tries++) {
      try { onFinished(await api.post<Attempt>(`/attempts/${attempt.id}/submit`, { draft, flags, time_spent_seconds: time.current, automatic }), automatic); return } catch (e) {
        if (tries >= 3) { toast.error(message(e)); submitted.current = false; setBusy(false); push({ draft }); return }
        await new Promise((r) => setTimeout(r, 1500))
      }
    }
  }
  const left = useDeadline(attempt.deadline, attempt.server_now, () => void submit(true))
  const byNumber = useMemo(() => new Map(attempt.questions.map((q) => [q.number, q])), [attempt])
  const section = attempt.sections.find((s) => s.number === current)!
  const filled = (n: number) => Boolean(draft[n]?.trim())
  const open = attempt.questions.filter((q) => !filled(q.number)).length
  const jump = (q: TestQuestion) => {
    setCurrent(q.section)
    setPane('questions')
    setTimeout(() => { const el = document.getElementById(`q-${q.number}`); el?.scrollIntoView({ block: 'center' }); el?.querySelector<HTMLElement>('input:not([type=radio]), input:checked, input, [role=combobox]')?.focus({ preventScroll: true }) }, 60)
  }
  const reading = attempt.skill === 'reading'
  const questions = <><div className="mb-6"><h2 className="text-xl font-semibold">{reading ? 'Questions' : `Section ${section.number}: ${section.title}`}</h2>{section.context && <p className="text-muted">{section.context}</p>}</div><Groups section={section} attempt={attempt} /></>
  return (
    <SheetContext value={{ draft, set, flags, flag, done: false, byNumber }}>
      <div className="sticky top-15 z-20 -mx-4 mb-5 border-b bg-bg px-4 pb-3 sm:-mx-6 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-3">
          <h1 className="min-w-0 truncate text-lg font-semibold">{title ?? attempt.test.title}</h1>
          <SaveStatus state={autosave.state} problem={autosave.problem} />
          <span role="timer" aria-label={left === null ? 'Time used' : 'Time left'} className={cn('tnum ml-auto text-xl font-semibold', left !== null && left < 300 && 'text-warn', left !== null && left < 60 && 'text-bad')}>{clock(left ?? seconds)}</span>
          <Confirm title="Submit your answers?" action={submitLabel} onConfirm={() => submit()} trigger={<Button busy={busy}>{submitLabel}</Button>}>{open > 0 ? `${open} of ${attempt.questions.length} questions have no answer. ` : 'All questions are answered. '}You cannot change your answers afterwards.</Confirm>
        </div>
        {!reading && <div className="mt-3 rounded-lg border bg-surface px-3 py-2">{exam ? <ExamAudio sections={attempt.sections} playback={attempt.playback} onChange={(playback) => push({ playback })} onSection={setCurrent} /> : <PracticeAudio section={section} />}</div>}
        <nav aria-label="Questions" className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
          {attempt.sections.map((s) => (
            <div key={s.number} className="flex flex-wrap items-center gap-1">
              {attempt.sections.length > 1 && <button type="button" onClick={() => setCurrent(s.number)} aria-current={s.number === current} className={cn('mr-1 rounded-md px-2 py-1 text-sm font-semibold', s.number === current ? 'bg-accent text-accent-ink' : 'text-muted hover:bg-sunken')}>{reading ? 'Part' : 'Section'} {s.number}</button>}
              {(s.number === current || attempt.sections.length === 1) && attempt.questions.filter((q) => q.section === s.number).map((q) => <button key={q.id} type="button" onClick={() => jump(q)} aria-label={`Go to question ${q.number}${filled(q.number) ? ', answered' : ''}${flags.includes(q.number) ? ', flagged' : ''}`} className={cn('tnum grid h-7 min-w-7 place-items-center rounded-md border text-sm hover:bg-sunken', filled(q.number) && 'border-accent bg-accent-soft font-semibold', flags.includes(q.number) && 'border-warn ring-1 ring-warn')}>{q.number}</button>)}
            </div>
          ))}
        </nav>
        {reading && <div className="mt-3 lg:hidden"><Segmented label="View" value={pane} onChange={setPane} options={[{ value: 'text', label: 'Passage' }, { value: 'questions', label: 'Questions' }]} /></div>}
      </div>
      {reading ? (
        <div className="grid gap-5 lg:h-[calc(100dvh-13.5rem)] lg:min-h-96 lg:grid-cols-2">
          <Card key={`p${current}`} tabIndex={0} aria-label="Passage" className={cn('min-w-0 lg:overflow-y-auto', pane !== 'text' && 'max-lg:hidden')}><Passage attempt={attempt} section={section} exam={exam} /></Card>
          <Card key={`q${current}`} tabIndex={0} aria-label="Questions" className={cn('min-w-0 lg:overflow-y-auto', pane !== 'questions' && 'max-lg:hidden')}>{questions}</Card>
        </div>
      ) : <Card className="mx-auto max-w-4xl">{questions}</Card>}
    </SheetContext>
  )
}

/* ------------------------------------------------------------------ result */
export function TestResult({ attempt, compact }: { attempt: Attempt; compact?: boolean }) {
  const reading = attempt.skill === 'reading'
  const byNumber = useMemo(() => new Map(attempt.questions.map((q) => [q.number, q])), [attempt])
  const types = [...(attempt.by_type ?? [])].sort((a, b) => a.accuracy - b.accuracy)
  const weak = types.filter((t) => t.accuracy < 0.6)
  const answered = attempt.questions.filter((q) => q.given?.trim()).length
  return (
    <SheetContext value={{ draft: {}, set: () => {}, flags: [], flag: () => {}, done: true, byNumber }}>
      <div className="space-y-5">
        {attempt.auto_submitted && <Notice>The time was over, so your answers were submitted automatically.</Notice>}
        <Card className="grid gap-8 md:grid-cols-[13rem_minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <h2 className="text-sm font-semibold text-muted">Raw score</h2>
            <p className="tnum text-5xl font-semibold tracking-tighter">{attempt.raw_score}<span className="text-2xl text-muted">/{attempt.total}</span></p>
            <p className="tnum mt-1 font-semibold">{percent((attempt.raw_score ?? 0) / (attempt.total || 1))} correct</p>
            {attempt.band !== null ? <p className="mt-2 text-lg">Estimated band <strong className="tnum">{band(attempt.band)}</strong></p> : <p className="mt-2 text-sm text-muted">A band needs a complete test with 40 questions. This section counts as accuracy only.</p>}
            <p className="mt-3 text-sm text-muted">{attempt.mode === 'exam' ? 'Exam mode' : 'Practice mode'}, {minutes(attempt.time_spent_seconds / 60)}. {answered < (attempt.total ?? 0) && `${(attempt.total ?? 0) - answered} without an answer.`}</p>
          </div>
          <div><h3 className="mb-3 font-semibold">Accuracy by question type</h3><RankList max={1} format={percent} items={types.map((t) => ({ key: t.type, label: label(t.type), value: t.accuracy, note: `${t.correct}/${t.answered}` }))} color={reading ? 'var(--s4)' : 'var(--s3)'} /></div>
          <div>{(attempt.by_section?.length ?? 0) > 1 && <><h3 className="mb-3 font-semibold">By section</h3><RankList max={1} format={percent} items={attempt.by_section!.map((s) => ({ key: String(s.section), label: `${s.section}. ${s.title}`, value: s.total ? s.correct / s.total : 0, note: `${s.correct}/${s.total}` }))} color={reading ? 'var(--s4)' : 'var(--s3)'} /></>}
            {weak.length > 0 && <p className="mt-4 text-[0.95rem]"><strong>Practise next:</strong> {weak.slice(0, 2).map((t) => label(t.type).toLowerCase()).join(' and ')}. Read the explanations below and find the sentence that gives each answer.</p>}</div>
        </Card>
        {!compact && (
          <Tabs items={attempt.sections.map((s) => ({ value: String(s.number), label: attempt.sections.length === 1 ? s.title : `${reading ? 'Part' : 'Section'} ${s.number}`, content: (
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <Card className="min-w-0 lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6.5rem)] lg:overflow-y-auto">
                {reading ? <Passage attempt={attempt} section={s} exam={false} /> : <><h2 className="mb-3 text-xl font-semibold">{s.title}</h2><PracticeAudio section={s} /><h3 className="mt-5 mb-2 font-semibold">Transcript</h3><div data-lookup="listening" className="prose-exam space-y-2">{s.transcript?.map(([who, text], i) => <p key={i}>{who && <strong className="mr-2 font-sans text-[0.9em]">{who}</strong>}{text}</p>)}</div></>}
              </Card>
              <Card className="min-w-0"><Groups section={s} attempt={attempt} /></Card>
            </div>) }))} />
        )}
      </div>
    </SheetContext>
  )
}
export const ModeBadge = ({ mode }: { mode: string }) => <Badge tone={mode === 'exam' ? 'accent' : 'neutral'}>{mode === 'exam' ? 'Exam' : 'Practice'}</Badge>
