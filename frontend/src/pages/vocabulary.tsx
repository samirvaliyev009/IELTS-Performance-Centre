import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Volume2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { EMPTY_WORD, useLookup, WordForm } from '@/components/lookup'
import { Badge, Button, Card, Confirm, Dialog, Empty, Field, Input, LinkButton, Loaded, PageHead, Pager, Progress, Segmented, Select, type Tone } from '@/components/ui'
import { api, message, query } from '@/lib/api'
import { speak } from '@/lib/audio'
import { useDebounced, usePageTitle, useRefreshProgress } from '@/lib/hooks'
import type { PracticeCard, VocabularyCounts, VocabularySummary, Word } from '@/lib/types'
import { cn, label, longDate, plural } from '@/lib/utils'

const STATUS: Record<Word['status'], { label: string; tone: Tone; color: string }> = { new: { label: 'New', tone: 'neutral', color: 'var(--faint)' }, learning: { label: 'Learning', tone: 'warn', color: 'var(--s2)' }, reviewing: { label: 'Reviewing', tone: 'accent', color: 'var(--s1)' }, mastered: { label: 'Mastered', tone: 'good', color: 'var(--s3)' } }
const STATUSES = Object.keys(STATUS) as Word['status'][]
const say = (word: string) => { if (!speak(word)) toast.error('No English voice is installed on this computer.') }
export const useVocabularySummary = () => useQuery({ queryKey: ['vocabulary', 'summary'], queryFn: () => api.get<VocabularySummary>('/vocabulary/summary') })

