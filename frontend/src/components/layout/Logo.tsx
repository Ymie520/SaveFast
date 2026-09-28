/**
 * 品牌标识：Vid 用紫、Grab 用青。
 *
 * 对应 bibigpt 的 Bibi(pink) + GPT(blue) 双色字手法。
 */

import { Link } from 'react-router-dom'

import { cn } from '@/lib/cn'

export function Logo({ className, to = '/' }: { className?: string; to?: string }) {
  return (
    <Link
      to={to}
      className={cn('group inline-flex items-center gap-2', className)}
      aria-label="VidGrab 首页"
    >
      <span
        className={cn(
          'flex size-8 shrink-0 items-center justify-center rounded-lg',
          'bg-gradient-to-br from-brand to-accent',
          'transition-transform duration-200 group-hover:scale-105',
        )}
        aria-hidden="true"
      >
        <svg viewBox="0 0 24 24" className="size-4 text-canvas" fill="currentColor">
          {/* 向下的箭头 + 托盘，表达「下载」 */}
          <path d="M12 2a1 1 0 0 1 1 1v8.586l2.293-2.293a1 1 0 1 1 1.414 1.414l-4 4a1 1 0 0 1-1.414 0l-4-4a1 1 0 1 1 1.414-1.414L11 11.586V3a1 1 0 0 1 1-1Z" />
          <path d="M4 15a1 1 0 0 1 1 1v2a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-2a1 1 0 1 1 2 0v2a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-2a1 1 0 0 1 1-1Z" />
        </svg>
      </span>

      <span className="text-lg font-bold tracking-tight">
        <span className="text-brand-light">Vid</span>
        <span className="text-accent">Grab</span>
      </span>
    </Link>
  )
}
