import { cva, type VariantProps } from 'class-variance-authority'
import { Check, ChevronDown, Info, Loader2, TriangleAlert, X } from 'lucide-react'
import { AlertDialog, Dialog as D, Progress as P, Select as S, Switch as Sw, Tabs as T, Tooltip as Tip } from 'radix-ui'
import { useId, useState, type ComponentProps, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { message } from '@/lib/api'
import type { SaveState } from '@/lib/hooks'
import { cn } from '@/lib/utils'

/* ---------------------------------------------------------------- buttons */
const button = cva('inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-semibold whitespace-nowrap transition-colors disabled:opacity-50 [&_svg]:size-[1.1em] [&_svg]:shrink-0', {
  variants: {
    variant: {
      primary: 'bg-accent text-accent-ink hover:opacity-90',
      outline: 'border border-line-strong bg-surface text-ink hover:bg-sunken',
      soft: 'bg-accent-soft text-accent-text hover:brightness-97 dark:hover:brightness-125',
      ghost: 'text-muted hover:bg-sunken hover:text-ink',
      danger: 'bg-bad text-white hover:opacity-90 dark:text-[#2a0e0c]',
      quiet: 'text-accent-text underline-offset-4 hover:underline',
    },
    size: { sm: 'h-9 px-3 text-sm', md: 'h-10 px-4 text-[0.95rem]', lg: 'h-12 px-6 text-base', icon: 'size-10', iconSm: 'size-9', text: 'h-auto p-0 text-sm' },
  },
  defaultVariants: { variant: 'primary', size: 'md' },
})
type ButtonProps = ComponentProps<'button'> & VariantProps<typeof button> & { busy?: boolean }
export function Button({ className, variant, size, busy, children, disabled, type = 'button', ...props }: ButtonProps) {
  return <button type={type} className={cn(button({ variant, size }), className)} disabled={disabled || busy} aria-busy={busy || undefined} {...props}>{busy && <Loader2 className="animate-spin" aria-hidden />}{children}</button>
}
export function LinkButton({ className, variant, size, ...props }: ComponentProps<typeof Link> & VariantProps<typeof button>) {
  return <Link className={cn(button({ variant, size }), className)} {...props} />
}

/* ------------------------------------------------------------- containers */
export const Card = ({ className, ...props }: ComponentProps<'section'>) => <section className={cn('min-w-0 rounded-card border bg-surface p-5', className)} {...props} />
export function CardHead({ title, note, children, className }: { title: ReactNode; note?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div className={cn('mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-2', className)}>
      <div className="min-w-0"><h2 className="text-lg leading-snug font-semibold">{title}</h2>{note && <p className="mt-0.5 text-sm text-muted">{note}</p>}</div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}
export function PageHead({ title, note, children, back }: { title: ReactNode; note?: ReactNode; children?: ReactNode; back?: { to: string; label: string } }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 max-w-3xl">
        {back && <Link to={back.to} className="mb-1 inline-block text-sm font-semibold text-accent-text underline-offset-4 hover:underline">← {back.label}</Link>}
        <h1 className="text-[1.75rem] leading-tight font-semibold tracking-tight">{title}</h1>
        {note && <p className="mt-1 text-muted">{note}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  )
}

const tones = { neutral: 'bg-sunken text-muted', accent: 'bg-accent-soft text-accent-text', good: 'bg-good-soft text-good', warn: 'bg-warn-soft text-warn', bad: 'bg-bad-soft text-bad' }
export type Tone = keyof typeof tones
export const Badge = ({ tone = 'neutral', className, ...props }: ComponentProps<'span'> & { tone?: Tone }) => <span className={cn('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[0.8125rem] leading-5 font-semibold whitespace-nowrap', tones[tone], className)} {...props} />

export function Notice({ tone = 'neutral', title, children, className }: { tone?: Tone; title?: ReactNode; children?: ReactNode; className?: string }) {
  const Icon = tone === 'bad' || tone === 'warn' ? TriangleAlert : tone === 'good' ? Check : Info
  return (
    <div role={tone === 'bad' ? 'alert' : undefined} className={cn('flex gap-3 rounded-lg px-4 py-3 text-[0.95rem]', tones[tone], className)}>
      <Icon className="mt-0.5 size-[1.15rem] shrink-0" aria-hidden />
      <div className="min-w-0 text-ink">{title && <p className="font-semibold">{title}</p>}{children}</div>
    </div>
  )
}
export function NotConfigured({ what }: { what: string }) {
  return <Notice title="AI service not configured">{what} needs an AI service. You can add your own API key in <Link to="/settings#ai" className="font-semibold text-accent-text underline underline-offset-4">Settings</Link>. Everything else works without it.</Notice>
}
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="flex flex-col items-start gap-1 rounded-card border border-dashed border-line-strong px-6 py-8"><p className="text-lg font-semibold">{title}</p>{children && <div className="max-w-prose text-muted">{children}</div>}{action && <div className="mt-3">{action}</div>}</div>
}
export const Spinner = ({ label: text = 'Loading' }: { label?: string }) => <p className="flex items-center gap-3 py-10 text-muted" role="status"><Loader2 className="size-5 animate-spin" aria-hidden />{text}…</p>
export function Loaded<T>({ of, children }: { of: { data: T | undefined; error: unknown; isPending: boolean; refetch: () => unknown }; children: (data: T) => ReactNode }) {
  if (of.data !== undefined) return <>{children(of.data)}</>
  if (of.error) return <Notice tone="bad" title="This page could not be loaded">{message(of.error)} <Button variant="quiet" size="text" onClick={() => void of.refetch()}>Try again</Button></Notice>
  return <Spinner />
}

/* ------------------------------------------------------------------ forms */
export const control = 'w-full rounded-lg border border-line-strong bg-surface px-3 text-ink placeholder:text-faint focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-accent-text disabled:opacity-60'
export const Input = ({ className, ...props }: ComponentProps<'input'>) => <input className={cn(control, 'h-10', className)} {...props} />
export const Textarea = ({ className, ...props }: ComponentProps<'textarea'>) => <textarea className={cn(control, 'min-h-24 py-2 leading-relaxed', className)} {...props} />
export function Field({ label, hint, children, className }: { label: ReactNode; hint?: ReactNode; children: (id: string) => ReactNode; className?: string }) {
  const id = useId()
  return <div className={cn('min-w-0', className)}><label htmlFor={id} className="mb-1 block text-sm font-semibold">{label}</label>{children(id)}{hint && <p className="mt-1 text-sm text-muted">{hint}</p>}</div>
}
export interface Option { value: string; label: string }
const NONE = '__none__' // Radix does not allow an empty value
export function Select({ value, onChange, options, id, className, disabled, ...rest }: { value: string; onChange: (value: string) => void; options: Option[]; id?: string; className?: string; disabled?: boolean; 'aria-label'?: string }) {
  return (
    <S.Root value={value || NONE} onValueChange={(v) => onChange(v === NONE ? '' : v)} disabled={disabled}>
      <S.Trigger id={id} aria-label={rest['aria-label']} className={cn(control, 'inline-flex h-10 items-center justify-between gap-2 text-left', className)}><span className="truncate"><S.Value /></span><ChevronDown className="size-4 shrink-0 text-muted" aria-hidden /></S.Trigger>
      <S.Portal>
        <S.Content position="popper" sideOffset={4} className="anim-appear z-60 max-h-(--radix-select-content-available-height) min-w-(--radix-select-trigger-width) overflow-hidden rounded-lg border bg-raised shadow-lg">
          <S.Viewport className="p-1">
            {options.map((o) => (
              <S.Item key={o.value} value={o.value || NONE} className="relative flex cursor-pointer items-center rounded-md py-2 pr-8 pl-3 text-[0.95rem] outline-none data-highlighted:bg-sunken">
                <S.ItemText>{o.label}</S.ItemText><S.ItemIndicator className="absolute right-2"><Check className="size-4" /></S.ItemIndicator>
              </S.Item>
            ))}
          </S.Viewport>
        </S.Content>
      </S.Portal>
    </S.Root>
  )
}
export function Switch({ checked, onChange, label, hint }: { checked: boolean; onChange: (value: boolean) => void; label: string; hint?: string }) {
  const id = useId()
  return (
    <div className="flex items-start justify-between gap-4">
      <label htmlFor={id} className="min-w-0 cursor-pointer"><span className="font-semibold">{label}</span>{hint && <span className="block text-sm text-muted">{hint}</span>}</label>
      <Sw.Root id={id} checked={checked} onCheckedChange={onChange} className="relative mt-0.5 h-6 w-11 shrink-0 rounded-full bg-line-strong transition-colors data-[state=checked]:bg-accent">
        <Sw.Thumb className="block size-5 translate-x-0.5 rounded-full bg-white shadow transition-transform data-[state=checked]:translate-x-[1.375rem] dark:data-[state=checked]:bg-accent-ink" />
      </Sw.Root>
    </div>
  )
}
/** One choice out of a few, all visible. */
export function Segmented({ value, onChange, options, label, className }: { value: string; onChange: (value: string) => void; options: Option[]; label: string; className?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className={cn('inline-flex max-w-full flex-wrap gap-1 rounded-lg bg-sunken p-1', className)}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cn('min-h-8 rounded-md px-3 text-sm font-semibold transition-colors', value === o.value ? 'bg-surface text-ink shadow-sm' : 'text-muted hover:text-ink')}>{o.label}</button>
      ))}
    </div>
  )
}