export function VocabularyPage() {
  usePageTitle('Vocabulary')
  const lookup = useLookup()
  const client = useQueryClient()
  const summary = useVocabularySummary()
  const [term, setTerm] = useState('')
  const [q, setQ] = useState('')
  const [filters, setFilters] = useState({ status: '', topic: '', cefr: '', list: '', sort: 'newest' })
  const [offset, setOffset] = useState(0)
  const [adding, setAdding] = useState(false)
  const [open, setOpen] = useState<Word | null>(null)
  const search = useDebounced(q)
  useEffect(() => setOffset(0), [search, filters])
  const words = useQuery({ queryKey: ['vocabulary', 'list', search, filters, offset], queryFn: () => api.get<{ total: number; items: Word[] }>(`/vocabulary${query({ q: search, status: filters.status, topic: filters.topic, cefr: filters.cefr, ielts: filters.list === 'ielts' ? 'true' : undefined, due: filters.list === 'due' ? 'true' : undefined, sort: filters.sort, offset, limit: 20 })}`), placeholderData: (p) => p })
  const set = (key: keyof typeof filters) => (value: string) => setFilters({ ...filters, [key]: value })
  const reload = () => { void client.invalidateQueries({ queryKey: ['vocabulary'] }); void client.invalidateQueries({ queryKey: ['dashboard'] }) }
  return (
    <>
      <PageHead title="Vocabulary" note="Words with IPA, level, Azerbaijani translation and collocations, repeated at growing intervals."><Button variant="outline" onClick={() => setAdding(true)}><Plus aria-hidden />Add a word</Button><LinkButton to="/vocabulary/practice">Practise today’s words</LinkButton></PageHead>
      <Loaded of={summary}>{(s) => (
        <div className="mb-8 grid gap-5 lg:grid-cols-2">
          <Card>
            <h2 className="mb-3 font-semibold">Today</h2>
            {[['New words', s.new_today, s.daily_new_words], ['Reviews', s.reviewed_today, Math.min(s.daily_review_words, s.reviewed_today + s.due)]].map(([name, done, target]) => (
              <div key={name as string} className="mb-3 last:mb-0"><p className="flex justify-between"><span>{name}</span><span className="tnum text-muted">{(target as number) === 0 ? 'nothing due' : `${done} of ${target}`}</span></p>{(target as number) > 0 && <Progress className="mt-1" value={done as number} max={target as number} label={name as string} tone={(done as number) >= (target as number) ? 'bg-good' : undefined} />}</div>
            ))}
            <p className="mt-3 text-sm text-muted">Daily targets and intervals can be changed in <Link to="/settings#vocabulary" className="font-semibold text-accent-text underline underline-offset-4">Settings</Link>.</p>
          </Card>
          <Card>
            <h2 className="mb-3 font-semibold">{plural(s.total, 'word')} in your list</h2>
            <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" role="img" aria-label={STATUSES.map((k) => `${STATUS[k].label}: ${s.statuses[k]}`).join(', ')}>{STATUSES.map((k) => s.statuses[k] > 0 && <span key={k} style={{ flexGrow: s.statuses[k], background: STATUS[k].color }} />)}</div>
            <ul className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">{STATUSES.map((k) => <li key={k}><button type="button" onClick={() => setFilters({ ...filters, status: filters.status === k ? '' : k })} className="flex items-center gap-2 hover:underline"><span className="size-2.5 rounded-full" style={{ background: STATUS[k].color }} aria-hidden />{STATUS[k].label}<strong className="tnum">{s.statuses[k]}</strong></button></li>)}</ul>
          </Card>
        </div>
      )}</Loaded>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (term.trim()) lookup(term) }}><Field label="Dictionary">{(i) => <Input id={i} className="w-48" placeholder="Look up any word" value={term} onChange={(e) => setTerm(e.target.value)} />}</Field><Button type="submit" variant="outline">Look up</Button></form>
        <Field label="Search my list" className="ml-auto">{(i) => <Input id={i} className="w-48" value={q} onChange={(e) => setQ(e.target.value)} />}</Field>
        <Select aria-label="List" className="w-48" value={filters.list} onChange={set('list')} options={[{ value: '', label: 'All words' }, { value: 'ielts', label: 'Speaking and Writing' }, { value: 'due', label: 'Due today' }]} />
        <Select aria-label="Status" className="w-36" value={filters.status} onChange={set('status')} options={[{ value: '', label: 'Any status' }, ...STATUSES.map((k) => ({ value: k, label: STATUS[k].label }))]} />
        <Select aria-label="Topic" className="w-44" value={filters.topic} onChange={set('topic')} options={[{ value: '', label: 'All topics' }, ...(summary.data?.topics ?? []).map((t) => ({ value: t.topic, label: `${t.topic} (${t.count})` }))]} />
        <Select aria-label="Level" className="w-32" value={filters.cefr} onChange={set('cefr')} options={[{ value: '', label: 'All levels' }, ...['A1', 'A2', 'B1', 'B2', 'C1', 'C2'].map((v) => ({ value: v, label: v }))]} />
        <Select aria-label="Order" className="w-36" value={filters.sort} onChange={set('sort')} options={[{ value: 'newest', label: 'Newest first' }, { value: 'alphabetical', label: 'A to Z' }, { value: 'due', label: 'Next review' }]} />
      </div>
      <Loaded of={words}>{(d) => d.total === 0 ? <Empty title="No words found" action={<Button onClick={() => setAdding(true)}>Add a word</Button>}>{q || filters.status || filters.topic || filters.cefr || filters.list ? 'Change the filters or the search.' : 'Select a word in any text of the application, or add one here.'}</Empty> : (
        <><ul className="divide-y rounded-card border bg-surface">{d.items.map((w) => (
          <li key={w.id}><button type="button" onClick={() => setOpen(w)} className="grid w-full gap-x-5 gap-y-0.5 px-5 py-3 text-left hover:bg-sunken md:grid-cols-[13rem_minmax(0,1fr)_12rem_auto]">
            <span><span className="font-semibold">{w.word}</span> {w.cefr && <span className="text-sm text-muted">{w.cefr}</span>}<span className="block text-sm text-muted">{w.ipa}</span></span>
            <span className="line-clamp-2 min-w-0">{w.definition || <span className="text-muted">No definition</span>}</span>
            <span lang="az" className="min-w-0">{w.translation_az || <span lang="en" className="text-muted">No translation</span>}</span>
            <span className="self-center md:w-24 md:text-right"><Badge tone={STATUS[w.status].tone}>{STATUS[w.status].label}</Badge></span>
          </button></li>))}</ul><Pager total={d.total} offset={offset} limit={20} onChange={setOffset} /></>
      )}</Loaded>
      <Dialog open={adding} onClose={() => setAdding(false)} wide title="Add a word" description="Fields you leave empty are filled from the offline dictionary when it knows the word.">
        <WordForm start={EMPTY_WORD} onCancel={() => setAdding(false)} onSaved={(w) => { setAdding(false); reload(); toast.success(`“${w.word}” was added.`) }} />
      </Dialog>
      {open && <WordDetails key={open.id} word={open} onClose={() => setOpen(null)} onChange={(w) => { setOpen(w); reload() }} />}
    </>
  )
}

