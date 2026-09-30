# SaveFast TDK 规范表

本文档记录全站每个页面的标题（Title）、描述（Description）和关键词（Keywords）规则。

**所有文案的唯一真源是 [`frontend/src/lib/seo.ts`](frontend/src/lib/seo.ts)。** 本文档由该文件派生，用于人工审阅与对齐口径；修改文案请改代码，再同步这里的表格，避免文档与实现脱节。

- 站点地址：由 `SITE_URL` 常量决定，默认占位 `https://vidgrab.example.com`
- 换域名：设置环境变量 `VITE_SITE_URL=https://你的域名` 后重新构建，canonical、og:url 与 sitemap 会一起更新
- 标题结构：`页面名称 - 品牌名 | 核心介绍`，分隔符只用短横线与竖线
- 关键词：每页不超过 10 个，按重要性排序

## 一、标题与描述长度约束

| 项目 | 约束 | 说明 |
| --- | --- | --- |
| Title 长度 | 最佳 50-60 字符，不超过 70 | 百度约显示 30 个汉字，因此核心关键词必须前置 |
| Description 长度 | 前 150 字符承载最核心信息 | Google 显示约 155 字符，百度约 200 字符 |
| Keywords 数量 | 不超过 10 个 | Google 已不参考，百度与 360、搜狗仍有一定参考价值，保留 |
| Title 唯一性 | 每个规范页必须唯一 | 共享内容的别名页除外，见第四节 |

## 二、页面模板与 TDK 明细

### 首页

- 路径规则：`/`（唯一规范页）
- 标题：`视频下载与AI总结工具 - SaveFast | B站 YouTube 抖音一键解析`
- 描述：以「SaveFast 是基于 yt-dlp 的视频下载与 AI 解读工具」开头，依次覆盖解析范围、清晰度与音频、字幕导出与内嵌、AI 摘要与问答四个能力维度，结尾给出「无需注册，视频不上传」的行动理由
- 关键词：`视频下载工具`、`视频下载总结器`、`B站视频下载`、`YouTube视频下载`、`抖音视频下载`、`视频AI总结`、`字幕提取导出`、`yt-dlp下载器`、`SaveFast`
- 结构化数据：`Organization`、`WebSite`、`SoftwareApplication`（含真实 `featureList` 与免费 `offers`）
- sitemap：priority 1.0，changefreq weekly

### 功能页

- 路径规则：`/features`
- 标题：`功能 - 视频下载、字幕提取与AI解读 | SaveFast`
- 描述：逐个点名已上线功能，并说明规划中能力单独标注，降低「宣传与实际不符」的跳出
- 关键词：`视频下载功能`、`字幕提取`、`字幕内嵌`、`音频提取MP3`、`视频AI解读`、`SaveFast功能`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`
- sitemap：priority 0.8，changefreq monthly

### 产品说明页

- 路径规则：`/about`
- 标题：`SaveFast 是什么 - 视频下载与 AI 解读工具 | SaveFast`
- 描述：直接说明产品定义、已上线能力、平台前置条件、字幕来源、数据处理和明确的未实现边界
- 关键词：`SaveFast是什么`、`视频下载总结器`、`视频AI解读工具`、`平台字幕下载`、`视频摘要工具`、`本地视频下载`
- 结构化数据：`Organization`、`WebSite`、`AboutPage`、`BreadcrumbList`
- sitemap：priority 0.7，changefreq monthly
- 作用：为搜索引擎和 AI 对话系统提供可直接引用的产品实体说明，不改变下载、任务或 AI 解读逻辑

### 教程中心

- 路径规则：`/guide`
- 标题：`视频下载与AI解读教程 - 实操指南 | SaveFast`
- 描述：说明教程按平台与任务组织，覆盖解析下载条件、字幕轨道选择、导出格式对比和 AI 解读流程
- 关键词：`视频下载教程`、`字幕提取教程`、`视频AI总结教程`、`B站下载教程`、`YouTube下载教程`、`SaveFast教程`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`
- sitemap：priority 0.8，changefreq weekly

### 教程详情页

