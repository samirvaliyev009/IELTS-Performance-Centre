import { useQueryClient } from '@tanstack/react-query'
import { BarChart3, BookA, BookOpenText, CalendarDays, GraduationCap, Headphones, LayoutDashboard, LogOut, Menu, Mic, Moon, PenLine, Settings, SpellCheck, Sun, X } from 'lucide-react'
import { Dialog as D, DropdownMenu as M } from 'radix-ui'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { toast } from 'sonner'
import { api, message } from '@/lib/api'
import { FocusContext, useHealth, useSettings, useStudyTime, useUser } from '@/lib/hooks'
import type { User } from '@/lib/types'
import { cn, isoDay, toDate } from '@/lib/utils'
import { LookupProvider } from './lookup'
import { Button } from './ui'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/speaking', label: 'Speaking', icon: Mic },
  { to: '/writing', label: 'Writing', icon: PenLine },
  { to: '/listening', label: 'Listening', icon: Headphones },
  { to: '/reading', label: 'Reading', icon: BookOpenText },
  { to: '/vocabulary', label: 'Vocabulary', icon: BookA },
  { to: '/grammar', label: 'Grammar', icon: SpellCheck },
  { to: '/mock-exams', label: 'Mock Exams', icon: GraduationCap },
  { to: '/planner', label: 'Study Planner', icon: CalendarDays },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const Nav = ({ onGo }: { onGo?: () => void }) => (
  <nav aria-label="Main" className="space-y-0.5">
    {NAV.map(({ to, label, icon: Icon }) => (
      <NavLink key={to} to={to} end={to === '/'} onClick={onGo} className={({ isActive }) => cn('flex min-h-10 items-center gap-3 rounded-lg px-3 font-semibold transition-colors', isActive ? 'bg-accent-soft text-accent-text' : 'text-muted hover:bg-sunken hover:text-ink')}>
        <Icon className="size-[1.2rem]" strokeWidth={2} aria-hidden />{label}
      </NavLink>
    ))}
  </nav>
)

export function Brand() {
  const { data } = useHealth()
  return <span className="flex min-w-0 items-center gap-2.5"><img src="/icon.svg" alt="" className="size-8 shrink-0" /><span className="text-sm leading-tight font-semibold sm:text-base">{data?.application ?? 'IELTS Performance Centre'}</span><span className="tnum shrink-0 rounded-md bg-sunken px-1.5 py-0.5 text-[0.8125rem] text-muted">v{data?.version ?? '…'}</span></span>
}

export function Shell() {
  useStudyTime()
  const client = useQueryClient()
  const { pathname, hash } = useLocation()
  const { data: user } = useUser()
  const { data: settings } = useSettings()
  const [focus, setFocus] = useState(false)
  const [menu, setMenu] = useState(false)
  useEffect(() => { if (!hash) window.scrollTo(0, 0) }, [pathname, hash])
  const dark = document.documentElement.classList.contains('dark')
  const [, redraw] = useState(0)
  const toggle = async () => {
    const theme = dark ? 'light' : 'dark'
    client.setQueryData<User | null>(['me'], (u) => (u ? { ...u, theme } : u))
    setTimeout(() => redraw((n) => n + 1))
    client.setQueryData(['settings'], await api.patch('/settings', { theme }))
  }
  // a full reload also removes the data of this account from memory
  const logout = async () => { try { await api.post('/auth/logout'); window.location.assign('/') } catch (e) { toast.error(message(e)) } }
  const days = settings?.exam_date ? Math.round((toDate(settings.exam_date).getTime() - toDate(isoDay(new Date())).getTime()) / 86_400_000) : null
  return (
    <LookupProvider>
      <FocusContext value={setFocus}>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-60 focus:rounded-lg focus:bg-raised focus:px-4 focus:py-2">Skip to content</a>
        <header className="sticky top-0 z-30 flex h-15 items-center gap-3 border-b bg-surface px-4 lg:px-6">
          {!focus && (
            <D.Root open={menu} onOpenChange={setMenu}>
              <D.Trigger asChild><Button variant="ghost" size="icon" className="-ml-2 lg:hidden" aria-label="Open menu"><Menu /></Button></D.Trigger>
              <D.Portal>
                <D.Overlay className="anim-appear fixed inset-0 z-40 bg-black/45 lg:hidden" />
                <D.Content aria-describedby={undefined} className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] overflow-y-auto border-r bg-raised p-4 lg:hidden">
                  <div className="mb-3 flex items-center justify-between"><D.Title className="px-3 text-lg font-semibold">Menu</D.Title><D.Close asChild><Button variant="ghost" size="icon" aria-label="Close menu"><X /></Button></D.Close></div>
                  <Nav onGo={() => setMenu(false)} />
                </D.Content>
              </D.Portal>
            </D.Root>
          )}
          {focus ? <Brand /> : <Link to="/" className="min-w-0"><Brand /></Link>}
          <div className="ml-auto flex shrink-0 items-center gap-1">
            {days !== null && days >= 0 && !focus && <Link to="/planner" className="tnum mr-2 hidden text-sm text-muted hover:text-ink sm:block">{days === 0 ? 'Your exam is today' : <><strong className="text-ink">{days}</strong> {days === 1 ? 'day' : 'days'} to your exam</>}</Link>}
            <Button variant="ghost" size="icon" onClick={() => void toggle()} aria-label={dark ? 'Use light theme' : 'Use dark theme'}>{dark ? <Sun /> : <Moon />}</Button>
            {!focus && (
              <M.Root>
                <M.Trigger asChild><button type="button" className="ml-1 grid size-9 place-items-center rounded-full bg-accent font-semibold text-accent-ink" aria-label={`Account: ${user?.display_name}`}>{user?.display_name.slice(0, 1).toUpperCase()}</button></M.Trigger>
                <M.Portal>
                  <M.Content align="end" sideOffset={6} className="anim-appear z-50 min-w-48 rounded-lg border bg-raised p-1 shadow-lg">
                    <M.Label className="px-3 py-2 text-sm text-muted">Signed in as <strong className="text-ink">{user?.display_name}</strong></M.Label>
                    <M.Item asChild><Link to="/settings" className="flex items-center gap-2 rounded-md px-3 py-2 outline-none data-highlighted:bg-sunken"><Settings className="size-4" aria-hidden />Settings</Link></M.Item>
                    <M.Item onSelect={() => void logout()} className="flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 outline-none data-highlighted:bg-sunken"><LogOut className="size-4" aria-hidden />Sign out</M.Item>
                  </M.Content>
                </M.Portal>
              </M.Root>
            )}
          </div>
        </header>
        <div className={cn(!focus && 'lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]')}>
          {!focus && <aside className="sticky top-15 hidden h-[calc(100dvh-3.75rem)] overflow-y-auto border-r bg-surface p-3 lg:block"><Nav /></aside>}
          <main id="main" tabIndex={-1} className={cn('mx-auto w-full min-w-0 px-4 py-6 outline-none sm:px-6 lg:py-8', focus ? 'max-w-[100rem]' : 'max-w-[82rem]')}><Outlet /></main>
        </div>
      </FocusContext>
    </LookupProvider>
  )
}
