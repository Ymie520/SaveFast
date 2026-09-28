/**
 * Hero 区块：标题 + 链接输入框 + 双 CTA。
 *
 * 这是整站的转化入口，输入框必须真正接通后端：
 * 粘贴链接 → POST /api/parse → 成功后跳转 /download 并带上下文，
 * 失败则在输入框下方给出可读的中文原因。
 *
 * 视觉要点（见 docs/03-设计规范.md 第三节）：
 *   - 两个 size-96 的模糊圆形光斑，一紫一青，制造光源感
 *   - 品牌双色字 Vid（紫）+ Grab（青）
 *   - 输入框 h-14 / 聚焦时紫色光圈
 */

import { useEffect, useRef, useState } from 'react'
import { ArrowRight, ClipboardPaste, Download, Link2, Sparkles } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { useToast } from '@/components/ui/Toast'
import { ApiError, parseUrl } from '@/lib/api'
import { extractHostname } from '@/lib/format'

/** 常见平台的示例链接，点击直接填入，降低首次使用的门槛 */
const EXAMPLE_URL = 'https://www.bilibili.com/video/BV1GJ411x7h7'

export function Hero() {
  const navigate = useNavigate()
  const toast = useToast()

  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // 支持从剪贴板一键填入
  const [canPaste, setCanPaste] = useState(false)
  useEffect(() => {
    setCanPaste(typeof navigator !== 'undefined' && 'clipboard' in navigator)
  }, [])

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText()
      if (text.trim()) {
        setUrl(text.trim())
        setError(null)
        inputRef.current?.focus()
      } else {
        toast.show('剪贴板是空的', 'info')
      }
    } catch {
      toast.show('无法读取剪贴板，请手动粘贴', 'error')
    }
  }

  const handleSubmit = async () => {
    const trimmed = url.trim()
    if (!trimmed) {
      setError('请先粘贴一个视频链接')
      inputRef.current?.focus()
      return
    }
    if (!/^https?:\/\//i.test(trimmed)) {
      setError('链接需要以 http:// 或 https:// 开头')
      inputRef.current?.focus()
      return
    }

    setLoading(true)
    setError(null)

    try {
      const result = await parseUrl(trimmed)
      // 解析结果通过路由 state 传给下载器视图，避免重复解析
      navigate('/download', { state: { parsed: result } })
    } catch (err) {
      const message = err instanceof ApiError ? err.message : '解析失败，请稍后重试'
      setError(message)
      const host = extractHostname(trimmed)
      if (host) {
        toast.show(`${host} 解析失败`, 'error')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="relative overflow-hidden px-4 pt-20 pb-24 sm:px-6 sm:pt-28 sm:pb-32">
      {/* 双色光晕：父容器 overflow-hidden，光晕层不接收指针事件 */}
      <div className="pointer-events-none absolute inset-0" aria-hidden="true">
        <div className="animate-float-slow absolute -top-32 left-1/4 size-96 -translate-x-1/2 rounded-full bg-violet-500/20 blur-3xl" />
        <div
          className="animate-float-slow absolute -top-32 right-1/4 size-96 translate-x-1/2 rounded-full bg-cyan-500/10 blur-3xl"
          style={{ animationDelay: '1.5s' }}
        />
      </div>

      <div className="relative mx-auto max-w-3xl text-center">
        <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-border bg-surface/60 px-4 py-1.5 text-xs text-secondary backdrop-blur">
          <Sparkles className="size-3.5 text-brand-light" />
          支持 B站、YouTube、抖音等 1000+ 平台
        </div>

        <h1 className="text-4xl font-bold tracking-tight text-primary sm:text-5xl md:text-6xl lg:text-7xl">
          粘贴一个链接，
          <br className="hidden sm:block" />
          把全网视频存到
          <span className="bg-gradient-to-r from-brand-light to-accent bg-clip-text text-transparent">
            本地
          </span>
        </h1>

        <p className="mx-auto mt-6 max-w-2xl text-lg text-secondary sm:text-xl md:text-2xl">
          解析清晰度、选择画质、实时查看进度。三分钟存好整个视频库。
        </p>

        {/* 输入区：id 供导航栏的「立即下载」滚动定位 */}
        <div id="hero-input" className="mx-auto mt-10 max-w-2xl scroll-mt-24">
          <div className="flex flex-col gap-3 sm:flex-row">
            <Input
              ref={inputRef}
              icon={<Link2 className="size-5" />}
              placeholder="粘贴视频链接，例如 https://www.bilibili.com/video/..."
              value={url}
              invalid={error !== null}
              onChange={(e) => {
                setUrl(e.target.value)
                if (error) {
                  setError(null)
                }
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !loading) {
                  void handleSubmit()
                }
              }}
              suffix={
                canPaste ? (
                  <button
                    type="button"
                    onClick={() => void handlePaste()}
                    className="flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm text-secondary transition-colors duration-200 hover:bg-elevated hover:text-primary"
                  >
                    <ClipboardPaste className="size-4" />
                    粘贴
                  </button>
                ) : undefined
              }
              aria-label="视频链接"
              disabled={loading}
            />

            <Button
              size="lg"
              className="shrink-0 sm:w-auto"
              icon={<Download className="size-5" />}
              loading={loading}
              onClick={() => void handleSubmit()}
            >
              {loading ? '解析中' : '立即解析'}
            </Button>
          </div>

          {/* 错误提示：可读的中文原因，而不是英文堆栈 */}
          <div className="mt-3 min-h-5 text-left">
            {error && <p className="text-sm text-danger">{error}</p>}
          </div>

          <div className="mt-2 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-xs text-muted">
            <span>支持 4K / 1080P / 720P 与纯音频 MP3</span>
            <span className="hidden sm:inline">·</span>
            <button
              type="button"
              className="text-brand-light underline-offset-4 transition-colors duration-200 hover:text-accent hover:underline"
              onClick={() => {
                setUrl(EXAMPLE_URL)
                setError(null)
                inputRef.current?.focus()
              }}
            >
              试试示例链接
            </button>
          </div>
        </div>

        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Button
            variant="secondary"
            size="lg"
            trailingIcon={<ArrowRight className="size-4" />}
            onClick={() => navigate('/tasks')}
          >
            查看任务中心
          </Button>
          <p className="text-sm text-muted">无需注册，下载产物保存在本机</p>
        </div>
      </div>
    </section>
  )
}
