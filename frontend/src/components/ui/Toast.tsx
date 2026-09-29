/**
 * Toast 通知组件。
 *
 * 右下角弹出，bg-elevated + 描边，左侧有状态色竖条。
 * 3 秒自动消失，可手动关闭（见 `docs/开发文档.md` 第三部分「组件规范」）。
 *
 * 用 Context + Provider 的形式提供，避免引入额外状态库。
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import { cn } from '@/lib/cn'

type ToastTone = 'success' | 'error' | 'info'

interface ToastItem {
  id: number
  message: string
  tone: ToastTone
}

interface ToastContextValue {
  show: (message: string, tone?: ToastTone) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

const TONE_BAR: Record<ToastTone, string> = {
  success: 'bg-accent',
  error: 'bg-danger',
  info: 'bg-brand',
}

const AUTO_DISMISS_MS = 3000

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(1)
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>())

  const remove = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id))
    const timer = timers.current.get(id)
    if (timer) {
      clearTimeout(timer)
      timers.current.delete(id)
    }
  }, [])

  const show = useCallback(
    (message: string, tone: ToastTone = 'info') => {
      const id = nextId.current++
      setItems((prev) => [...prev, { id, message, tone }])
      const timer = setTimeout(() => remove(id), AUTO_DISMISS_MS)
      timers.current.set(id, timer)
    },
    [remove],
  )

  // 卸载时清掉所有待触发的定时器，避免内存泄漏
  useEffect(() => {
    const map = timers.current
    return () => {
      map.forEach((timer) => clearTimeout(timer))
      map.clear()
    }
  }, [])

  const value = useMemo(() => ({ show }), [show])

  return (
    <ToastContext.Provider value={value}>
      {children}

      <div
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2"
        role="status"
        aria-live="polite"
      >
        {items.map((item) => (
          <div
            key={item.id}
            className={cn(
              'pointer-events-auto flex items-stretch gap-3 overflow-hidden rounded-xl',
              'border border-border bg-elevated shadow-lg',
              'animate-in',
            )}
          >
            <span className={cn('w-1 shrink-0', TONE_BAR[item.tone])} />
            <p className="flex-1 py-3 text-sm text-primary">{item.message}</p>
            <button
              type="button"
              onClick={() => remove(item.id)}
              className="px-3 text-muted transition-colors duration-200 hover:text-primary"
              aria-label="关闭提示"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

/** 获取 toast 展示函数。必须在 ToastProvider 内部使用。 */
export function useToast(): ToastContextValue {
  const context = useContext(ToastContext)
  if (!context) {
    throw new Error('useToast 必须在 ToastProvider 内部使用')
  }
  return context
}
