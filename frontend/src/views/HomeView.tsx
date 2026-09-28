/**
 * 首页。
 *
 * 区块顺序照搬 bibigpt 的叙事节奏（见 docs/03-设计规范.md 与 docs/04 第六节）：
 *   Hero → 平台墙 → 数字行 → 功能 Tab → 三步卡 → 功能网格 → 使用场景 → 定价 → FAQ
 * 页脚由 PageShell 统一提供。
 */

import { FaqSection } from '@/components/home/FaqSection'
import { FeatureGrid } from '@/components/home/FeatureGrid'
import { FeatureTabs } from '@/components/home/FeatureTabs'
import { Hero } from '@/components/home/Hero'
import { PlatformWall } from '@/components/home/PlatformWall'
import { PricingTable } from '@/components/home/PricingTable'
import { StatsRow } from '@/components/home/StatsRow'
import { StepsCards } from '@/components/home/StepsCards'
import { Testimonials } from '@/components/home/Testimonials'
import { PageShell } from '@/components/layout/PageShell'

export function HomeView() {
  return (
    <PageShell>
      <Hero />
      <PlatformWall />
      <StatsRow />
      <FeatureTabs />
      <StepsCards />
      <FeatureGrid />
      <Testimonials />
      <PricingTable />
      <FaqSection />
    </PageShell>
  )
}
