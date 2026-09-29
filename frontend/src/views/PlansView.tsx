import { ArrowRight, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PricingTable } from '@/components/home/PricingTable'
import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'

export function PlansView() {
  const navigate = useNavigate()
  return <PageShell>
    <div className="mx-auto max-w-5xl px-4 pt-10 sm:px-6 sm:pt-12"><div className="rounded-2xl bg-inset px-5 py-8 text-center sm:px-8"><p className="text-xs font-medium tracking-wide text-brand uppercase">套餐价格</p><h1 className="mt-3 text-3xl font-bold tracking-tight text-primary sm:text-4xl">选择适合你的使用方式</h1><p className="mx-auto mt-3 max-w-2xl text-sm leading-relaxed text-secondary">当前下载、字幕提取和任务中心对所有人开放。Plus 与 Pro 代表未来方向，暂未接入账号、支付或真实额度。</p><div className="mt-5 flex flex-wrap justify-center gap-2"><Button onClick={() => navigate('/')} trailingIcon={<ArrowRight className="size-4" />}>免费体验</Button><span className="inline-flex items-center gap-2 rounded-full border border-border bg-white px-4 text-xs text-secondary"><ShieldCheck className="size-4 text-success" />本地运行，文件不上传</span></div></div></div>
    <PricingTable />
  </PageShell>
}

export default PlansView