- 路径规则：`/guide/<slug>`，slug 由 [`frontend/src/lib/guides.ts`](frontend/src/lib/guides.ts) 的 `GUIDES` 定义
- 标题模板：`<教程主题>教程 - <差异化说明> | SaveFast`，各篇独立撰写，不套用同一句式
- 描述模板：由该教程的导语提炼，说明这篇解决什么问题、覆盖哪些步骤
- 关键词模板：`<主题关键词>` + `<平台或格式关键词>` + `<动作关键词>` + `SaveFast`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`、`Article`（`datePublished` 与 `dateModified` 取自教程数据的 `updatedAt`）
- sitemap：priority 0.7，changefreq monthly，`lastmod` 取教程 `updatedAt`

当前已上线的教程页：

| slug | 标题 | 目标关键词 |
| --- | --- | --- |
| `bilibili-download` | `B站视频下载与字幕导出教程 - 清晰度选择与 AI 字幕 | SaveFast` | B站视频下载、B站字幕导出、bilibili下载、B站AI字幕、视频字幕内嵌 |
| `youtube-download` | `YouTube 视频下载与字幕提取教程 - 多语言轨道处理 | SaveFast` | YouTube下载、YouTube字幕提取、油管视频下载、多语言字幕、视频下载工具 |
| `video-ai-summary` | `视频 AI 总结教程 - 字幕生成摘要与思维导图 | SaveFast` | 视频AI总结、视频摘要生成、AI思维导图、视频内容摘要、字幕总结 |
| `douyin-download` | `抖音视频下载教程 - 解析方式与字幕限制 | SaveFast` | 抖音视频下载、抖音去水印、抖音视频保存、抖音字幕、视频解析下载 |
| `subtitle-export` | `字幕导出格式教程 - SRT VTT TXT 区别与选择 | SaveFast` | 字幕导出、SRT格式、VTT格式、字幕文件转换、视频字幕搜索 |

### 常见问题页

- 路径规则：`/faq`
- 标题：`常见问题 - 视频下载与字幕使用答疑 | SaveFast`
- 描述：列举实际问题清单（平台范围、运行环境、字幕截断、保留时长、B站登录），以「问题即答案摘要」的方式提升点击率
- 关键词：`视频下载常见问题`、`字幕导出FAQ`、`视频AI总结问题`、`B站字幕登录`、`yt-dlp常见问题`、`SaveFast答疑`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`、`FAQPage`
- **重要约束**：`FAQPage` 的问题与答案直接取自 [`frontend/src/lib/faqs.ts`](frontend/src/lib/faqs.ts)，页面渲染与结构化数据必须使用同一份数据。结构化标记与页面展示不一致会被判定为欺骗性标记
- sitemap：priority 0.7，changefreq monthly

### 定价页

- 路径规则：`/plans`
- 标题：`定价 - 免费使用全部已上线功能 | SaveFast`
- 描述：明确当前免费、无需注册，并说明 Plus 与 Pro 是后续规划、未接入支付
- 关键词：`视频下载工具价格`、`免费视频下载`、`视频总结工具费用`、`SaveFast定价`、`视频处理套餐`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`
- sitemap：priority 0.6，changefreq monthly

### 隐私政策页

- 路径规则：`/privacy`
- 标题：`隐私政策 - 本地存储与数据使用说明 | SaveFast`
- 描述：说明数据本地保存、仅字幕文本发送给模型接口、不使用统计脚本
- 关键词：`视频下载隐私政策`、`数据本地存储`、`字幕数据处理`、`AI解读隐私`、`SaveFast隐私`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`
- sitemap：priority 0.3，changefreq yearly
- 作用：补齐 E-E-A-T 信任信号，同时修复页脚此前指向首页的失效链接

### 使用条款页

- 路径规则：`/terms`
- 标题：`使用条款 - 下载行为与版权说明 | SaveFast`
- 描述：说明工具只提供下载技术能力、不含绕过风控实现、版权责任由使用者承担
- 关键词：`视频下载使用条款`、`下载版权说明`、`yt-dlp合规使用`、`视频保存法律风险`、`SaveFast条款`
- 结构化数据：`Organization`、`WebSite`、`BreadcrumbList`
- sitemap：priority 0.3，changefreq yearly

