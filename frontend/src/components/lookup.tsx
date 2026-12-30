import { useQuery, useQueryClient } from '@tanstack/react-query'
import { BookPlus, Sparkles } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { toast } from 'sonner'
import { api, message, query } from '@/lib/api'
import { useSettings } from '@/lib/hooks'
import type { Word } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Badge, Button, Dialog, Field, Input, Notice, Select, Spinner, Switch, Textarea } from './ui'

interface Lookup { found: boolean; entry: { word: string; ipa: string; cefr: string; senses: { part_of_speech: string; definition: string; example: string; synonyms: string[]; antonyms: string[] }[] } | null; saved: Word | null; ai_ready: boolean }
type Draft = Pick<Word, 'word' | 'ipa' | 'cefr' | 'part_of_speech' | 'definition' | 'translation_az' | 'synonyms' | 'antonyms' | 'collocations' | 'examples' | 'topic' | 'ielts_focus'>
export const EMPTY_WORD: Draft = { word: '', ipa: '', cefr: '', part_of_speech: '', definition: '', translation_az: '', synonyms: [], antonyms: [], collocations: [], examples: [], topic: 'General', ielts_focus: false }

const lines = (text: string) => text.split('\n').map((l) => l.trim()).filter(Boolean)
const commas = (text: string) => text.split(/[,;\n]/).map((l) => l.trim()).filter(Boolean)

/** All fields of a word. Used for new words, for words found while reading and for editing. */
export function WordForm({ start, id, source = 'manual', context = '', onSaved, onCancel }: { start: Draft; id?: number; source?: string; context?: string; onSaved: (word: Word) => void; onCancel: () => void }) {
  // a saved word also carries its progress, which the server does not accept back
  const [draft, setDraft] = useState<Draft>(() => Object.fromEntries(Object.keys(EMPTY_WORD).map((k) => [k, start[k as keyof Draft]])) as unknown as Draft)
  const [text, setText] = useState({ synonyms: start.synonyms.join(', '), antonyms: start.antonyms.join(', '), collocations: start.collocations.join('\n'), examples: start.examples.join('\n') })
  const [busy, setBusy] = useState<'save' | 'ai' | null>(null)
  const [error, setError] = useState('')
  const { data: settings } = useSettings()
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }))
  const enrich = async () => {
    setBusy('ai'); setError('')
    try {
      const w = await api.post<Draft>('/vocabulary/enrich', { word: draft.word, context })
      setDraft((d) => ({ ...d, ...Object.fromEntries(Object.entries(w).filter(([k, v]) => k in d && typeof v === 'string' && v)) }))
      setText({ synonyms: w.synonyms.join(', '), antonyms: w.antonyms.join(', '), collocations: w.collocations.join('\n'), examples: w.examples.join('\n') })
    } catch (e) { setError(message(e)) } finally { setBusy(null) }
  }
  const save = async () => {
    setBusy('save'); setError('')
    const body = { ...draft, word: draft.word.trim(), topic: draft.topic.trim() || 'General', synonyms: commas(text.synonyms), antonyms: commas(text.antonyms), collocations: lines(text.collocations), examples: lines(text.examples) }
    try { onSaved(id ? await api.put<Word>(`/vocabulary/${id}`, body) : await api.post<Word>('/vocabulary', { ...body, source })) } catch (e) { setError(message(e)) } finally { setBusy(null) }
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void save() }} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Word or phrase">{(i) => <Input id={i} value={draft.word} required maxLength={160} onChange={(e) => set('word', e.target.value)} />}</Field>
        <Field label="Azerbaijani translation">{(i) => <Input id={i} lang="az" value={draft.translation_az} onChange={(e) => set('translation_az', e.target.value)} />}</Field>
        <Field label="IPA pronunciation">{(i) => <Input id={i} value={draft.ipa} onChange={(e) => set('ipa', e.target.value)} />}</Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="CEFR level">{(i) => <Select id={i} value={draft.cefr} onChange={(v) => set('cefr', v)} options={['', 'A1', 'A2', 'B1', 'B2', 'C1', 'C2'].map((v) => ({ value: v, label: v || 'Unknown' }))} />}</Field>
          <Field label="Part of speech">{(i) => <Input id={i} value={draft.part_of_speech} onChange={(e) => set('part_of_speech', e.target.value)} />}</Field>
        </div>
      </div>
      <Field label="Definition">{(i) => <Textarea id={i} className="min-h-16" value={draft.definition} onChange={(e) => set('definition', e.target.value)} />}</Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Synonyms" hint="Separated by commas">{(i) => <Input id={i} value={text.synonyms} onChange={(e) => setText({ ...text, synonyms: e.target.value })} />}</Field>
        <Field label="Antonyms" hint="Separated by commas">{(i) => <Input id={i} value={text.antonyms} onChange={(e) => setText({ ...text, antonyms: e.target.value })} />}</Field>
        <Field label="Collocations" hint="One per line, for example “a vital role”">{(i) => <Textarea id={i} value={text.collocations} onChange={(e) => setText({ ...text, collocations: e.target.value })} />}</Field>
        <Field label="Example sentences" hint="One per line">{(i) => <Textarea id={i} value={text.examples} onChange={(e) => setText({ ...text, examples: e.target.value })} />}</Field>
        <Field label="Topic">{(i) => <Input id={i} value={draft.topic} maxLength={80} onChange={(e) => set('topic', e.target.value)} />}</Field>
        <div className="sm:pt-7"><Switch checked={draft.ielts_focus} onChange={(v) => set('ielts_focus', v)} label="IELTS Speaking and Writing list" /></div>
      </div>
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="flex flex-wrap justify-end gap-2">
        {settings?.ai_ready && <Button variant="outline" className="mr-auto" busy={busy === 'ai'} disabled={!draft.word.trim() || busy !== null} onClick={() => void enrich()}><Sparkles aria-hidden />Fill in with AI</Button>}
        <Button variant="outline" onClick={onCancel}>Cancel</Button>
        <Button type="submit" busy={busy === 'save'} disabled={busy !== null}>{id ? 'Save changes' : 'Add to vocabulary'}</Button>
      </div>
    </form>
  )
}

