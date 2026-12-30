import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api, ApiError, message } from './api'
import type { Settings, User } from './types'

export const useUser = () => useQuery<User | null>({ queryKey: ['me'], queryFn: () => api.get<User>('/auth/me').catch((e) => { if (e instanceof ApiError && e.status === 401) return null; throw e }), staleTime: Infinity })
export const useSettings = () => useQuery({ queryKey: ['settings'], queryFn: () => api.get<Settings>('/settings'), staleTime: 60_000 })
export const useHealth = () => useQuery({ queryKey: ['health'], queryFn: () => api.get<{ application: string; version: string }>('/health'), staleTime: Infinity })

/** After new results every figure that depends on them is loaded again. */
export function useRefreshProgress() {
  const client = useQueryClient()
  return useCallback((...keys: string[]) => { for (const key of ['dashboard', 'analytics', 'planner', 'history', ...keys]) void client.invalidateQueries({ queryKey: [key] }) }, [client])
}

export function useTheme(theme: User['theme'] | undefined) {
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => document.documentElement.classList.toggle('dark', theme === 'dark' || (theme === 'system' && media.matches))
    apply()
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [theme])
}

export function usePageTitle(title: string) {
  useEffect(() => { document.title = `${title} · IELTS Performance Centre` }, [title])
}

/** Hides the navigation while an exam is running. */
export const FocusContext = createContext<(on: boolean) => void>(() => {})
export function useFocusMode(on: boolean) {
  const set = useContext(FocusContext)
  useEffect(() => { set(on); return () => set(false) }, [on, set])
}

/** Remaining seconds until a server deadline; the difference between the two clocks is taken into account. */
export function useDeadline(deadline: string | null | undefined, serverNow: string | undefined, onEnd: () => void) {
  const [left, setLeft] = useState<number | null>(null)
  const end = useRef(onEnd)
  end.current = onEnd
  useEffect(() => {
    if (!deadline || !serverNow) { setLeft(null); return }
    const skew = Date.now() - Date.parse(serverNow)
    let fired = false
    const tick = () => {
      const seconds = (Date.parse(deadline) + skew - Date.now()) / 1000
      setLeft(Math.max(0, seconds))
      if (seconds <= 0 && !fired) { fired = true; end.current() }
    }
    tick()
    const timer = setInterval(tick, 500)
    return () => clearInterval(timer)
    // serverNow belongs to the same response as the deadline
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deadline])
  return left
}

export type SaveState = 'saved' | 'saving' | 'unsaved' | 'error'

/**
 * Saves a value shortly after the last change, one request at a time, and again when the page is left.
 * Failed saves are repeated until they succeed.
 */
export function useAutosave<T>(save: (value: T, leaving: boolean) => Promise<unknown>, delay = 1200) {
  const [state, setState] = useState<SaveState>('saved')
  const [problem, setProblem] = useState('')
  const pending = useRef<{ value: T } | null>(null)
  const running = useRef<Promise<void> | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const saveRef = useRef(save)
  saveRef.current = save
  const mounted = useRef(true)

  const flush = useCallback(async (leaving = false): Promise<boolean> => {
    clearTimeout(timer.current)
    while (running.current) await running.current
    const next = pending.current
    if (!next) return true
    pending.current = null
    let ok = true
    if (mounted.current) setState('saving')
    running.current = saveRef.current(next.value, leaving).then(
      () => { if (mounted.current) { setProblem(''); setState(pending.current ? 'unsaved' : 'saved') } },
      (error) => {
        ok = false
        pending.current ??= next
        const final = error instanceof ApiError && error.status >= 400 && error.status < 500
        if (final) pending.current = null
        if (mounted.current) { setState('error'); setProblem(message(error)); if (!final) timer.current = setTimeout(() => void flush(), 4000) }
      },
    ).finally(() => { running.current = null })
    await running.current
    return ok && pending.current ? flush(leaving) : ok
  }, [])

  const change = useCallback((value: T) => {
    pending.current = { value }
    setState('unsaved')
    clearTimeout(timer.current)
    timer.current = setTimeout(() => void flush(), delay)
  }, [flush, delay])
  const discard = useCallback(() => { clearTimeout(timer.current); pending.current = null }, [])

  useEffect(() => {
    mounted.current = true
    const leave = () => void flush(true)
    const hide = () => { if (document.visibilityState === 'hidden') leave() }
    window.addEventListener('pagehide', leave)
    document.addEventListener('visibilitychange', hide)
    return () => { mounted.current = false; window.removeEventListener('pagehide', leave); document.removeEventListener('visibilitychange', hide); leave() }
  }, [flush])
  return { change, flush, discard, state, problem }
}

/** Seconds during which the page was visible. */
export function useStopwatch(running: boolean, start = 0) {
  const [seconds, setSeconds] = useState(start)
  useEffect(() => {
    if (!running) return
    let last = Date.now()
    const timer = setInterval(() => {
      const now = Date.now()
      if (document.visibilityState === 'visible') setSeconds((s) => s + Math.min(2, (now - last) / 1000))
      last = now
    }, 1000)
    return () => clearInterval(timer)
  }, [running])
  return [seconds, setSeconds] as const
}

const AREAS: [string, string][] = [['/speaking', 'speaking'], ['/writing', 'writing'], ['/listening', 'listening'], ['/reading', 'reading'], ['/vocabulary', 'vocabulary'], ['/grammar', 'grammar'], ['/mock-exams', 'mock'], ['/planner', 'planner'], ['/analytics', 'analytics'], ['/settings', 'settings']]

/** Study time counts only while the window is visible and the learner did something (or audio is running) in the last two minutes. */
export function useStudyTime() {
  const { pathname } = useLocation()
  const area = AREAS.find(([path]) => pathname.startsWith(path))?.[1] ?? 'dashboard'
  useEffect(() => {
    if (area === 'dashboard' || area === 'settings') return
    let active = Date.now()
    let since = Date.now()
    const touch = () => { active = Date.now() }
    const events = ['pointerdown', 'pointermove', 'keydown', 'scroll', 'timeupdate'] as const
    for (const event of events) document.addEventListener(event, touch, { passive: true, capture: true })
    const send = () => {
      const seconds = Math.min(90, Math.round((Date.now() - since) / 1000))
      since = Date.now()
      if (seconds > 0 && document.visibilityState === 'visible' && Date.now() - active < 120_000) void api.post('/study/heartbeat', { skill: area, seconds }).catch(() => {})
    }
    const timer = setInterval(send, 30_000)
    const visible = () => { since = Date.now() }
    document.addEventListener('visibilitychange', visible)
    return () => {
      send()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', visible)
      for (const event of events) document.removeEventListener(event, touch, { capture: true })
    }
  }, [area])
}

export function useDebounced<T>(value: T, delay = 250) {
  const [current, setCurrent] = useState(value)
  useEffect(() => { const t = setTimeout(() => setCurrent(value), delay); return () => clearTimeout(t) }, [value, delay])
  return current
}
