import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'
import type { Skill } from './types'

export const cn = (...values: ClassValue[]) => twMerge(clsx(values))

export const SKILLS: Skill[] = ['speaking', 'writing', 'listening', 'reading']
export const EXAM_ORDER: Skill[] = ['listening', 'reading', 'writing', 'speaking']
export const LABELS: Record<string, string> = {
  overall: 'Overall', speaking: 'Speaking', writing: 'Writing', listening: 'Listening', reading: 'Reading', vocabulary: 'Vocabulary', grammar: 'Grammar', mock: 'Mock exam', analytics: 'Analytics', general: 'General',
  fluency_coherence: 'Fluency and Coherence', lexical_resource: 'Lexical Resource', grammatical_range: 'Grammatical Range and Accuracy', pronunciation: 'Pronunciation',
  task_achievement: 'Task Achievement', task_response: 'Task Response', coherence_cohesion: 'Coherence and Cohesion',
  multiple_choice: 'Multiple choice', matching: 'Matching', form_completion: 'Form completion', sentence_completion: 'Sentence completion', note_completion: 'Note completion', map_labelling: 'Map labelling',
  short_answer: 'Short answer', true_false_not_given: 'True / False / Not Given', yes_no_not_given: 'Yes / No / Not Given', matching_headings: 'Matching headings', matching_information: 'Matching information',
  matching_names: 'Matching names', summary_completion: 'Summary completion',
  en_az: 'English → Azerbaijani', az_en: 'Azerbaijani → English', definition: 'Definition recognition', sentence: 'Sentence completion', collocation: 'Collocations',
}
export const label = (key: string) => LABELS[key] ?? key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())

export const band = (value: number | null | undefined) => (value === null || value === undefined ? '–' : value.toFixed(1))
export const percent = (value: number | null | undefined) => (value === null || value === undefined ? '–' : `${Math.round(value * 100)}%`)
export const countWords = (text: string) => text.match(/[\p{L}\p{N}]+(?:['’\-.,][\p{L}\p{N}]+)*/gu)?.length ?? 0
export const clock = (seconds: number) => {
  const s = Math.max(0, Math.round(seconds))
  const h = Math.floor(s / 3600)
  const rest = `${String(Math.floor((s % 3600) / 60)).padStart(h ? 2 : 1, '0')}:${String(s % 60).padStart(2, '0')}`
  return h ? `${h}:${rest}` : rest
}
export const minutes = (value: number) => (value < 60 ? `${Math.round(value)} min` : `${Math.floor(value / 60)} h${Math.round(value % 60) ? ` ${Math.round(value % 60)} min` : ''}`)
export const megabytes = (bytes: number) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toFixed(1)} MB`)

/** Dates without a time ("2026-05-01") are local calendar days, not UTC midnight. */
export const toDate = (value: string) => (value.length === 10 ? new Date(`${value}T00:00:00`) : new Date(value))
export const isoDay = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
export const addDays = (day: string, count: number) => { const d = toDate(day); d.setDate(d.getDate() + count); return isoDay(d) }
export const shortDate = (value: string) => toDate(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
export const longDate = (value: string) => toDate(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
export const dateTime = (value: string) => toDate(value).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
export const plural = (count: number, word: string, many = `${word}s`) => `${count.toLocaleString('en-GB')} ${count === 1 ? word : many}`
export const shuffled = <T,>(items: T[]) => { const copy = [...items]; for (let i = copy.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [copy[i], copy[j]] = [copy[j], copy[i]] } return copy }
export const optionKey = (option: string) => option.split(' ', 1)[0]
export const optionText = (option: string) => option.slice(optionKey(option).length + 1)