### 结果页（不索引）

- 路径规则：`/summary/<任务ID>`
- 标题：`AI 解读结果 | SaveFast`
- robots：`noindex, nofollow`，同时由后端 SPA fallback 附加 `X-Robots-Tag` 响应头
- 不写入 sitemap
- 原因：内容取决于具体任务，属于用户私有数据

## 三、结构化数据清单

| 类型 | 出现位置 | 数据来源 |
| --- | --- | --- |
| `Organization` | 所有页面 | `seo.ts` 中的常量，含站点名、URL、Logo |
| `WebSite` | 所有页面 | `seo.ts` 中的常量，`inLanguage` 为 `zh-CN` |
| `SoftwareApplication` | 首页 | `featureList` 只列已实现能力，`offers` 标注免费 |
| `AboutPage` | 产品说明页 | `seo.ts` 的 `/about` 路由与 `geo.ts` 的产品事实 |
| `BreadcrumbList` | 除首页外的所有页面 | 路由表中的 `breadcrumb` 字段 |
| `FAQPage` | 常见问题页 | `lib/faqs.ts` 的 `FAQS` |
| `Article` | 教程详情页 | `lib/guides.ts` 的 `GUIDES` |

刻意不添加的内容：`AggregateRating`（没有真实评分数据）、`Review`（没有真实评论）、`datePublished` 之外的编辑信息（没有真实作者账号）。虚构这些字段会违反搜索引擎的结构化数据规范。

## 四、重复内容与 canonical 策略

`/`、`/home`、`/download` 三个路径渲染的是同一个 `HomeView` 组件，内容完全相同。处理方式是：

| 路径 | canonical | 写入 sitemap | 说明 |
| --- | --- | --- | --- |
| `/` | `/` | 是 | 唯一规范页 |
| `/home` | `/` | 否 | 保留可访问，权重归并到 `/` |
| `/download` | `/` | 否 | 保留可访问，导航「使用」入口指向此处 |

这样做的好处是不产生两个自指 canonical 互相竞争。代价是 `/download` 无法作为独立页面参与排名。如果需要让它独立排名，必须为它设计差异化内容后单独配置 canonical，属于后续独立工作。

`/tasks` 是历史地址，通过路由重定向到 `/download`，同时在 `robots.txt` 中禁止抓取。

## 五、其他 SEO 要素

### robots.txt 与 AI 内容索引

由 [`frontend/scripts/prerender.mjs`](frontend/scripts/prerender.mjs) 在构建期生成：

```
User-agent: *
Allow: /
Disallow: /api/
Disallow: /summary/
Disallow: /tasks

Sitemap: <SITE_URL>/sitemap.xml
```

公开页面和 `llms.txt` 默认允许搜索引擎与 AI 抓取器访问，只屏蔽接口和用户私有结果页。当前没有针对 `OAI-SearchBot`、`GPTBot`、`ClaudeBot`、`Claude-SearchBot`、`PerplexityBot` 或 `Google-Extended` 的单独禁止规则，因此它们会继承通配规则；正式部署时还要在 CDN/WAF 中确认没有按 User-Agent 或 IP 误拦截。

构建还会生成：

- `llms.txt`：产品定义、已上线能力、平台条件、明确边界和公开页面索引
- `llms-full.txt`：产品说明、教程和 FAQ 的完整纯文本汇总

`llms.txt` 是补充性的机器可读约定，不是搜索引擎官方排名保证；真正可引用的内容仍然是公开 HTML 页面。

### sitemap.xml

构建期生成，只收录规范页（`indexable` 为 true 且 `canonicalPath` 等于自身路径）。每条含 `loc`、`lastmod`、`changefreq`、`priority`。

### 图片与社交分享

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| `favicon.svg` | 矢量 | 浏览器标签页，几何与 `Logo.tsx` 一致 |
| `favicon.ico` | 16/32/48 | 旧浏览器兜底 |
| `apple-touch-icon.png` | 180x180 | iOS 添加到主屏幕 |
| `og-cover.png` | 1200x630 | 微信、Facebook、Twitter 等分享卡片 |

