import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Brand } from '@/components/layout'
import { Button, Field, Input, Loaded, Notice } from '@/components/ui'
import { api, message } from '@/lib/api'
import { usePageTitle } from '@/lib/hooks'
import type { User } from '@/lib/types'

export function AuthPage() {
  const status = useQuery({ queryKey: ['auth-status'], queryFn: () => api.get<{ has_users: boolean }>('/auth/status') })
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="flex flex-col px-6 py-6 sm:px-12">
        <Brand />
        <div className="my-auto w-full max-w-sm self-center py-10"><Loaded of={status}>{(s) => <Form first={!s.has_users} />}</Loaded></div>
        <p className="text-sm text-muted">Your account and all your work stay on this computer.</p>
      </div>
      <div className="hidden bg-[#14406b] text-white lg:flex lg:flex-col lg:justify-center lg:px-16">
        <p className="max-w-md font-serif text-4xl leading-tight">Practise every part of the exam. See exactly what moves your band.</p>
        <svg viewBox="0 0 420 170" className="mt-12 w-full max-w-md" aria-hidden>
          {[0, 1, 2, 3].map((i) => <line key={i} x1="0" x2="420" y1={20 + i * 45} y2={20 + i * 45} stroke="#fff" strokeOpacity="0.16" />)}
          <line x1="0" x2="420" y1="42" y2="42" stroke="#fff" strokeOpacity="0.75" strokeDasharray="6 5" /><text x="0" y="33" fill="#fff" fontSize="14">Your target</text>
          <polyline points="6,152 74,136 142,140 210,108 278,96 346,70 414,45" fill="none" stroke="#fff" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
          <circle cx="414" cy="45" r="6" fill="#fff" />
        </svg>
      </div>
    </div>
  )
}

function Form({ first }: { first: boolean }) {
  const client = useQueryClient()
  const [create, setCreate] = useState(first)
  const [values, setValues] = useState({ username: '', display_name: '', password: '', repeat: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  usePageTitle(create ? 'Create account' : 'Sign in')
  useEffect(() => setError(''), [create])
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) => setValues({ ...values, [key]: e.target.value })
  const submit = async () => {
    if (create && values.password !== values.repeat) { setError('The two passwords are different.'); return }
    setBusy(true); setError('')
    try {
      const user = await api.post<User>(create ? '/auth/register' : '/auth/login', create ? { username: values.username, display_name: values.display_name, password: values.password } : { username: values.username, password: values.password })
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
      client.setQueryData(['me'], user)
      void client.invalidateQueries({ queryKey: ['me'] })
    } catch (e) { setError(message(e)); setBusy(false) }
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit() }} className="space-y-4">
      <div><h1 className="text-3xl font-semibold tracking-tight">{create ? 'Create your account' : 'Sign in'}</h1>{create && <p className="mt-1 text-muted">The account exists only on this computer. No email address is needed.</p>}</div>
      {create && <Field label="Your name">{(id) => <Input id={id} value={values.display_name} onChange={set('display_name')} required maxLength={80} autoFocus autoComplete="name" />}</Field>}
      <Field label="Username" hint={create ? 'Letters, numbers, dots, dashes and underscores' : undefined}>{(id) => <Input id={id} value={values.username} onChange={set('username')} required autoFocus={!create} autoComplete="username" autoCapitalize="none" spellCheck={false} />}</Field>
      <Field label="Password" hint={create ? 'At least 8 characters' : undefined}>{(id) => <Input id={id} type="password" value={values.password} onChange={set('password')} required minLength={create ? 8 : undefined} autoComplete={create ? 'new-password' : 'current-password'} />}</Field>
      {create && <Field label="Repeat password">{(id) => <Input id={id} type="password" value={values.repeat} onChange={set('repeat')} required autoComplete="new-password" />}</Field>}
      {error && <Notice tone="bad">{error}</Notice>}
      <Button type="submit" size="lg" className="w-full" busy={busy}>{create ? 'Create account' : 'Sign in'}</Button>
      <p className="text-sm text-muted">{create ? (first ? 'Moved from another computer? Create an account first, then restore your backup in Settings.' : <>Already registered? <Button variant="quiet" size="text" onClick={() => setCreate(false)}>Sign in</Button></>) : <>New here? <Button variant="quiet" size="text" onClick={() => setCreate(true)}>Create an account</Button><span className="mt-2 block">Forgot your password? Close the application and run reset-password.bat.</span></>}</p>
    </form>
  )
}
