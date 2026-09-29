import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

type Tone = 'brand' | 'accent' | 'danger' | 'warning' | 'neutral'

const TONE_STYLES: Record<Tone, string> = {
  brand: 'bg-brand/10 text-brand border-brand/20',
  accent: 'bg-accent/10 text-accent border-accent/20',
  danger: 'bg-danger/10 text-danger border-danger/20',
  warning: 'bg-warning/10 text-warning border-warning/20',
  neutral: 'bg-elevated text-secondary border-border',
}

interface BadgeProps { children: ReactNode; tone?: Tone; className?: string; dot?: boolean; pulse?: boolean }

export function Badge({ children, tone = 'neutral', className, dot = false, pulse = false }: BadgeProps) {
  return <span className={cn('inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium', TONE_STYLES[tone], className)}>
    {dot && <span className="relative flex size-1.5">{pulse && <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-50" />}<span className="relative inline-flex size-1.5 rounded-full bg-current" /></span>}
    {children}
  </span>
}
