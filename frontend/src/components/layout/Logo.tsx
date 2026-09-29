import { Link } from 'react-router-dom'
import { cn } from '@/lib/cn'

export function Logo({ className, to = '/' }: { className?: string; to?: string }) {
  return (
    <Link to={to} className={cn('group inline-flex items-center gap-2', className)} aria-label="VidGrab 首页">
      <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-brand text-white transition-transform duration-200 group-hover:scale-105" aria-hidden="true">
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="8" />
          <path d="M12 8v4l2.5 2" />
        </svg>
      </span>
      <span className="text-sm font-bold tracking-tight text-primary">VidGrab</span>
    </Link>
  )
}
