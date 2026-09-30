/**
 * 方案预览。
 *
 * 当前没有真实支付通道，Plus 和 Pro 的按钮只显示规划提示；免费档的按钮会进入真实使用页。
 * 视觉重点放在 Pro 方案，但不会把规划能力或支付状态写成已经可用。
 */

import { useState } from 'react'
import { Check, Sparkles } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/Button'
import { useToast } from '@/components/ui/Toast'
import { cn } from '@/lib/cn'
import { useReveal } from '@/lib/useReveal'

interface Plan {
  id: string
  name: string
  price: number
  unit: string
  description: string
  features: string[]
  highlighted?: boolean
  available: boolean
  cta: string
}

const PLANS: Plan[] = [
  {
    id: 'free',
    name: '免费',
    price: 0,
    unit: '',
    description: '先用现有能力完成一次下载或解读',
    features: [
      '粘贴链接解析与下载',
      '全部清晰度档位',
      '纯音频 MP3 / M4A 提取',
      '任务中心与实时进度',
      '并发下载 2 个任务',
    ],
    available: true,
    cta: '现在就开始',
  },
  {
    id: 'plus',
    name: 'Plus',
    price: 19,
    unit: '/ 月',
    description: '面向需要更完整 AI 工作流的创作者',
    features: [
      '包含免费档全部功能',
      'AI 视频总结（带时间戳）',
      '字幕翻译规划',
      '思维导图导出',
      '并发下载提升到 5 个任务',
    ],
    available: false,
    cta: '预约 Plus',
  },
  {
    id: 'pro',
    name: 'Pro',
    price: 49,
    unit: '/ 月',
    description: '面向高频处理与未来团队协作场景',
    features: [
      '包含 Plus 档全部功能',
      '批量链接导入与队列管理规划',
      '开放 API 访问规划',
      '自定义输出命名规则',
      '优先使用新平台适配',
    ],
    highlighted: true,
    available: false,
    cta: '预约 Pro',
  },
]

export function PricingTable() {
  const [ref, state] = useReveal<HTMLDivElement>()
  const [hovered, setHovered] = useState<string | null>(null)
  const toast = useToast()
  const navigate = useNavigate()

  const handleSelect = (plan: Plan) => {
    if (plan.available) {
      navigate('/download')
      return
    }
    toast.show(`${plan.name} 档还在开发中，当前版本所有功能免费开放`, 'info')
  }

  return (
    <section className="px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-page">
        <div className="flex flex-col justify-between gap-3 border-b border-border pb-6 sm:flex-row sm:items-end">
          <div>
            <p className="text-sm font-semibold text-brand">方案</p>
            <h2 className="mt-2 text-2xl font-bold text-primary sm:text-3xl">先免费开始，按工作量升级</h2>
          </div>
          <p className="max-w-xl text-sm leading-relaxed text-secondary sm:text-right">当前工具本身无需注册且不收取使用费用。会员方案用于展示未来的处理规模与 AI 能力，不会产生实际支付；AI 解读所需的大模型接口费用由所选服务商决定。</p>
        </div>

        <div className="mt-6 grid items-stretch gap-3 lg:grid-cols-[0.9fr_1fr_1.12fr]">
          {PLANS.map((plan) => {
            const focused = plan.highlighted || hovered === plan.id
            const dark = plan.highlighted
            return (
              <div
                key={plan.id}
                onMouseEnter={() => setHovered(plan.id)}
                onMouseLeave={() => setHovered(null)}
                className={cn(
                  'relative flex min-h-[28rem] flex-col rounded-2xl border p-5 transition-colors duration-200 sm:p-6',
                  dark ? 'border-primary bg-primary' : 'border-border bg-surface',
                  !dark && focused && 'border-brand/40 bg-elevated',
                )}
              >
                {dark && <span className="absolute right-5 top-5 rounded-full bg-accent px-3 py-1 text-xs font-semibold text-primary">最值得关注</span>}
                <div className="flex items-center gap-2">
                  <h3 className={cn('text-lg font-semibold', dark ? 'text-surface' : 'text-primary')}>{plan.name}</h3>
                  {!plan.available && <Sparkles className={cn('size-4', dark ? 'text-accent' : 'text-brand')} />}
                </div>
                <p className={cn('mt-2 max-w-xs text-sm leading-relaxed', dark ? 'text-surface/70' : 'text-secondary')}>{plan.description}</p>

                <p className="mt-6 flex items-baseline gap-1">
                  <span className={cn('text-4xl font-bold tracking-tight', dark ? 'text-surface' : 'text-primary')}>
                    {plan.price === 0 ? '¥0' : `¥${plan.price}`}
                  </span>
                  <span className={cn('text-sm', dark ? 'text-surface/60' : 'text-muted')}>{plan.unit}</span>
                </p>

                <ul className="mt-6 flex-1 space-y-3">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex items-start gap-2.5">
                      <Check className={cn('mt-0.5 size-4 shrink-0', dark ? 'text-accent' : 'text-brand')} />
                      <span className={cn('text-sm leading-relaxed', dark ? 'text-surface/80' : 'text-secondary')}>{feature}</span>
                    </li>
                  ))}
                </ul>

                <Button
                  fullWidth
                  className={cn('mt-7', dark && 'bg-surface text-primary hover:bg-elevated')}
                  variant={dark ? 'secondary' : plan.available ? 'primary' : 'secondary'}
                  onClick={() => handleSelect(plan)}
                >
                  {plan.cta}
                </Button>
              </div>
            )
          })}
        </div>

        <p className="mt-5 text-center text-xs leading-relaxed text-muted">当前没有账号、支付和真实额度校验；会员方案上线前，工具本身免费开放。AI 解读的模型调用费用与额度由你配置的服务商决定。</p>
      </div>
    </section>
  )
}
