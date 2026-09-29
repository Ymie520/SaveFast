/**
 * 入场动画 hook。
 *
 * 用 IntersectionObserver 在元素首次进入视口时触发一次淡入上移，
 * 回滚不重播（见 `docs/开发文档.md` 第三部分「响应式要求」）。
 *
 * 实现上返回一个 ref 与一个 data-reveal 状态值：
 *   - 初始 pending（不可见）
 *   - 进入视口后 shown（播放过渡到可见）
 * 不使用 framer-motion，纯 CSS 过渡。
 */

import { useEffect, useRef, useState, type RefObject } from 'react'

export type RevealState = 'pending' | 'shown'

interface UseRevealOptions {
  /** 触发阈值，0.15 表示元素露出 15% 即触发 */
  threshold?: number
  /** 根边距，提前一点触发让动画更自然 */
  rootMargin?: string
}

/**
 * 返回 [ref, state]。把 ref 挂到目标元素，把 state 写到 data-reveal 属性上。
 *
 * 若环境不支持 IntersectionObserver（极老浏览器），直接返回 shown，保证内容可见。
 */
export function useReveal<T extends HTMLElement = HTMLDivElement>(
  options: UseRevealOptions = {},
): [RefObject<T | null>, RevealState] {
  const { threshold = 0.15, rootMargin = '0px 0px -60px 0px' } = options
  const ref = useRef<T | null>(null)
  const [state, setState] = useState<RevealState>(() =>
    typeof IntersectionObserver === 'undefined' ? 'shown' : 'pending',
  )

  useEffect(() => {
    if (state === 'shown') {
      return
    }

    const element = ref.current
    if (!element) {
      return
    }

    if (typeof IntersectionObserver === 'undefined') {
      setState('shown')
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setState('shown')
            // 只触发一次，触发后立即断开
            observer.disconnect()
            return
          }
        }
      },
      { threshold, rootMargin },
    )

    observer.observe(element)
    return () => observer.disconnect()
  }, [state, threshold, rootMargin])

  return [ref, state]
}

/**
 * 数字递增动画：进入视口后从 0 递增到目标值。
 *
 * 用 requestAnimationFrame 配合 easeOutExpo 缓动，时长 1.2 秒。
 * 同样只在首次可见时播放一次。
 */
export function useCountUp(target: number, durationMs = 1200): [RefObject<HTMLSpanElement | null>, number] {
  const ref = useRef<HTMLSpanElement | null>(null)
  const [value, setValue] = useState(0)
  const started = useRef(false)

  useEffect(() => {
    const element = ref.current
    if (!element || started.current) {
      return
    }

    if (typeof IntersectionObserver === 'undefined') {
      started.current = true
      setValue(target)
      return
    }

    let frameId = 0

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting || started.current) {
            continue
          }
          started.current = true
          observer.disconnect()

          const start = performance.now()
          const step = (now: number) => {
            const progress = Math.min((now - start) / durationMs, 1)
            // easeOutExpo：起步快、结尾慢，数字滚动看起来更自然
            const eased = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress)
            setValue(Math.round(target * eased))
            if (progress < 1) {
              frameId = requestAnimationFrame(step)
            }
          }
          frameId = requestAnimationFrame(step)
          return
        }
      },
      { threshold: 0.4 },
    )

    observer.observe(element)
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frameId)
    }
  }, [target, durationMs])

  return [ref, value]
}