/* ---------------------------------------------------------------- overlays */
export function Dialog({ open, onClose, title, description, children, wide }: { open: boolean; onClose: () => void; title: ReactNode; description?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <D.Root open={open} onOpenChange={(v) => { if (!v) onClose() }}>
      <D.Portal>
        <D.Overlay className="anim-appear fixed inset-0 z-50 bg-black/45" />
        <D.Content {...(description ? {} : { 'aria-describedby': undefined })} className={cn('fixed top-1/2 left-1/2 z-50 max-h-[92dvh] w-[calc(100vw-1.5rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border bg-raised p-6 shadow-2xl', wide ? 'max-w-3xl' : 'max-w-lg')}>
          <D.Title className="pr-10 text-xl leading-snug font-semibold">{title}</D.Title>
          {description && <D.Description className="mt-1 text-muted">{description}</D.Description>}
          <div className="mt-4">{children}</div>
          <D.Close asChild><Button variant="ghost" size="iconSm" className="absolute top-4 right-4" aria-label="Close"><X /></Button></D.Close>
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}
/** Asks before anything is deleted, replaced or handed in. With `typed`, the word must be written first. */
export function Confirm({ trigger, title, children, action, onConfirm, danger, typed }: { trigger: ReactNode; title: string; children?: ReactNode; action: string; onConfirm: () => unknown; danger?: boolean; typed?: string }) {
  const [text, setText] = useState('')
  return (
    <AlertDialog.Root onOpenChange={() => setText('')}>
      <AlertDialog.Trigger asChild>{trigger}</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="anim-appear fixed inset-0 z-50 bg-black/45" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 w-[calc(100vw-1.5rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border bg-raised p-6 shadow-2xl">
          <AlertDialog.Title className="text-xl leading-snug font-semibold">{title}</AlertDialog.Title>
          <AlertDialog.Description asChild><div className="mt-2 text-muted">{children}</div></AlertDialog.Description>
          {typed && <Field className="mt-4" label={<>Type <span className="tracking-wide">{typed}</span> to confirm</>}>{(id) => <Input id={id} value={text} autoComplete="off" onChange={(e) => setText(e.target.value)} />}</Field>}
          <div className="mt-6 flex flex-wrap justify-end gap-2">
            <AlertDialog.Cancel asChild><Button variant="outline">Cancel</Button></AlertDialog.Cancel>
            <AlertDialog.Action asChild><Button variant={danger ? 'danger' : 'primary'} disabled={typed !== undefined && text !== typed} onClick={() => void onConfirm()}>{action}</Button></AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
export function Hint({ text, children }: { text: ReactNode; children: ReactNode }) {
  return <Tip.Root><Tip.Trigger asChild>{children}</Tip.Trigger><Tip.Portal><Tip.Content sideOffset={6} collisionPadding={8} className="anim-appear z-60 max-w-xs rounded-lg bg-ink px-3 py-2 text-sm text-bg shadow-lg">{text}</Tip.Content></Tip.Portal></Tip.Root>
}

/* ------------------------------------------------------------- navigation */
/** With `print`, every tab appears on paper, each under its own heading. */
export function Tabs({ items, value, onChange, defaultValue, className, print }: { items: { value: string; label: ReactNode; content: ReactNode }[]; value?: string; onChange?: (value: string) => void; defaultValue?: string; className?: string; print?: boolean }) {
  return (
    <T.Root value={value} onValueChange={onChange} defaultValue={defaultValue ?? (value === undefined ? items[0]?.value : undefined)} className={className}>
      <T.List className="mb-5 flex print:hidden gap-x-5 overflow-x-auto border-b">
        {items.map((i) => <T.Trigger key={i.value} value={i.value} className="-mb-px border-b-2 border-transparent px-0.5 py-2.5 font-semibold whitespace-nowrap text-muted hover:text-ink data-[state=active]:border-accent-text data-[state=active]:text-ink">{i.label}</T.Trigger>)}
      </T.List>
      {items.map((i) => <T.Content key={i.value} value={i.value} tabIndex={-1} forceMount={print || undefined} className={cn('outline-none', print && 'data-[state=inactive]:hidden print:mb-6 print:data-[state=inactive]:block')}>{print && <h2 className="mb-3 hidden text-xl font-semibold print:block">{i.label}</h2>}{i.content}</T.Content>)}
    </T.Root>
  )
}
export function Progress({ value, max = 100, label, className, tone }: { value: number; max?: number; label: string; className?: string; tone?: string }) {
  const share = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0
  return <P.Root value={share} aria-label={label} className={cn('h-2 overflow-hidden rounded-full bg-sunken', className)}><P.Indicator className={cn('h-full rounded-full transition-[width]', tone ?? 'bg-accent')} style={{ width: `${share}%` }} /></P.Root>
}
export function Pager({ total, offset, limit, onChange }: { total: number; offset: number; limit: number; onChange: (offset: number) => void }) {
  if (total <= limit) return null
  return (
    <nav className="mt-4 flex items-center justify-between gap-3 text-sm text-muted" aria-label="Pages">
      <span className="tnum">{offset + 1}–{Math.min(total, offset + limit)} of {total}</span>
      <span className="flex gap-2"><Button variant="outline" size="sm" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>Previous</Button><Button variant="outline" size="sm" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>Next</Button></span>
    </nav>
  )
}
export function SaveStatus({ state, problem }: { state: SaveState; problem?: string }) {
  return <span role="status" className={cn('text-sm', state === 'error' ? 'font-semibold text-bad' : 'text-muted')}>{state === 'saved' ? 'Saved' : state === 'saving' ? 'Saving…' : state === 'unsaved' ? 'Editing…' : `Not saved: ${problem}`}</span>
}
