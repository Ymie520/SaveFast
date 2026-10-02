import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { getBillingStatus, getBillingStatusBySession } from '@/lib/api'
import type { BillingStatusResponse } from '@/lib/types'

const STATUS_POLL_INTERVAL_MS = 1500
const STATUS_POLL_LIMIT = 40

export function BillingResultView({ cancelled = false }: { cancelled?: boolean }) {
  const [status, setStatus] = useState<BillingStatusResponse | null>(null)
  const [timedOut, setTimedOut] = useState(false)
  const navigate = useNavigate()
  const params = new URLSearchParams(window.location.search)
  const purchaseId = params.get('purchase_id')
  const sessionId = params.get('session_id')

  useEffect(() => {
    if (cancelled || (!purchaseId && !sessionId)) return

    let stopped = false
    let attempts = 0
    let timer: number | null = null

    const read = async () => {
      attempts += 1
      try {
        const next = purchaseId
          ? await getBillingStatus(purchaseId)
          : await getBillingStatusBySession(sessionId as string)
        if (stopped) return
        setStatus(next)
        setTimedOut(false)

        if (next.status === 'paid') {
          navigate(`/download?payment=success&plan=${next.entitlement?.plan === 'pro' ? 'pro' : 'plus'}`, { replace: true })
          return
        }
        if (next.status === 'failed' || next.status === 'cancelled') return
      } catch {
        // 网络暂时波动时继续轮询，不引导用户重复付款。
      }

      if (stopped) return
      if (attempts >= STATUS_POLL_LIMIT) {
        setTimedOut(true)
        return
      }
      timer = window.setTimeout(() => void read(), STATUS_POLL_INTERVAL_MS)
    }

    void read()
    return () => {
      stopped = true
      if (timer !== null) window.clearTimeout(timer)
    }
  }, [cancelled, navigate, purchaseId, sessionId])

  const paid = status?.status === 'paid'
  const failed = status?.status === 'failed' || status?.status === 'cancelled'
  const waiting = !cancelled && !paid && !failed

  return (
    <PageShell>
      <div className="mx-auto flex min-h-[calc(100vh-7rem)] max-w-page items-center justify-center px-4 py-12 sm:px-6">
        <Card className="w-full max-w-xl" innerClassName="p-7 sm:p-9">
          <p className="text-sm font-semibold text-brand">支付状态</p>
          <h1 className="mt-2 text-3xl font-bold text-primary">
            {cancelled ? '你已返回方案页' : paid ? '会员权益已开通' : failed ? '支付未完成' : timedOut ? '支付同步仍在进行' : '正在确认支付'}
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-secondary">
            {cancelled
              ? '支付没有完成，你可以稍后重新选择方案。'
              : paid
                ? `你的 ${status?.entitlement?.plan === 'pro' ? 'Pro' : 'Plus'} 会员已经生效，可以返回使用页开始处理视频。`
                : failed
                  ? '这笔订单没有确认成功。如银行卡已经扣款，请不要重复付款，先保留订单信息并稍后刷新账号中心。'
                  : timedOut
                    ? 'Stripe 已返回支付结果，但本地服务暂时没有完成同步。请不要重复付款，稍后刷新本页或查看账号中心；Webhook 或后台核对完成后权益会自动更新。'
                    : waiting
                      ? '支付页面已返回，系统正在核对 Stripe 付款。无需重复付款，即使 Webhook 延迟，系统也会继续按订单核对。'
                      : '请通过方案页发起支付。'}
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Button onClick={() => { window.location.href = '/account' }}>查看账号权益</Button>
            <Link to="/download" className="inline-flex h-11 items-center rounded-full border border-border px-6 text-sm font-semibold text-primary hover:bg-elevated">打开使用页</Link>
            {timedOut && <Button variant="ghost" onClick={() => window.location.reload()}>重新核对</Button>}
          </div>
        </Card>
      </div>
    </PageShell>
  )
}

export default BillingResultView
