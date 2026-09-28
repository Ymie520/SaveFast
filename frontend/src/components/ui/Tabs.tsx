/**
 * Tab 组件：底部指示条方案。
 *
 * 激活态 text-primary + 下方 2px 紫色指示条，
 * 未激活 text-secondary + 悬停变亮。
 * 指示条用 scaleX 从 0 到 1 的过渡模拟滑入（见 docs/03-设计规范.md 第四节）。
 */

import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

export interface TabItem<T extends string = string> {
  id: T
  label: string
  /** 图标，可选 */
  icon?: ReactNode
}

interface TabsProps<T extends string> {
  items: TabItem<T>[]
  active: T
  onChange: (id: T) => void
  className?: string
  /** 居中排列（用于功能演示区），默认靠左 */
  centered?: boolean
}

export function Tabs<T extends string>({
  items,
  active,
  onChange,
  className,
  centered = false,
}: TabsProps<T>) {
  return (
    <div
      role="tablist"
      className={cn(
        'flex items-center gap-1 overflow-x-auto',
        centered && 'justify-center',
        className,
      )}
    >
      {items.map((item) => {
        const isActive = item.id === active
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(item.id)}
            className={cn(
              'group relative shrink-0 px-4 py-3 text-sm font-medium',
              'transition-colors duration-200',
              isActive ? 'text-primary' : 'text-secondary hover:text-primary',
            )}
          >
            <span className="inline-flex items-center gap-2">
              {item.icon}
              {item.label}
            </span>

            {/* 底部指示条：激活时 scaleX 从 0 展开 */}
            <span
              className={cn(
                'absolute bottom-0 left-2 right-2 h-0.5 origin-left rounded-full bg-brand',
                'transition-transform duration-200',
                isActive ? 'scale-x-100' : 'scale-x-0',
              )}
            />
          </button>
        )
      })}
    </div>
  )
}
