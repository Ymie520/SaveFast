import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'

export interface TabItem<T extends string = string> { id: T; label: string; icon?: ReactNode }

interface TabsProps<T extends string> {
  items: TabItem<T>[]
  active: T
  onChange: (id: T) => void
  className?: string
  centered?: boolean
}

export function Tabs<T extends string>({ items, active, onChange, className, centered = false }: TabsProps<T>) {
  return <div role="tablist" className={cn('flex items-center gap-1 overflow-x-auto', centered && 'justify-center', className)}>
    {items.map((item) => {
      const isActive = item.id === active
      return <button key={item.id} role="tab" type="button" aria-selected={isActive} onClick={() => onChange(item.id)} className={cn('group relative shrink-0 rounded-full px-4 py-2.5 text-sm font-medium transition-colors', isActive ? 'bg-brand/10 text-brand' : 'text-secondary hover:bg-elevated hover:text-primary')}>
        <span className="inline-flex items-center gap-2">{item.icon}{item.label}</span>
      </button>
    })}
  </div>
}
