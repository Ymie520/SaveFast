import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

interface CardProps { children: ReactNode; className?: string; innerClassName?: string; interactive?: boolean; plain?: boolean }

export function Card({ children, className, innerClassName, interactive = false }: CardProps) {
  return <div className={cn('rounded-xl border border-border bg-surface shadow-sm transition duration-200', interactive && 'hover:-translate-y-0.5 hover:border-border-strong', className)}>
    <div className={cn('rounded-xl bg-surface p-5', innerClassName)}>{children}</div>
  </div>
}

export function SectionHeading({ eyebrow, title, subtitle, className, align = 'center' }: { eyebrow?: string; title: ReactNode; subtitle?: ReactNode; className?: string; align?: 'center' | 'left' }) {
  return <div className={cn('max-w-2xl', align === 'center' ? 'mx-auto text-center' : 'text-left', className)}>
    {eyebrow && <p className="mb-2 text-xs font-medium tracking-wide text-brand uppercase">{eyebrow}</p>}
    <h2 className="text-2xl font-bold text-primary sm:text-3xl">{title}</h2>
    {subtitle && <p className="mt-3 text-sm leading-relaxed text-secondary sm:text-base">{subtitle}</p>}
  </div>
}