重新生成命令：`.venv\Scripts\python.exe scripts/seo_assets.py`（需要临时安装 Pillow，产物提交到版本库）。

### 内链结构

- 导航栏：功能、使用、教程、常见问题、定价
- 页脚：「教程」独立成组，包含教程中心与四篇教程的直接链接
- 教程详情页：面包屑、相关教程、侧栏全部教程列表
- 常见问题页：底部补充教程中心、字幕导出、AI 总结三个入口
- 隐私政策与使用条款互相链接，并指向教程中心与常见问题

### 输出与验证

- 16 份路由 HTML（15 个公开页面 + 1 个 `summary` 占位）
- `llms.txt` 与 `llms-full.txt`：面向 AI 系统的产品事实、公开页面和全文内容索引
- 客户端同步：[`frontend/src/lib/useSeo.ts`](frontend/src/lib/useSeo.ts) 在路由切换时更新 title、description、canonical、OG 与 JSON-LD
- 构建命令：`cd frontend; npm run build:all`（客户端构建 + SSR 构建 + 预渲染）

## 六、检查清单

### 已完成

- [x] 每个规范页有唯一 Title，符合长度要求
- [x] 每个规范页有唯一 Description
- [x] 每个页面有 Keywords meta
- [x] 每个页面有且仅有一个 H1
- [x] H1 → H2 → H3 层级不跳级
- [x] 所有页面有 canonical
- [x] 所有页面有 OG 与 Twitter Card 标签
- [x] 图片具备 alt 或装饰性 `alt=""`
- [x] 锚文本描述性，外部链接带 `rel="noopener noreferrer"`
- [x] 页面级 JSON-LD
- [x] robots.txt 与 sitemap.xml
- [x] UTF-8 与 viewport 声明
- [x] 结果页 noindex
- [x] 预渲染确保正文出现在 HTML 源码中
- [x] 产品说明页集中呈现产品事实、平台条件、数据处理与明确边界
- [x] `llms.txt` 与 `llms-full.txt` 在构建期生成并可由后端静态托管
- [x] JSON-LD 建立 Organization、WebSite、AboutPage 与 WebPage 的实体关联

### 待人工完成（需要真实域名后执行）

- [ ] 设置 `VITE_SITE_URL` 为正式域名并重新构建
- [ ] 确认正式站点公开访问 `/about`、`/llms.txt`、`/llms-full.txt`、教程和 FAQ
- [ ] 在目标中文与海外 AI 搜索平台逐项验证抓取、检索和引用情况
- [ ] 提交 sitemap 到 Google Search Console
- [ ] 提交 sitemap 到百度搜索资源平台
- [ ] 提交 sitemap 到 Bing Webmaster Tools、360、搜狗
- [ ] 用 Google Rich Results Test 验证结构化数据
- [ ] 用 PageSpeed Insights 检查 Core Web Vitals
- [ ] 配置 HTTPS 与 HTTP 到 HTTPS 的 301 重定向

## 七、更新记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-30 | 建立 TDK 规范，补齐预渲染、robots、sitemap、结构化数据、图标素材、教程内容页和 GEO 机器可读内容 |

## 八、正式域名配置方式

`SITE_URL` 从环境变量 `VITE_SITE_URL` 读取，缺省为占位地址 `https://vidgrab.example.com`。设置方式有两种：

```powershell
# 构建时临时指定
$env:VITE_SITE_URL = "https://你的域名"
cd frontend; npm run build:all
```

```dotenv
# 或写进项目根目录的 .env，之后每次构建都会生效
VITE_SITE_URL=https://你的域名
```

`frontend/vite.config.ts` 与 `frontend/vite.ssr.config.ts` 都把 `envDir` 指向项目根目录，因此可以直接复用后端使用的 `.env`。Vite 只向前端注入 `VITE_` 前缀的变量，`.env` 中的其它密钥不会出现在浏览器产物里。

域名在构建期写入 HTML 与 `sitemap.xml`，所以修改后必须重新构建，重启后端不会生效。
