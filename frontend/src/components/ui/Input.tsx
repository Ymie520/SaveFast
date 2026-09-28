/**
 * 输入框组件。
 *
 * 沿用 bibigpt 的尺寸语言，但换成暗紫配色：
 *   h-14 / rounded-xl / bg-inset / border-2
 * 聚焦时 border 变品牌紫 + ring-4 ring-brand/20。
 * 左侧可内嵌图标，图标 absolute left-4，输入框自动加 pl-12。
 */

import type { InputHTMLAttributes, ReactNode, Ref } from 'react'

import { cn } from '@/lib/cn'

interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'size'> {
  /** 转发给内部 input 元素。React 19 中 ref 是普通 prop，无需 forwardRef */
  ref?: Ref<HTMLInputElement>
  /** 左侧内嵌图标 */
  icon?: ReactNode
  /** 右侧内嵌内容，如粘贴按钮 */
  suffix?: ReactNode
  /** 错误态：描边变玫红 */
  invalid?: boolean
  /** 强制聚焦样式，用于需要常驻高亮的场景 */
  alwaysFocused?: boolean
}

export function Input({
  ref,
  icon,
  suffix,
  invalid = false,
  alwaysFocused = false,
  className,
  disabled,
  ...rest
}: InputProps) {
  return (
    <div className="relative w-full">
      {icon && (
        <span
          className={cn(
            'pointer-events-none absolute top-1/2 left-4 z-10 -translate-y-1/2 transition-colors duration-200',
            invalid ? 'text-danger' : 'text-muted',
          )}
          aria-hidden="true"
        >
          {icon}
        </span>
      )}

      <input
        ref={ref}
        disabled={disabled}
        className={cn(
          'h-14 w-full rounded-xl border-2 bg-inset text-base text-primary',
          'placeholder:text-muted',
          'transition-all duration-200 outline-none',
          icon ? 'pl-12' : 'pl-4',
          suffix ? 'pr-28' : 'pr-4',
          invalid
            ? 'border-danger/60 focus:border-danger focus:ring-4 focus:ring-danger/20'
            : cn(
                'border-border focus:border-brand focus:ring-4 focus:ring-brand/20',
                alwaysFocused && 'border-brand ring-4 ring-brand/20',
              ),
          disabled && 'cursor-not-allowed opacity-60',
          className,
        )}
        {...rest}
      />

      {suffix && (
        <span className="absolute top-1/2 right-3 z-10 -translate-y-1/2">{suffix}</span>
      )}
    </div>
  )
}
