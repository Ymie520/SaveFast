/**
 * 定价表。
 *
 * 本期没有真实支付通道（见 docs/01-需求分析.md 第二节「本期明确不做」），
 * 所有付费档位的按钮点击后给出「即将上线」提示，不做假的支付跳转。
 * 免费档的按钮是真实可用的——它只是滚动到页面顶部的输入框。
 *
 * 沿用 bibigpt 的降价门槛策略：「7 天无风险，随时可退」。
 */

import { useState } from 'react'
import { Check, Sparkles } from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { useToast } from '@/components/ui/Toast'
import { cn } from '@/lib/cn'
import { useReveal } from '@/lib/useReveal'

interface Plan {
  id: string
  name: string
  /** 价格，0 表示免费 */
  price: number
  /** 价格单位后缀 */
  unit: string
  description: string
  features: string[]
  /** 是否推荐档位，视觉上高亮 */
  highlighted?: boolean
  /** 是否为真实可用（免费档），否则点击给出即将上线提示 */
  available: boolean
  cta: string
}

const PLANS: Plan[] = [
  {
    id: 'free',
    name: '免费',
    price: 0,
    unit: '',
    description: '本机自用，不限制次数与画质',
    features: [
      '粘贴链接解析与下载',
      '全部清晰度档位',
      '纯音频 MP3 / M4A 提取',
      '任务中心与实时进度',
      '并发下载 2 个任务',
    ],
    available: true,
    cta: '现在就能用',
  },
  {
    id: 'plus',
    name: 'Plus',
    price: 19,
    unit: '/ 月',
    description: '给需要 AI 能力的创作者',
    features: [
      '包含免费档全部功能',
      'AI 视频总结（带时间戳）',
      '字幕自动翻译',
      '思维导图导出',
      '并发下载提升到 5 个任务',
    ],
    highlighted: true,
    available: false,
    cta: '即将上线',
  },
  {
    id: 'pro',
    name: 'Pro',
    price: 49,
    unit: '/ 月',
    description: '批量处理与团队协作',
    features: [
      '包含 Plus 档全部功能',
      '批量链接导入与队列管理',
      '开放 API 访问',
      '自定义输出命名规则',
      '优先使用新平台适配',
    ],
    available: false,
    cta: '即将上线',
  },
]

export function PricingTable() {
  const [ref, state] = useReveal<HTMLDivElement>()
  const toast = useToast()
  const [hovered, setHovered] = useState<string | null>(null)

  const handleSelect = (plan: Plan) => {
    if (plan.available) {
      document.getElementById('hero-input')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      document.getElementById('hero-input')?.querySelector('input')?.focus()
      return
    }
    toast.show(`${plan.name} 档还在开发中，当前版本所有功能免费开放`, 'info')
  }

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-5xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">简单透明的定价</h2>
          <p className="mt-4 text-lg text-secondary">
            当前版本完全免费。AI 能力上线后才会开放付费档位
          </p>
        </div>

        <div className="mt-14 grid gap-6 lg:grid-cols-3">
          {PLANS.map((plan) => {
            const isActive = plan.highlighted || hovered === plan.id
            return (
              <div
                key={plan.id}
                onMouseEnter={() => setHovered(plan.id)}
                onMouseLeave={() => setHovered(null)}
                className={cn(
                  'relative flex flex-col rounded-2xl p-px transition duration-200',
                  plan.highlighted ? 'glow-ring lg:-mt-4 lg:mb-4' : 'bg-border',
                  !plan.highlighted && 'hover:-translate-y-0.5',
                )}
              >
                {plan.highlighted && (
                  <span className="absolute -top-3 left-1/2 z-10 -translate-x-1/2 rounded-full bg-gradient-to-r from-brand to-accent px-3 py-1 text-xs font-semibold text-canvas">
                    推荐
                  </span>
                )}

                <div
                  className={cn(
                    // 内层圆角比外层少 1px，与外层 p-px 配合避免缝隙
                    'flex h-full flex-col rounded-[15px] bg-surface p-6',
                    isActive && 'bg-elevated',
                  )}
                >
                  <div className="flex items-center gap-2">
                    <h3 className="text-lg font-semibold text-primary">{plan.name}</h3>
                    {!plan.available && <Sparkles className="size-4 text-brand-light" />}
                  </div>

                  <p className="mt-1 text-sm text-secondary">{plan.description}</p>

                  <p className="mt-6 flex items-baseline gap-1">
                    <span className="text-4xl font-bold tracking-tight text-primary">
                      {plan.price === 0 ? '¥0' : `¥${plan.price}`}
                    </span>
                    <span className="text-sm text-muted">{plan.unit}</span>
                  </p>

                  <ul className="mt-6 flex-1 space-y-3">
                    {plan.features.map((feature) => (
                      <li key={feature} className="flex items-start gap-2.5">
                        <Check
                          className={cn(
                            'mt-0.5 size-4 shrink-0',
                            plan.highlighted ? 'text-accent' : 'text-brand-light',
                          )}
                        />
                        <span className="text-sm text-secondary">{feature}</span>
                      </li>
                    ))}
                  </ul>

                  <Button
                    fullWidth
                    className="mt-8"
                    variant={plan.highlighted ? 'primary' : 'secondary'}
                    onClick={() => handleSelect(plan)}
                  >
                    {plan.cta}
                  </Button>
                </div>
              </div>
            )
          })}
        </div>

        <p className="mt-8 text-center text-sm text-muted">
          付费档位上线后将支持 7 天无风险，随时可退。当前版本无任何付费入口。
        </p>
      </div>
    </section>
  )
}
