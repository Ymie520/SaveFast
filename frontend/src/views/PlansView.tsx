import { ArrowRight, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { PricingTable } from '@/components/home/PricingTable'
import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'

export function PlansView() {
  const navigate = useNavigate()

  return <PageShell>
    <div className="mx-auto max-w-page px-4 pb-2 pt-10 sm:px-6 sm:pt-12 lg:px-8">
      <div className="grid gap-6 border-b border-border pb-8 lg:grid-cols-[minmax(0,1fr)_22rem] lg:items-end">
        <div>
          <p className="text-sm font-semibold text-brand">定价</p>
          <h1 className="mt-2 max-w-2xl text-3xl font-bold leading-tight text-primary sm:text-4xl">让每一次视频处理，都更接近你的工作方式</h1>
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-secondary">当前下载、字幕内嵌、任务中心和已上线 AI 解读能力对所有人开放，工具本身无需注册且不收取使用费用。AI 解读所需的大模型接口费用与额度由所选服务商决定；Plus 与 Pro 是后续能力预览，暂未接入账号、支付或真实额度。</p>
        </div>
        <div className="border-l-2 border-brand/30 pl-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-primary"><ShieldCheck className="size-4 text-success" />先免费试用</div>
          <p className="mt-2 text-sm leading-relaxed text-secondary">不用注册，不上传视频文件，先用一个真实链接验证工作流。</p>
          <Button className="mt-4" size="sm" onClick={() => navigate('/download')} trailingIcon={<ArrowRight className="size-4" />}>开始使用</Button>
        </div>
      </div>
    </div>
    <PricingTable />
  </PageShell>
}

export default PlansView
