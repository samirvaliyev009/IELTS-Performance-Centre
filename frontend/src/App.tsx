import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { Tooltip } from 'radix-ui'
import { lazy, Suspense, useEffect, type ComponentType } from 'react'
import { createBrowserRouter, Link, Navigate, RouterProvider, useRouteError } from 'react-router-dom'
import { Toaster } from 'sonner'
import { Shell } from '@/components/layout'
import { Button, Empty, Notice, Spinner } from '@/components/ui'
import { ApiError, message } from '@/lib/api'
import { usePageTitle, useTheme, useUser } from '@/lib/hooks'
import { AuthPage } from '@/pages/auth'

const page = (load: () => Promise<Record<string, any>>, name: string) => lazy<ComponentType<any>>(async () => ({ default: (await load())[name] }))
const speaking = () => import('@/pages/speaking')
const writing = () => import('@/pages/writing')
const tests = () => import('@/pages/tests')
const words = () => import('@/pages/vocabulary')
const grammar = () => import('@/pages/grammar')
const mocks = () => import('@/pages/mocks')
const Dashboard = page(() => import('@/pages/dashboard'), 'DashboardPage')
const Speaking = page(speaking, 'SpeakingPage'), Part1 = page(speaking, 'Part1Page'), CueCards = page(speaking, 'CueCardsPage'), Part2 = page(speaking, 'Part2Page'), Part3 = page(speaking, 'Part3Page'), SpeakingAnswer = page(speaking, 'SpeakingAnswerPage'), Pronunciation = page(speaking, 'PronunciationPage')
const Writing = page(writing, 'WritingPage'), WritingTasks = page(writing, 'WritingTasksPage'), WritingAnswer = page(writing, 'WritingAnswerPage'), WritingHistory = page(writing, 'WritingHistoryPage')
const Tests = page(tests, 'TestsPage'), Attempt = page(tests, 'AttemptPage')
const Vocabulary = page(words, 'VocabularyPage'), Practice = page(words, 'PracticePage')
const Grammar = page(grammar, 'GrammarPage'), GrammarTopic = page(grammar, 'GrammarTopicPage'), GrammarErrors = page(grammar, 'GrammarErrorsPage')
const Mocks = page(mocks, 'MocksPage'), Mock = page(mocks, 'MockPage')
const Planner = page(() => import('@/pages/planner'), 'PlannerPage')
const Analytics = page(() => import('@/pages/analytics'), 'AnalyticsPage')
const Settings = page(() => import('@/pages/settings'), 'SettingsPage')

function Missing() {
  usePageTitle('Page not found')
  return <Empty title="This page does not exist" action={<Link to="/" className="font-semibold text-accent-text underline underline-offset-4">Go to the dashboard</Link>}>The address may be wrong, or the item was deleted.</Empty>
}
function Broken() {
  const error = useRouteError()
  return <div className="mx-auto max-w-lg py-16"><Notice tone="bad" title="This page could not be shown"><p>{message(error)}</p><p>Everything you saved is still there.</p><Button className="mt-3" size="sm" onClick={() => window.location.reload()}>Reload the page</Button></Notice></div>
}
const at = (path: string, node: React.ReactNode) => ({ path, element: <Suspense fallback={<Spinner />}>{node}</Suspense>, errorElement: <Broken /> })
const router = createBrowserRouter([{
  element: <Shell />, errorElement: <Broken />, children: [
    at('/', <Dashboard />),
    at('/speaking', <Speaking />), at('/speaking/part1', <Part1 />), at('/speaking/part2', <CueCards key="2" part={2} />), at('/speaking/part2/:id', <Part2 />), at('/speaking/part3', <CueCards key="3" part={3} />), at('/speaking/part3/:id', <Part3 />), at('/speaking/pronunciation', <Pronunciation />), at('/speaking/answers/:id', <SpeakingAnswer />),
    at('/writing', <Writing />), at('/writing/task1', <WritingTasks key="1" task={1} />), at('/writing/task2', <WritingTasks key="2" task={2} />), at('/writing/history', <WritingHistory />), at('/writing/answers/:id', <WritingAnswer />),
    at('/listening', <Tests key="l" skill="listening" />), at('/listening/attempts/:id', <Attempt key="l" skill="listening" />), at('/reading', <Tests key="r" skill="reading" />), at('/reading/attempts/:id', <Attempt key="r" skill="reading" />),
    at('/vocabulary', <Vocabulary />), at('/vocabulary/practice', <Practice />),
    at('/grammar', <Grammar />), at('/grammar/errors', <GrammarErrors />), at('/grammar/:slug', <GrammarTopic />),
    at('/mock-exams', <Mocks />), at('/mock-exams/:id', <Mock />),
    at('/planner', <Planner />), at('/analytics', <Analytics />), at('/settings', <Settings />),
    { path: '/dashboard', element: <Navigate to="/" replace /> }, { path: '*', element: <Missing /> },
  ],
}])

function Gate() {
  const client = useQueryClient()
  const user = useUser()
  useTheme(user.data?.theme)
  useEffect(() => { const end = () => { client.setQueryData(['me'], null) }; window.addEventListener('session-ended', end); return () => window.removeEventListener('session-ended', end) }, [client])
  if (user.isPending) return <div className="grid min-h-dvh place-items-center"><Spinner label="Starting" /></div>
  if (user.error) return <div className="mx-auto max-w-lg px-4 py-16"><Notice tone="bad" title="The application does not answer"><p>{message(user.error)}</p><p>Run start.bat, then try again.</p><Button size="sm" className="mt-3" onClick={() => void user.refetch()}>Try again</Button></Notice></div>
  return user.data ? <RouterProvider router={router} /> : <AuthPage />
}

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500) }, mutations: { retry: false } } })
export default function App() {
  return (
    <QueryClientProvider client={client}>
      <Tooltip.Provider delayDuration={250}>
        <Gate />
        <Toaster position="bottom-right" toastOptions={{ style: { background: 'var(--raised)', color: 'var(--ink)', border: '1px solid var(--line)', fontFamily: 'inherit', fontSize: '0.95rem' } }} />
      </Tooltip.Provider>
    </QueryClientProvider>
  )
}
