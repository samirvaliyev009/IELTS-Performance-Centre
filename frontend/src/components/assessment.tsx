import { ArrowRight, Sparkles } from 'lucide-react'
import { Fragment, useMemo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { Alternative, Assessment, AssessmentDetails, Correction, Repeated, SpeakingQuestion } from '@/lib/types'
import { band, clock, cn, dateTime, label, percent } from '@/lib/utils'
import { Badge, Button, Card, Hint, Notice, Tabs } from './ui'

const ORDER = ['task_achievement', 'fluency_coherence', 'coherence_cohesion', 'lexical_resource', 'grammatical_range', 'pronunciation']
const list = (items: string[] | undefined) => (items?.length ? <ul className="list-disc space-y-1 pl-5 marker:text-faint">{items.map((i) => <li key={i}>{i}</li>)}</ul> : null)
const Block = ({ title, children, note }: { title: string; children: ReactNode; note?: string }) => <section><h3 className="font-semibold">{title}</h3>{note && <p className="mb-1 text-sm text-muted">{note}</p>}<div className="mt-1">{children}</div></section>

/** The learner's text with every mistake marked where it stands. */
export function MarkedText({ text, errors, className }: { text: string; errors: Correction[]; className?: string }) {
  const parts = useMemo(() => {
    const spots: { start: number; end: number; error: Correction }[] = []
    const lower = text.toLowerCase()
    for (const error of errors) {
      const needle = error.original.toLowerCase()
      if (!needle) continue
      let from = 0
      for (;;) {
        const at = lower.indexOf(needle, from)
        if (at < 0) break
        from = at + needle.length
        const edge = (i: number) => i < 0 || i >= text.length || !/[\p{L}\p{N}]/u.test(text[i])
        if (/^[\p{L}\p{N}]/u.test(needle) && !edge(at - 1)) continue
        if (/[\p{L}\p{N}]$/u.test(needle) && !edge(from)) continue
        if (!spots.some((s) => at < s.end && from > s.start)) { spots.push({ start: at, end: from, error }); break }
      }
    }
    return spots.sort((a, b) => a.start - b.start)
  }, [text, errors])
  let at = 0
  return (
    <p className={cn('whitespace-pre-wrap', className)}>
      {parts.map((s) => { const before = text.slice(at, s.start); at = s.end; return <Fragment key={s.start}>{before}<Hint text={<><strong>{s.error.corrected || '(leave out)'}</strong><br />{s.error.explanation}</>}><mark tabIndex={0} className="cursor-help rounded-sm bg-bad-soft px-0.5 text-ink underline decoration-bad decoration-2 underline-offset-3">{text.slice(s.start, s.end)}</mark></Hint></Fragment> })}
      {text.slice(at)}
    </p>
  )
}

function Corrections({ errors }: { errors: Correction[] }) {
  if (!errors.length) return <p>No mistakes were found by this check.</p>
  return (
    <ul className="divide-y">
      {errors.map((e, i) => (
        <li key={i} className="py-3 first:pt-0">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1"><span className="rounded bg-bad-soft px-1.5 py-0.5 line-through decoration-bad">{e.original}</span><ArrowRight className="size-4 text-muted" aria-label="corrected to" /><span className="rounded bg-good-soft px-1.5 py-0.5 font-semibold">{e.corrected || '(leave out)'}</span><Badge className="ml-auto">{e.category}</Badge></p>
          <p className="mt-1 text-[0.95rem] text-muted">{e.explanation}</p>
        </li>
      ))}
    </ul>
  )
}

const Alternatives = ({ items }: { items: Alternative[] }) => <ul className="space-y-2">{items.map((a, i) => <li key={i}><span className="font-semibold">“{a.phrase}”</span>{a.alternatives?.length > 0 && <> → {a.alternatives.join(', ')}</>}{a.comment && <span className="block text-[0.95rem] text-muted">{a.comment}</span>}</li>)}</ul>

function Statistics({ d }: { d: AssessmentDetails }) {
  const s = d.statistics
  const v = d.vocabulary
  const rows: [string, ReactNode][] = [['Words', s.words]]
  if (s.duration_seconds) rows.push(['Length', clock(s.duration_seconds)])
  if (s.words_per_minute) rows.push(['Speed', `${Math.round(s.words_per_minute)} words per minute`])
  if (s.filler_total !== undefined) rows.push(['Fillers', s.filler_total ? `${s.filler_total} (${Object.entries(s.fillers).map(([w, n]) => `${w} ${n}×`).join(', ')})` : 'None in the transcript'])
  if (s.pause_count !== undefined && s.pause_count !== null) rows.push(['Pauses', `${s.pause_count}, of which ${s.long_pause_count} longer than one second`], ['Longest pause', `${Number(s.longest_pause ?? 0).toFixed(1)} s`], ['Silent time', percent(s.silence_ratio)])
  if (s.paragraphs) rows.push(['Paragraphs', s.paragraphs], ['Sentences', `${s.sentences}, on average ${s.average_sentence} words`])
  if (s.complex_share !== undefined) rows.push(['Complex sentences', percent(s.complex_share)])
  if (s.error_density !== undefined) rows.push(['Mistakes found', `${Number(s.error_density).toFixed(1)} per 100 words`])
  if (v.variety !== undefined) rows.push(['Word variety', `${percent(v.variety)} different words in a 50-word stretch`])
  return (
    <div className="space-y-6">
      <dl className="grid gap-x-10 sm:grid-cols-2">{rows.map(([k, value]) => <div key={k} className="flex justify-between gap-4 border-b py-2"><dt className="text-muted">{k}</dt><dd className="tnum text-right font-semibold">{value}</dd></div>)}</dl>
      {s.structures && Object.keys(s.structures).length > 0 && <Block title="Grammar structures you used"><p>{Object.entries(s.structures).map(([n, c]) => `${n} (${c})`).join(', ')}</p></Block>}
      {v.levels && <Block title="Vocabulary by CEFR level" note="Content words only. A high share of C1 words does not raise a band by itself."><ul className="tnum flex flex-wrap gap-2">{Object.entries(v.levels).map(([l, n]) => <li key={l} className="rounded-md bg-sunken px-2.5 py-1"><strong>{l}</strong> {n}</li>)}</ul></Block>}
    </div>
  )
}

/** Everything that one assessment says, with its limits stated first. */
export function AssessmentView({ assessment, text, task, actions }: { assessment: Pick<Assessment, 'details' | 'created_at'>; text: string; task?: 1 | 2; actions?: ReactNode }) {
  const d = assessment.details
  const name = (key: string) => (key === 'task_achievement' && task === 2 ? 'Task Response' : label(key))
  const criteria = ORDER.filter((k) => d.criteria[k])
  const repeated: Repeated[] = [...(d.ai_repeated ?? []).map((r) => ({ word: r.phrase, alternatives: r.alternatives })), ...d.vocabulary.repeated.filter((r) => !d.ai_repeated?.length || !r.in_question)]
  const weakWords = [...(d.unnatural ?? []), ...(d.vocabulary.weak_phrases ?? [])]
  const comments = [...(d.weak_arguments ?? []).map((c) => ({ ...c, kind: 'Weak argument' })), ...(d.unsupported_statements ?? []).map((c) => ({ ...c, kind: 'No support' })), ...(d.register ?? []).map((c) => ({ text: c.text ?? c.phrase ?? '', comment: c.comment, kind: 'Style' }))]
  // the next step of each criterion already stands beside its band
  const steps = d.recommendations.filter((r) => !Object.values(d.criteria).some((c) => c.improve === r))
  return (
    <Card aria-label="Assessment" className="p-0">
      <div className="grid gap-6 p-5 sm:p-6 md:grid-cols-[11rem_minmax(0,1fr)]">
        <div>
          <h2 className="text-sm font-semibold text-muted">Estimated band</h2>
          <p className="tnum text-6xl leading-none font-semibold tracking-tighter">{band(d.overall)}</p>
          <div className="mt-3 flex flex-col items-start gap-1.5"><Badge tone={d.method === 'ai' ? 'accent' : 'neutral'}>{d.method === 'ai' ? <><Sparkles className="size-3.5" aria-hidden />AI examiner</> : 'Offline check'}</Badge><span className="text-sm text-muted">Confidence: {d.confidence}</span><span className="text-sm text-muted">{dateTime(assessment.created_at)}</span></div>
        </div>
        <ul className="min-w-0 space-y-4">
          {criteria.map((k) => {
            const c = d.criteria[k]
            return (
              <li key={k}>
                <div className="flex items-baseline justify-between gap-3"><span className="font-semibold">{name(k)}</span><span className={cn('tnum text-lg font-semibold', c.band === null && 'text-sm font-normal text-muted')}>{c.band === null ? 'Not assessed' : band(c.band)}</span></div>
                {c.band !== null && <div className="mt-1 h-1.5 rounded-full bg-sunken" aria-hidden><div className="h-full rounded-full bg-accent" style={{ width: `${(c.band / 9) * 100}%` }} /></div>}
                <p className="mt-1.5 text-[0.95rem] text-muted">{c.reason}</p>
                {c.improve && <p className="mt-0.5 text-[0.95rem]"><strong>Next step:</strong> {c.improve}</p>}
                {c.evidence && c.evidence.length > 0 && <p className="mt-0.5 text-sm text-muted">From your answer: {c.evidence.map((e) => `“${e}”`).join(' · ')}</p>}
              </li>
            )
          })}
        </ul>
      </div>
      <div className="space-y-3 border-t px-5 py-4 sm:px-6">
        {d.notice && <Notice tone="warn">{d.notice}</Notice>}
        <p className="text-sm text-muted">{d.overall_note}</p>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      <div className="border-t px-5 pt-2 pb-6 sm:px-6">
        <Tabs print items={[
          { value: 'feedback', label: 'Feedback', content: (
            <div className="space-y-6">
              {steps.length > 0 && <Block title="What to do next">{list(steps)}</Block>}
              <div className="grid gap-6 sm:grid-cols-2">
                {d.strengths.length > 0 && <Block title="Strengths">{list(d.strengths)}</Block>}
                {d.weaknesses.length > 0 && <Block title="To improve">{list(d.weaknesses)}</Block>}
              </div>
              {d.structure_advice.length > 0 && <Block title="Structure">{list(d.structure_advice)}</Block>}
              {comments.length > 0 && <Block title="Arguments and style"><ul className="space-y-3">{comments.map((c, i) => <li key={i}><Badge tone="warn">{c.kind}</Badge> <q className="italic">{c.text}</q><span className="block text-[0.95rem] text-muted">{c.comment}</span></li>)}</ul></Block>}
              {Object.keys(d.linking ?? {}).length > 0 && <Block title="Linking expressions you used"><p>{Object.entries(d.linking).map(([k, words]) => `${k}: ${words.join(', ')}`).join(' · ')}</p></Block>}
              {d.pronunciation_audio && <Block title="Pronunciation, heard in your recording"><p>{d.pronunciation_audio.reason}</p>{d.pronunciation_audio.problem_sounds?.length > 0 && <ul className="mt-2 space-y-1">{d.pronunciation_audio.problem_sounds.map((p: any, i: number) => <li key={i}><strong>{p.text}</strong>: {p.comment}</li>)}</ul>}</Block>}
            </div>) },
          { value: 'corrections', label: <>Corrections{d.errors.length > 0 && <span className="tnum ml-1.5 text-muted">{d.errors.length}</span>}</>, content: (
            <div className="space-y-6"><MarkedText text={text} errors={d.errors} className="prose-exam rounded-lg bg-sunken p-4" /><Corrections errors={d.errors} />{d.errors.length > 0 && <Block title="Corrected version"><p className="prose-exam whitespace-pre-wrap">{d.corrected_text}</p></Block>}</div>) },
          { value: 'vocabulary', label: 'Vocabulary', content: (
            <div className="space-y-6">
              {weakWords.length > 0 && <Block title="More natural alternatives"><Alternatives items={weakWords} /></Block>}
              {repeated.length > 0 && <Block title="Repeated words"><ul className="space-y-1.5">{repeated.map((r, i) => <li key={i}><strong>{r.word}</strong>{r.count ? ` ${r.count}×` : ''}{r.in_question && <span className="text-muted"> (from the question)</span>}{r.alternatives?.length > 0 && <span className="text-muted"> – try {r.alternatives.join(', ')}</span>}</li>)}</ul></Block>}
              {(d.suggested_vocabulary?.length ?? 0) > 0 && <Block title="Useful expressions for this topic"><ul className="space-y-1.5">{d.suggested_vocabulary!.map((s, i) => <li key={i} data-lookup="speaking"><strong>{s.phrase}</strong>: {s.meaning}</li>)}</ul></Block>}
              {(d.vocabulary.advanced_words?.length ?? 0) > 0 && <Block title="Higher-level words you used"><p>{d.vocabulary.advanced_words!.join(', ')}</p></Block>}
              {!weakWords.length && !repeated.length && !d.vocabulary.advanced_words?.length && <p className="text-muted">There is nothing special to report about your vocabulary.</p>}
            </div>) },
          ...(d.improved_version ? [{ value: 'improved', label: 'Improved version', content: <div><p className="mb-3 text-sm text-muted">Your own ideas at band 7.5 to 8. Compare it with your answer and copy useful phrases, not whole sentences.</p><p className="prose-exam whitespace-pre-wrap" data-lookup={task ? 'writing' : 'speaking'}>{d.improved_version}</p></div> }] : []),
          { value: 'numbers', label: 'Details', content: <><Statistics d={d} /><p className="mt-6 text-sm text-muted">Assessment version {d.version}{d.model ? `, model ${d.model}` : ''}.</p></> },
        ]} />
      </div>
    </Card>
  )
}

/** Marks the listed expressions inside a model answer. */
export function ModelText({ text, vocabulary, source }: { text: string; vocabulary: string[][]; source: 'speaking' | 'writing' }) {
  const parts = useMemo(() => {
    const phrases = vocabulary.map((v) => v[0]).filter(Boolean).sort((a, b) => b.length - a.length)
    if (!phrases.length) return [text]
    return text.split(new RegExp(`(${phrases.map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi'))
  }, [text, vocabulary])
  const meaning = (part: string) => vocabulary.find((v) => v[0]?.toLowerCase() === part.toLowerCase())
  return (
    <div data-lookup={source}>
      <p className="prose-exam whitespace-pre-wrap">{parts.map((p, i) => { const v = meaning(p); return v ? <Hint key={i} text={v[1]}><mark tabIndex={0} className="cursor-help rounded-sm bg-mark-advanced px-0.5 text-ink">{p}</mark></Hint> : <Fragment key={i}>{p}</Fragment> })}</p>
      {vocabulary.length > 0 && <><h3 className="mt-5 font-semibold">Useful expressions</h3><dl className="mt-1 grid gap-x-8 sm:grid-cols-2">{vocabulary.map((v) => <div key={v[0]} className="border-b py-2"><dt className="font-semibold">{v[0]}</dt><dd className="text-[0.95rem] text-muted">{v[1]}</dd></div>)}</dl></>}
    </div>
  )
}

export const AiHint = ({ ready }: { ready: boolean | undefined }) => (ready ? null : <p className="text-sm text-muted">The offline check finds common mistakes and measures structure and vocabulary. For an examiner-style judgement of ideas, add an AI service in <Link to="/settings#ai" className="font-semibold text-accent-text underline underline-offset-4">Settings</Link>.</p>)
export const vocabularyOf = (q: SpeakingQuestion) => q.vocabulary ?? []
export const RevealButton = ({ open, onClick, children }: { open: boolean; onClick: () => void; children: ReactNode }) => <Button variant="outline" aria-expanded={open} onClick={onClick}>{children}</Button>