function WordDialog({ term, source, context, onClose }: { term: string; source: string; context: string; onClose: () => void }) {
  const client = useQueryClient()
  const [sense, setSense] = useState(0)
  const [editing, setEditing] = useState(false)
  const found = useQuery({ queryKey: ['lookup', term], queryFn: () => api.get<Lookup>(`/vocabulary/lookup${query({ term })}`), staleTime: 0 })
  const data = found.data
  const start = useMemo<Draft>(() => {
    const s = data?.entry?.senses[sense]
    const sentence = context.length > term.length + 8 && context.length < 400 ? [context] : []
    return { ...EMPTY_WORD, word: data?.entry?.word ?? term, ipa: data?.entry?.ipa ?? '', cefr: data?.entry?.cefr ?? '', part_of_speech: s?.part_of_speech ?? '', definition: s?.definition ?? '', synonyms: s?.synonyms ?? [], antonyms: s?.antonyms ?? [], examples: [...sentence, ...(s?.example ? [s.example] : [])] }
  }, [data, sense, term, context])
  return (
    <Dialog open wide={editing} onClose={onClose} title={data?.entry?.word ?? term} description={data?.entry ? <span className="flex flex-wrap items-center gap-2">{data.entry.ipa}{data.entry.cefr && <Badge tone="accent">{data.entry.cefr}</Badge>}</span> : undefined}>
      {found.isPending ? <Spinner label="Looking up" /> : found.error ? <Notice tone="bad">{message(found.error)}</Notice> : data?.saved ? (
        <div className="space-y-2"><Badge tone="good">In your vocabulary · {data.saved.status}</Badge><p>{data.saved.definition}</p>{data.saved.translation_az && <p lang="az" className="font-semibold">{data.saved.translation_az}</p>}</div>
      ) : editing || !data?.entry ? (
        <>{!data?.entry && <Notice className="mb-4">This word is not in the offline dictionary. You can still add it with your own definition.</Notice>}
          <WordForm key={sense} start={start} source={source} context={context} onCancel={onClose} onSaved={(w) => { toast.success(`“${w.word}” was added to your vocabulary.`); void client.invalidateQueries({ queryKey: ['vocabulary'] }); onClose() }} /></>
      ) : (
        <div className="space-y-4">
          <div role="radiogroup" aria-label="Meaning" className="max-h-80 space-y-1 overflow-y-auto">
            {data.entry.senses.map((s, i) => (
              <button key={i} type="button" role="radio" aria-checked={i === sense} onClick={() => setSense(i)} className={cn('block w-full rounded-lg px-3 py-2 text-left', i === sense ? 'bg-accent-soft' : 'hover:bg-sunken')}>
                <span className="text-sm text-muted italic">{s.part_of_speech}</span> {s.definition}
                {s.example && <span className="block text-sm text-muted">“{s.example}”</span>}
              </button>
            ))}
          </div>
          <div className="flex justify-end"><Button onClick={() => setEditing(true)}><BookPlus aria-hidden />Add this meaning</Button></div>
        </div>
      )}
    </Dialog>
  )
}

