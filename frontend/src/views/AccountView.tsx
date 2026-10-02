import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import { ApiError, getBillingMe, getCurrentUser, logout } from '@/lib/api'
import type { BillingMeResponse, PublicUser } from '@/lib/types'

const ACTIONS = [
  ['parse', '解析'],
  ['download', '创建下载任务'],
  ['summary', 'AI 总结'],
  ['mindmap', '思维导图生成'],
  ['qa', 'AI 问答'],
] as const

export function AccountView() {
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const [user, setUser] = useState<PublicUser | null>(null)
  const [billing, setBilling] = useState<BillingMeResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([getCurrentUser(), getBillingMe()])
      .then(([account, currentBilling]) => { setUser(account.user); setBilling(currentBilling) })
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) navigate('/login')
        else toast.show(error instanceof ApiError ? error.message : '账号信息读取失败', 'error')
      })
      .finally(() => setLoading(false))
  }, [navigate, toast])

  useEffect(() => {
    const welcome = (location.state as { welcome?: string } | null)?.welcome
    if (welcome) {
      toast.show(welcome, 'success')
      navigate(location.pathname, { replace: true, state: null })
    }
  }, [location.pathname, location.state, navigate, toast])

  const signOut = async () => { await logout(); navigate('/login') }

  if (loading) return <PageShell><div className="mx-auto max-w-page px-4 py-16 text-secondary">正在读取账号信息…</div></PageShell>
  if (!user || !billing) return null

  const entitlement = billing.entitlement
  const planName = entitlement.plan === 'free' ? '免费' : entitlement.plan === 'plus' ? 'Plus' : 'Pro'
  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-12 sm:px-6 lg:px-8">
      <div className="flex flex-col justify-between gap-4 border-b border-border pb-8 sm:flex-row sm:items-end">
        <div><p className="text-sm font-semibold text-brand">账号中心</p><h1 className="mt-2 text-3xl font-bold text-primary">欢迎回来，{user.username}</h1><p className="mt-3 text-sm text-secondary">{user.email}</p></div>
        <Button variant="secondary" size="sm" onClick={signOut}>退出登录</Button>
      </div>
      <div className="mt-8 grid gap-4 lg:grid-cols-[0.8fr_1.2fr]">
        <Card innerClassName="p-6"><p className="text-sm font-semibold text-brand">当前权益</p><h2 className="mt-3 text-3xl font-bold text-primary">{planName}</h2><p className="mt-2 text-sm text-secondary">{entitlement.expires_at ? `有效期至 ${new Date(entitlement.expires_at).toLocaleString('zh-CN')}` : '按北京时间每天 00:00 刷新'}</p><p className="mt-5 text-xs leading-relaxed text-muted">今日日期：{entitlement.usage_date}（北京时间）。未使用次数不结转。</p><Link to="/plans" className="mt-6 inline-block text-sm font-semibold text-brand hover:text-brand-hover">查看会员方案</Link></Card>
        <Card innerClassName="p-6"><div className="flex items-center justify-between gap-3"><div><p className="text-sm font-semibold text-brand">今日功能次数</p><p className="mt-1 text-xs text-muted">已用 / 上限；预留中的请求会暂时占用剩余次数</p></div></div><div className="mt-5 grid gap-3 sm:grid-cols-2">{ACTIONS.map(([key, label]) => { const item = entitlement.usage[key]; return <div key={key} className="rounded-xl border border-border bg-elevated/50 p-3"><div className="flex items-center justify-between gap-2 text-sm"><span className="font-medium text-primary">{label}</span><span className="font-semibold text-brand">{item.used} / {item.limit}</span></div><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface"><div className="h-full rounded-full bg-brand" style={{ width: `${item.limit ? Math.min(100, item.used / item.limit * 100) : 0}%` }} /></div><p className="mt-1.5 text-xs text-muted">剩余 {item.remaining} 次</p></div> })}</div></Card>
      </div>
      <Card className="mt-4" innerClassName="p-6"><p className="text-sm font-semibold text-brand">账号安全</p><h2 className="mt-3 text-xl font-semibold text-primary">邮箱状态</h2><p className="mt-2 text-sm text-secondary">{user.email_verified ? '邮箱已验证，可以购买会员。' : '邮箱尚未验证，请查收验证邮件。'}</p>{!user.email_verified && <p className="mt-4 text-xs leading-relaxed text-warning">完成邮箱验证后，支付页面和会员权益才会开放。</p>}</Card>
      <Card className="mt-4" innerClassName="p-6"><p className="text-sm font-semibold text-brand">订阅记录</p>{billing.purchases.length === 0 ? <p className="mt-3 text-sm text-secondary">还没有已完成的订阅记录。</p> : <div className="mt-4 space-y-3">{billing.purchases.map((purchase) => { const statusLabel = purchase.status === 'success' ? '订阅成功' : purchase.status === 'refunded' ? '已退款' : '订阅失败'; const tone = purchase.status === 'success' ? 'text-success' : purchase.status === 'refunded' ? 'text-warning' : 'text-danger'; return <div key={`${purchase.plan}-${purchase.created_at}`} className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3 text-sm"><span className="font-medium text-primary">{purchase.plan.toUpperCase()}</span><span className={tone}>{statusLabel}</span><span className="text-muted">{new Date(purchase.created_at).toLocaleString('zh-CN')}</span></div> })}</div>}</Card>
    </div>
  </PageShell>
}

export default AccountView
