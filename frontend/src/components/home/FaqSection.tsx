/**
 * FAQ 区块。
 *
 * 用原生 details/summary 实现折叠：无需 JS，键盘可达，
 * 且浏览器自带的展开动画在深色主题下表现良好。
 *
 * 内容如实回答常见疑问，包括技术限制（B站高清需 Cookie、并发数等），
 * 不做「无所不能」的暗示。
 */

import { ChevronDown } from 'lucide-react'

import { useReveal } from '@/lib/useReveal'

const QUESTIONS: { q: string; a: string }[] = [
  {
    q: '需要注册或者登录吗？',
    a: '不需要。服务跑在你自己电脑上，没有用户体系也没有账号密码。打开页面就能用，下载产物直接落在本机 downloads 目录。',
  },
  {
    q: '为什么有些视频只有 720p，1080p 去哪了？',
    a: 'B站等平台对 1080P 以上画质做了登录校验，未登录只能拿到较低档位。本期没有实现自动登录，所以会回退到免登录可用的档位，并在界面上说明原因。如果你有需要，可以在 config.py 里配置 Cookie 文件路径。',
  },
  {
    q: '点击下载后为什么在新标签页打开了视频？',
    a: '这是浏览器对媒体文件的默认处理方式，直接在页面里播放而不是另存。你可以右键选择「视频另存为」，或者用文件旁提供的「复制直链」按钮配合下载工具使用。任务中心里也保留了完整文件，可以随时重新拉取。',
  },
  {
    q: '下载速度慢，或者进度条不动？',
    a: '速度取决于源站限速与你的网络，服务端不额外限速。如果进度长时间停在同一个数字，先看是否处在「合并音视频」阶段（此时不显示速度是正常的），其次检查后端日志。并发数默认是 2，多任务会自动排队。',
  },
  {
    q: '下载的文件保存在哪？会一直留着吗？',
    a: '保存在项目的 downloads/<任务ID>/ 目录，按任务分文件夹。默认保留 24 小时，超时会被后台清理任务自动删除，你也可以在任务中心随时手动删除。',
  },
  {
    q: '可以下载会员专享或付费内容吗？',
    a: '不能。本项目只调用平台的公开接口，不包含任何绕过风控、破解会员限制或规避版权保护的实现。遇到会员专享内容会明确报错，而不是尝试绕过。',
  },
  {
    q: '下载的内容可以商用吗？',
    a: '版权责任由使用者承担。本项目只提供技术工具能力，不改变内容本身的授权状态。用于二次创作或商业用途前，请自行确认是否获得授权。',
  },
]

export function FaqSection() {
  const [ref, state] = useReveal<HTMLDivElement>()

  return (
    <section className="px-4 py-20 sm:px-6">
      <div ref={ref} data-reveal={state} className="mx-auto max-w-3xl">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-primary md:text-4xl">常见问题</h2>
          <p className="mt-4 text-lg text-secondary">包括一些限制的诚实说明</p>
        </div>

        <div className="mt-12 space-y-3">
          {QUESTIONS.map((item) => (
            <details
              key={item.q}
              className="group rounded-xl border border-border bg-surface/60 transition-colors duration-200 hover:border-border-strong open:bg-surface"
            >
              <summary className="flex cursor-pointer items-center justify-between gap-4 px-5 py-4 text-left text-base font-medium text-primary marker:content-none [&::-webkit-details-marker]:hidden">
                {item.q}
                <ChevronDown className="size-4 shrink-0 text-muted transition-transform duration-200 group-open:rotate-180" />
              </summary>
              <p className="px-5 pb-5 text-sm leading-relaxed text-secondary">{item.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}