function WordDetails({ word, onClose, onChange }: { word: Word; onClose: () => void; onChange: (word: Word | null) => void }) {
  const [editing, setEditing] = useState(false)
  const setStatus = async (status: string) => { try { onChange(await api.patch<Word>(`/vocabulary/${word.id}/status`, { status })) } catch (e) { toast.error(message(e)) } }
  const remove = async () => { try { await api.delete(`/vocabulary/${word.id}`); toast.success(`“${word.word}” was moved to the recycle bin.`); onChange(null) } catch (e) { toast.error(message(e)) } }
  return (
    <Dialog open onClose={onClose} wide={editing} title={word.word} description={<span className="flex flex-wrap items-center gap-2">{word.ipa}{word.cefr && <Badge tone="accent">{word.cefr}</Badge>}<em>{word.part_of_speech}</em><Button size="iconSm" variant="ghost" aria-label="Listen" onClick={() => say(word.word)}><Volume2 /></Button></span>}>
      {editing ? <WordForm start={word} id={word.id} onCancel={() => setEditing(false)} onSaved={(w) => { setEditing(false); onChange(w); toast.success('Changes saved.') }} /> : (
        <div className="space-y-4">
          <WordFacts word={word} />
          <p className="tnum text-sm text-muted">{word.topic} · added {longDate(word.added_at)}{word.due_at && ` · next review ${longDate(word.due_at)}`}{word.lapses > 0 && ` · forgotten ${word.lapses}×`}</p>
          <div className="flex flex-wrap items-center gap-2 border-t pt-4">
            <Select aria-label="Status" className="w-36" value={word.status} onChange={(v) => void setStatus(v)} options={STATUSES.map((k) => ({ value: k, label: STATUS[k].label }))} />
            <Button variant="outline" className="ml-auto" onClick={() => setEditing(true)}>Edit</Button>
            <Confirm danger title={`Delete “${word.word}”?`} action="Delete word" onConfirm={remove} trigger={<Button variant="ghost">Delete</Button>}>The word moves to the recycle bin in Settings, where you can restore it.</Confirm>
          </div>
        </div>
      )}
    </Dialog>
  )
}
function WordFacts({ word }: { word: Word }) {
  const rows: [string, string[]][] = [['Collocations', word.collocations], ['Examples', word.examples]]
  return (
    <div className="space-y-3">
      {word.definition && <p>{word.definition}</p>}
      {word.translation_az && <p lang="az" className="font-semibold">{word.translation_az}</p>}
      {rows.map(([name, items]) => items.length > 0 && <div key={name}><h3 className="text-sm font-semibold text-muted">{name}</h3><ul className="list-disc pl-5 marker:text-faint">{items.map((i) => <li key={i}>{i}</li>)}</ul></div>)}
      {word.synonyms.length > 0 && <p><span className="text-sm font-semibold text-muted">Synonyms </span>{word.synonyms.join(', ')}</p>}
      {word.antonyms.length > 0 && <p><span className="text-sm font-semibold text-muted">Antonyms </span>{word.antonyms.join(', ')}</p>}
    </div>
  )
}

/* ---------------------------------------------------------------- practice */
const MODES = ['en_az', 'az_en', 'definition', 'sentence', 'collocation']
const SCOPES: Record<string, string> = { daily: 'Today’s words', due: 'Due reviews', new: 'New words', ielts: 'Speaking and Writing list', all: 'Random words' }
const RATINGS: [string, string][] = [['again', 'Again'], ['hard', 'Hard'], ['good', 'Good'], ['easy', 'Easy']]
const normal = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N} ]/gu, '').replace(/^(to|a|an|the) /, '').replace(/\s+/g, ' ').trim()

