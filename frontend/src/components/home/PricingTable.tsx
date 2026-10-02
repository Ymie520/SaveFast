import { useEffect, useState } from 'react'
import { Check, LockKeyhole } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/Button'
import { useToast } from '@/components/ui/Toast'
import { cn } from '@/lib/cn'
import { createCheckout, getBillingMe, getCurrentUser, getPlans } from '@/lib/api'
import type { BillingMeResponse, PlanInfo, PublicUser } from '@/lib/types'
import { useReveal } from '@/lib/useReveal'

const ACTION_LABELS: Record<string, string> = { parse: '解析', download: '下载任务', summary: 'AI 总结', mindmap: '思维导图', qa: 'AI 问答' }

export function PricingTable() {
  const [ref, state] = useReveal<HTMLDivElement>()
  const toast = useToast()
  const navigate = useNavigate()
  const [user, setUser] = useState<PublicUser | null>(null)
  const [billing, setBilling] = useState<BillingMeResponse | null>(null)
  const [plans, setPlans] = useState<PlanInfo[]>([])
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null)

  useEffect(() => {
    getCurrentUser().then((result) => setUser(result.user)).catch(() => undefined)
    getBillingMe().then(setBilling).catch(() => undefined)
    getPlans().then(setPlans).catch(() => undefined)
  }, [])

  const handleSelect = async (plan: PlanInfo) => {
    if (!user) { navigate('/login'); return }
    if (!user.email_verified) { toast.show('请先完成邮箱验证，再购买会员', 'info'); navigate('/account'); return }
    if (billing?.entitlement.plan !== 'free' && billing?.entitlement.expires_at && new Date(billing.entitlement.expires_at) > new Date()) { toast.show('你当前已有有效会员，会员到期后才能再次购买', 'info'); return }
    setLoadingPlan(plan.id)
    try { const result = await createCheckout(plan.id, `${plan.id}-${crypto.randomUUID()}`); window.location.assign(result.checkout_url) }
    catch (error) { toast.show(error instanceof Error ? error.message : '支付页面创建失败，请稍后重试', 'error') }
    finally { setLoadingPlan(null) }
  }

  return <section className="px-4 py-10 sm:px-6 sm:py-12 lg:px-8"><div ref={ref} data-reveal={state} className="mx-auto max-w-page"><div className="flex flex-col justify-between gap-3 border-b border-border pb-6 sm:flex-row sm:items-end"><div><p className="text-sm font-semibold text-brand">会员方案</p><h2 className="mt-2 text-2xl font-bold text-primary sm:text-3xl">一次购买，使用 30 天</h2></div><p className="max-w-xl text-sm leading-relaxed text-secondary sm:text-right">人民币一次性支付，不自动续费。当前会员有效期内不能重复购买，会员到期后可以再次购买。</p></div><div className="mt-6 grid items-stretch gap-3 lg:grid-cols-2">{plans.map((plan, index) => { const dark = index === plans.length - 1; const limits = Object.entries(plan.daily_limits).map(([key, value]) => `${ACTION_LABELS[key] ?? key} ${value} 次/日`); return <div key={plan.id} className={cn('relative flex min-h-[27rem] flex-col rounded-2xl border p-5 sm:p-6', dark ? 'border-primary bg-primary' : 'border-border bg-surface')}>{dark && <span className="absolute right-5 top-5 rounded-full bg-accent px-3 py-1 text-xs font-semibold text-primary">推荐</span>}<h3 className={cn('text-lg font-semibold', dark ? 'text-surface' : 'text-primary')}>{plan.name}</h3><p className={cn('mt-2 text-sm leading-relaxed', dark ? 'text-surface/70' : 'text-secondary')}>{plan.id === 'plus' ? '适合稳定使用 AI 解读的个人用户。' : '适合高频处理视频和集中整理内容。'}</p><p className={cn('mt-6 flex items-baseline gap-1', dark ? 'text-surface' : 'text-primary')}><span className="text-4xl font-bold">¥{Math.round(plan.amount / 100)}</span><span className={cn('text-sm', dark ? 'text-surface/60' : 'text-muted')}>/ {plan.membership_days} 天</span></p><p className={cn('mt-2 text-sm font-semibold', dark ? 'text-accent' : 'text-brand')}>每日功能次数</p><ul className="mt-5 flex-1 space-y-2">{limits.map((feature) => <li key={feature} className="flex items-start gap-2.5"><Check className={cn('mt-0.5 size-4 shrink-0', dark ? 'text-accent' : 'text-brand')} /><span className={cn('text-sm leading-relaxed', dark ? 'text-surface/80' : 'text-secondary')}>{feature}</span></li>)}</ul><Button fullWidth loading={loadingPlan === plan.id} disabled={!plan.available} variant={dark ? 'secondary' : 'primary'} className={cn('mt-7', dark && 'bg-surface text-primary hover:bg-elevated')} onClick={() => handleSelect(plan)}>{!plan.available ? '待配置支付' : user ? '购买并前往支付' : '登录后购买'}</Button></div> })}</div><p className="mt-5 flex items-center justify-center gap-1.5 text-center text-xs leading-relaxed text-muted"><LockKeyhole className="size-3.5" />支付由 Stripe 托管，本站不接触完整银行卡信息。</p></div></section>
}