const LookupContext = createContext<(term: string, source?: string, context?: string) => void>(() => {})
export const useLookup = () => useContext(LookupContext)

/** Selecting a word in any text marked with data-lookup="skill" offers the dictionary. */
export function LookupProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<{ term: string; source: string; context: string } | null>(null)
  const [bubble, setBubble] = useState<{ term: string; source: string; context: string; x: number; y: number } | null>(null)
  const lookup = useCallback((term: string, source = 'manual', context = '') => { setBubble(null); setOpen({ term: term.trim(), source, context }) }, [])
  useEffect(() => {
    const check = () => {
      const selection = window.getSelection()
      const term = selection?.toString().replace(/\s+/g, ' ').replace(/^[^\p{L}]+|[^\p{L}]+$/gu, '') ?? ''
      const node = selection?.anchorNode
      const host = (node instanceof Element ? node : node?.parentElement)?.closest<HTMLElement>('[data-lookup]')
      if (!selection || selection.isCollapsed || !host || !term || term.length > 60 || term.split(' ').length > 5) { setBubble(null); return }
      const box = selection.getRangeAt(0).getBoundingClientRect()
      const whole = node?.textContent ?? ''
      const at = whole.indexOf(term)
      const before = at < 0 ? 0 : Math.max(whole.lastIndexOf('. ', at), whole.lastIndexOf('? ', at), whole.lastIndexOf('! ', at)) + 1
      const after = at < 0 ? -1 : whole.slice(at).search(/[.?!](\s|$)/)
      setBubble({ term, source: host.dataset.lookup || 'manual', context: at < 0 || after < 0 ? '' : whole.slice(before, at + after + 1).trim(), x: Math.min(window.innerWidth - 90, Math.max(90, box.left + box.width / 2)), y: box.bottom + 8 })
    }
    const settle = () => setTimeout(check, 10)
    const hide = () => setBubble(null)
    document.addEventListener('pointerup', settle)
    document.addEventListener('keyup', settle)
    window.addEventListener('scroll', hide, true)
    return () => { document.removeEventListener('pointerup', settle); document.removeEventListener('keyup', settle); window.removeEventListener('scroll', hide, true) }
  }, [])
  return (
    <LookupContext value={lookup}>
      {children}
      {bubble && !open && <button type="button" onPointerDown={(e) => e.preventDefault()} onClick={() => lookup(bubble.term, bubble.source, bubble.context)} style={{ left: bubble.x, top: bubble.y }} className="anim-rise fixed z-40 -translate-x-1/2 rounded-lg bg-ink px-3 py-2 text-sm font-semibold text-bg shadow-lg">Look up “{bubble.term.length > 24 ? `${bubble.term.slice(0, 24)}…` : bubble.term}”</button>}
      {open && <WordDialog key={open.term} {...open} onClose={() => setOpen(null)} />}
    </LookupContext>
  )
}