export function PracticePage() {
  usePageTitle('Vocabulary practice')
  const refresh = useRefreshProgress()
  const [params] = useSearchParams()
  const summary = useVocabularySummary()
  const [mode, setMode] = useState('en_az')
  const [scope, setScope] = useState(params.get('new') ? 'new' : 'daily')
  const [topic, setTopic] = useState('')
  const [session, setSession] = useState<{ cards: PracticeCard[]; index: number; results: Record<string, number>; failed: string[]; total: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const start = async () => {
    setBusy(true)
    try { const r = await api.get<{ cards: PracticeCard[]; counts: VocabularyCounts }>(`/vocabulary/practice${query({ mode, scope, topic, limit: 20 })}`); setSession({ cards: r.cards, index: 0, results: {}, failed: [], total: r.cards.length }) } catch (e) { toast.error(message(e)) } finally { setBusy(false) }
  }
  const rate = async (rating: string) => {
    if (!session || busy) return
    const card = session.cards[session.index]
    setBusy(true)
    try {
      await api.post(`/vocabulary/${card.id}/review`, { rating, mode: card.mode })
      // a forgotten word comes back once more at the end of this session
      const again = rating === 'again' && !session.failed.includes(card.word)
      setSession({ ...session, cards: again ? [...session.cards, card] : session.cards, failed: again ? [...session.failed, card.word] : session.failed, index: session.index + 1, results: { ...session.results, [rating]: (session.results[rating] ?? 0) + 1 } })
      refresh('vocabulary')
    } catch (e) { toast.error(message(e)) } finally { setBusy(false) }
  }
  const back = { to: '/vocabulary', label: 'Vocabulary' }
  if (!session) return (
    <>
      <PageHead back={back} title="Vocabulary practice" note="Rate every card honestly. The answer decides when the word returns." />
      <Card className="max-w-2xl space-y-5">
        <div><p className="mb-1 text-sm font-semibold">Exercise</p><Segmented label="Exercise" value={mode} onChange={setMode} options={MODES.map((m) => ({ value: m, label: label(m) }))} /></div>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Words">{(i) => <Select id={i} value={scope} onChange={setScope} options={Object.entries(SCOPES).map(([value, l]) => ({ value, label: l }))} />}</Field><Field label="Topic">{(i) => <Select id={i} value={topic} onChange={setTopic} options={[{ value: '', label: 'All topics' }, ...(summary.data?.topics ?? []).map((t) => ({ value: t.topic, label: t.topic }))]} />}</Field></div>
        {summary.data && <p className="tnum text-muted">{summary.data.due} due for review, {summary.data.unseen} not started. Today: {summary.data.new_today} of {summary.data.daily_new_words} new words.</p>}
        <Button size="lg" busy={busy} onClick={() => void start()}>Start practice</Button>
      </Card>
    </>
  )
  if (session.total === 0) return <><PageHead back={back} title="Vocabulary practice" /><Empty title="Nothing to practise here" action={<div className="flex justify-center gap-2"><Button onClick={() => { setScope('new'); setSession(null) }}>Learn more new words</Button><Button variant="outline" onClick={() => setSession(null)}>Other exercise</Button></div>}>{scope === 'daily' ? 'You have reached today’s target. You can continue with extra words.' : 'No words match this selection.'}</Empty></>
  const card = session.cards[session.index]
  if (!card) return (
    <><PageHead back={back} title="Session finished" /><Card className="max-w-2xl"><p className="text-lg">You practised <strong>{plural(session.total, 'word')}</strong>.</p><ul className="tnum mt-3 flex flex-wrap gap-4">{RATINGS.map(([k, l]) => <li key={k}><strong className="text-xl">{session.results[k] ?? 0}</strong> <span className="text-muted">{l}</span></li>)}</ul>{session.failed.length > 0 && <p className="mt-4">Look at these again: <strong>{session.failed.join(', ')}</strong></p>}<div className="mt-5 flex flex-wrap gap-2"><Button onClick={() => void start()} busy={busy}>Next words</Button><Button variant="outline" onClick={() => setSession(null)}>Other exercise</Button></div></Card></>
  )
  return (
    <><PageHead back={back} title={label(card.mode)} note={`${SCOPES[scope]} · card ${session.index + 1} of ${session.cards.length}`}><Button variant="outline" onClick={() => setSession(null)}>End session</Button></PageHead>
      <Progress className="mb-5" value={session.index} max={session.cards.length} label="Progress in this session" />
      <Flashcard key={`${card.id}-${session.index}`} card={card} busy={busy} onRate={rate} /></>
  )
}

function Flashcard({ card, busy, onRate }: { card: PracticeCard; busy: boolean; onRate: (rating: string) => void }) {
  const typed = card.mode === 'sentence' || card.mode === 'collocation'
  const choice = card.options.length > 0
  const [shown, setShown] = useState(false)
  const [answer, setAnswer] = useState('')
  const right = normal(answer) === normal(card.answer)
  const reveal = useCallback(() => setShown(true), [])
  const latest = useRef(onRate)
  latest.current = onRate
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input, textarea, [role=dialog]') || e.ctrlKey || e.metaKey) return
      if (!shown && !typed && !choice && (e.key === ' ' || e.key === 'Enter')) { e.preventDefault(); reveal() }
      const n = Number(e.key)
      if (shown && n >= 1 && n <= 4) latest.current(RATINGS[n - 1][0])
      if (!shown && choice && n >= 1 && n <= card.options.length) { setAnswer(card.options[n - 1]); reveal() }
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [shown, typed, choice, card, reveal])
  const gap = card.prompt.split('_____')
  return (
    <Card className="mx-auto flex min-h-88 max-w-3xl flex-col p-6 sm:p-8">
      <div className="flex items-start justify-between gap-3"><p className={cn('font-serif leading-snug', typed || choice ? 'text-2xl' : 'text-4xl')} lang={card.mode === 'az_en' ? 'az' : 'en'}>{gap.length > 1 ? <>{gap[0]}<span className="mx-1 inline-block min-w-24 border-b-2 border-ink text-center">{shown ? card.answer : ' '}</span>{gap.slice(1).join('_____')}</> : card.prompt}</p>{card.mode === 'en_az' && <Button size="iconSm" variant="ghost" aria-label="Listen" onClick={() => say(card.word)}><Volume2 /></Button>}</div>
      {card.hint && !shown && <p className="mt-2 text-muted">{card.hint}</p>}
      {choice && <ul className="mt-6 grid gap-2 sm:grid-cols-2">{card.options.map((o, i) => <li key={o}><button type="button" disabled={shown} onClick={() => { setAnswer(o); reveal() }} className={cn('w-full rounded-lg border px-4 py-2.5 text-left font-semibold enabled:hover:bg-sunken', shown && o === card.answer && 'border-good bg-good-soft', shown && o === answer && !right && 'border-bad bg-bad-soft')}><span className="tnum mr-2 font-normal text-muted">{i + 1}</span>{o}</button></li>)}</ul>}
      {typed && !shown && <form className="mt-6 flex gap-2" onSubmit={(e) => { e.preventDefault(); reveal() }}><Input aria-label="Missing word" autoFocus autoComplete="off" autoCapitalize="none" spellCheck={false} value={answer} onChange={(e) => setAnswer(e.target.value)} className="max-w-xs" /><Button type="submit">{answer.trim() ? 'Check' : 'Show answer'}</Button></form>}
      {!shown && !typed && !choice && <div className="mt-auto pt-8"><Button size="lg" onClick={reveal}>Show answer</Button></div>}
      {shown && (
        <div className="mt-6 flex flex-1 flex-col gap-4 border-t pt-5">
          {(typed || choice) && answer && <p role="status" className={cn('font-semibold', right ? 'text-good' : 'text-bad')}>{right ? 'Correct' : <>Not quite. The answer is “{card.answer}”.</>}</p>}
          {!typed && !choice && <p className="text-2xl font-semibold" lang={card.mode === 'en_az' ? 'az' : 'en'}>{card.answer}</p>}
          <div className="rounded-lg bg-sunken p-4"><p className="mb-2 flex items-center gap-2"><strong>{card.details.word}</strong><span className="text-muted">{card.details.ipa}</span>{card.mode !== 'en_az' && <Button size="iconSm" variant="ghost" aria-label="Listen" onClick={() => say(card.word)}><Volume2 /></Button>}</p><WordFacts word={card.details} /></div>
          <div className="mt-auto"><p className="mb-2 text-sm text-muted">How well did you know it? Keys 1 to 4 also work.</p><div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{RATINGS.map(([k, l], i) => <Button key={k} variant={k === ((typed || choice) && !right ? 'again' : 'good') ? 'primary' : 'outline'} disabled={busy} onClick={() => onRate(k)}><span className="tnum opacity-70">{i + 1}</span>{l}</Button>)}</div></div>
        </div>
      )}
    </Card>
  )
}
