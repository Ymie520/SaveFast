# SaveFast

基于 `yt-dlp` 的本地视频下载与 AI 解读工具：解析链接、选择清晰度、下载视频，并使用平台自带字幕生成总结摘要、字幕文本、思维导图和 AI 问答。

项目只使用平台已有字幕，不做语音转写（ASR）。不同平台的字幕、登录态和浏览器要求可能不同；没有可用平台字幕时，不会自动把音频送去转写。

## 首页效果

![SaveFast 首页效果](docs/assets/home.png)

## 技术栈

- 后端：Python 3.12 + FastAPI + Pydantic
- 下载：yt-dlp + ffmpeg + ffprobe
- 平台适配：YouTube、B站、抖音等 yt-dlp 支持的平台
- B站字幕：项目适配器按 `view → dm/view → subtitle JSON` 获取公开 CC/AI 字幕；Cookie 是可选的兼容配置
- AI：阿里云百炼 DashScope OpenAI 兼容接口，默认模型 `qwen3.8-flash`
- 前端：React 19 + TypeScript + Vite + Tailwind CSS 4
- 实时通信：SSE，下载和总结任务共用任务引擎

YouTube 参考 [free-video-downloader](https://github.com/liyupi/free-video-downloader) 的通用 `yt-dlp` 解析、下载和字幕读取方式，不额外接入 PO Token Provider 或第三方解析服务。实际可用性取决于目标站点当前规则、网络和视频限制；总结仍复用本项目已配置的大模型与任务引擎。

## 目录结构

- `backend/`：FastAPI 后端、下载、字幕、AI 总结和任务引擎
- `backend/main.py`：应用入口、API 路由注册、健康检查和前端静态托管
- `backend/config.py`：环境变量和默认配置
- `backend/models.py`：API 请求、响应和任务状态模型
- `backend/routers/`：解析、任务和 AI 解读 API 路由
- `frontend/src/`：React 页面、组件和前端 API 客户端
- `frontend/src/lib/seo.ts`：全站 TDK、canonical、结构化数据与 sitemap 的唯一真源
- `frontend/src/lib/guides.ts`：教程页正文数据
- `frontend/src/lib/faqs.ts`：常见问题数据，页面与 FAQPage 结构化数据共用
- `frontend/src/components/summary/`：总结摘要、字幕文本、思维导图和 AI 问答 Tab
- `frontend/public/`：站点图标与社交分享图
- `frontend/scripts/prerender.mjs`：构建期预渲染与 robots/sitemap 生成
- `frontend/vite.ssr.config.ts`：预渲染用的 SSR 构建配置
- `scripts/`：初始化、启动、构建、登录、素材生成和测试脚本
- `docs/`：补充资料，包含 [`docs/SEO-TDK.md`](docs/SEO-TDK.md) 的 TDK 规范表
- `downloads/`：下载任务产物，默认不提交
- `summaries/`：总结任务产物，默认不提交

解析出可用字幕轨道后，前端会默认选择一条轨道并尝试创建 AI 解读任务；这一步需要配置百炼 API Key。解读任务不要求先下载视频，下载和解读可以分别进行。结果页包含四个 Tab：

1. **总结摘要**：一句话结论、结构化摘要、标签和根据字幕时间映射出的章节。
2. **字幕文本**：读取已经获取的完整字幕，支持关键词搜索、时间跳转以及 SRT/VTT/TXT 导出。字幕取回后即可查看，不必等待模型总结完成；总结失败时，已经保存成功的字幕仍可读取和导出。
3. **思维导图**：总结完成后按需调用模型生成，并缓存到任务目录；支持缩放、拖动、复位、全屏以及 PNG/SVG 导出。当前没有节点展开/折叠交互。
4. **AI 问答**：基于同一任务的字幕进行流式多轮问答，校验并规整时间引用；问答历史会保存，页面刷新后可以继续查看，也可以手动清空。

总结任务的状态依次可能为 `queued`、`fetching_subtitle`、`summarizing`、`finished`，也可能进入 `error` 或 `cancelled`。取字幕成功后，系统会先把未截断的完整字幕写入 `subtitle.json`；送入总结模型的内容受 `SUMMARY_MAX_CHARS`（默认 60000 个字符）限制，过长时会在结果中标记为已截断。问答和思维导图复用总结结果中的模型输入片段，因此长字幕被截断时，它们也只覆盖这部分内容；字幕 Tab 和导出仍使用完整字幕。

## B站字幕和安全边界

B站字幕的公开请求链路为：视频信息 `view` → 当前分 P 的 `dm/view` → 签名字幕 JSON。默认依赖公开接口；如果在 `.env` 中配置 `BILIBILI_COOKIE`，Cookie 可能作为兼容信息附加到 B站 API 请求。适配器无法列出轨道时，当前字幕提取路径可以回退到 yt-dlp；已经列出轨道但字幕正文读取失败时，不能假定所有情况都会再次自动回退。字幕 CDN 请求不会携带登录 Cookie。

字幕地址带短期签名，只能在当前任务中即时读取，不会把签名地址持久化。应用只接受可信的 B站字幕域名及 HTTPS 重定向，不能把接口返回的任意地址直接交给 HTTP 客户端。

## 配置

在项目根目录创建 `.env`。修改 `.env` 后必须重启后端进程才会生效。

```dotenv
VIDGRAB_DASHSCOPE_API_KEY=你的百炼 API Key
```

本应用只读取 `VIDGRAB_DASHSCOPE_API_KEY`，不会把系统中的通用 `DASHSCOPE_API_KEY` 当作本应用密钥。模型端点和模型名可通过 `LLM_BASE_URL`、`LLM_MODEL` 覆盖；总结超时和输入字符上限可通过 `LLM_TIMEOUT`、`SUMMARY_MAX_CHARS` 调整。

### 账号认证（第一阶段）

第一阶段已经加入 SQLite 账号与会话基础设施，数据库默认写入 `data/savefast.sqlite3`，该目录不会提交。账号字段包括用户名、邮箱、密码哈希、邮箱验证状态和用户角色；登录支持用户名或邮箱。旧数据库账号在服务启动时自动生成稳定用户名，不影响旧邮箱登录。

账号接口包括注册、登录、退出、当前账号、邮箱验证、重发验证邮件、申请找回密码和重置密码。管理员后台位于 `/admin`，通过 `.env` 的 `ADMIN_EMAIL` 指定管理员邮箱后，服务启动时授予管理员角色。后台可查看用户、有效会话、会员权益和每日用量，并可对普通用户执行禁用、启用、发送一次性密码重置链接和彻底删除操作；管理员不能操作自己、最后一个管理员或其他管理员账号。删除用户时会同步清理其会话、认证令牌、任务归属、会员、订单、用量记录以及下载和总结产物。管理员发起密码重置后，用户现有会话会失效，必须使用一次性链接设置新密码后才能重新登录。

本地开发需要配置 SMTP 才能收到验证邮件。可以使用 Mailpit 等本地邮件捕获器：

```dotenv
SMTP_HOST=127.0.0.1
SMTP_PORT=1025
SMTP_STARTTLS=false
EMAIL_FROM=SaveFast <no-reply@localhost>
```

正式部署必须使用 HTTPS，并配置真实 SMTP；会话 Cookie 在 `COOKIE_SECURE=true` 时只通过 HTTPS 发送。密码只保存为 Argon2 哈希，数据库不会保存明文密码。

### 会员与每日次数（第三阶段）

系统支持 Stripe 一次性人民币支付，不自动续费。Plus 为 ¥19/30 天，Pro 为 ¥49/30 天；会员有效期内不能重复购买，到期后才能再次购买。每日次数按北京时间（`Asia/Shanghai`）每天 00:00 刷新，未使用不结转：免费用户为解析 5、下载任务 5、总结 1、思维导图 1、问答 5；Plus 为 30、30、5、5、30；Pro 为 100、100、15、15、100。

需要在 `.env` 中配置 Stripe 测试密钥、两个 CNY 一次性 Price ID 和 Webhook Secret：

```dotenv
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PRICE_PLUS=price_...
STRIPE_PRICE_PRO=price_...
STRIPE_WEBHOOK_SECRET=whsec_...
PUBLIC_BASE_URL=http://127.0.0.1:5173
COOKIE_SECURE=false
```

Webhook 本地转发命令：

```powershell
stripe listen --forward-to http://127.0.0.1:8000/api/billing/webhook
```

全额退款会撤销对应会员权益、剩余时间和未用次数；部分退款保留会员权益并记录退款金额。真实支付仍需 Stripe 账户支持 CNY、正式域名、HTTPS 和正式 Webhook 配置。


```dotenv
BILIBILI_COOKIE=SESSDATA=你的值
```

也可以运行扫码登录助手：

```powershell
.venv\Scripts\python.exe scripts/bilibili_login.py
```

常用运行参数还包括：

- `PARSE_TIMEOUT`：平台解析超时时间，默认 45 秒。
- `MAX_CONCURRENT_DOWNLOADS`：下载线程并发数，默认 2。
- `JOB_TTL_HOURS`：终态任务保留时间，默认 24 小时。
- `MAX_VIDEO_DURATION`：单个视频最大时长的预留配置，当前尚未接入实际限制逻辑。
- `DOUYIN_COOKIE_BROWSER`、`DOUYIN_COOKIE_FILE` 和 `DOUYIN_COOKIE`：抖音浏览器会话或 Cookie 配置。
- `VIDGRAB_FFMPEG_DIR` 或 `FFMPEG_DIR`：指定同时包含 `ffmpeg` 与 `ffprobe` 的目录。
- `PUBLIC_DEPLOY`、`FREE_DAILY_QUOTA`：公网部署预留字段；当前不会自动提供用户鉴权、限流或配额系统。

`.env`、浏览器登录态、下载产物、总结产物和前端构建物均不会提交到 Git。

## 如何运行

首次初始化：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```

初始化脚本会准备 Python 3.12 虚拟环境、安装后端依赖、预热 `ffmpeg`/`ffprobe` 和安装前端依赖。可以使用 `-SkipFrontend` 或 `-SkipFFmpeg` 跳过对应步骤。

开发模式：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
```

开发脚本会同时启动后端和 Vite 前端：

- 前端：`http://127.0.0.1:5173`
- API 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/health`

需要改端口时，可以使用 `scripts/dev.ps1 -BackendPort 8001 -FrontendPort 5174`。开发前端通过 Vite 代理 `/api` 请求。

生产构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

构建完成后启动单端口服务：

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

也可以直接构建并启动：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1 -Serve
```

生产模式访问 `http://127.0.0.1:8000`。后端会在模块导入时判断 `frontend/dist` 是否存在，因此修改前端后必须先重新构建，再重启后端；否则后端只会返回“前端尚未构建”的提示。

`build.ps1` 在 `vite build` 之后会自动执行 SSR 构建与预渲染，为每个静态路由生成带独立 TDK 的 HTML，并产出 `robots.txt` 与 `sitemap.xml`。脚本结束前会校验这些产物是否齐全。

## SEO 与 GEO 优化

站点的标题、描述、关键词、canonical 和结构化数据统一由 [`frontend/src/lib/seo.ts`](frontend/src/lib/seo.ts) 定义，被三处共用：构建期预渲染、客户端路由切换时的标签同步，以及 TDK 规范文档。**修改任何页面文案只需改这一个文件。**

面向生成式引擎优化（GEO）的产品事实和机器可读内容统一由 [`frontend/src/lib/geo.ts`](frontend/src/lib/geo.ts) 定义。完整构建会额外生成根目录的 `llms.txt` 和 `llms-full.txt`，其中包含产品定义、已上线能力、平台条件、明确限制、教程和常见问题入口；这些文件是补充索引，不替代公开 HTML 页面，也不保证任何 AI 平台必然引用。

公开内容默认由 `robots.txt` 允许搜索引擎和 AI 抓取器访问，只屏蔽 `/api/`、`/summary/` 和历史 `/tasks` 路径。正式部署前必须配置真实域名，否则 canonical、sitemap、Open Graph 和机器可读文件中的绝对地址仍是占位地址。

### 配置正式域名

`SITE_URL` 决定 canonical、`og:url` 与 sitemap 中的绝对地址。项目默认使用占位地址 `https://vidgrab.example.com`，**上线前必须改成真实域名**，否则这些绝对地址指向一个不存在的站点。

两种设置方式，任选其一：

```powershell
# 方式一：临时环境变量，只对本次构建生效
$env:VITE_SITE_URL = "https://你的域名"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

```dotenv
# 方式二：写进项目根目录的 .env，之后每次构建都会生效
VITE_SITE_URL=https://你的域名
```

Vite 只把 `VITE_` 开头的变量注入前端代码，其它变量（例如 `VIDGRAB_DASHSCOPE_API_KEY`）不会被带进浏览器产物，因此共用同一个 `.env` 是安全的。

修改后必须重新构建，因为域名是在构建期写进 HTML 的，不是运行时读取。

### 构建产物

预渲染会在 `frontend/dist/` 下生成：

- 16 份路由 HTML：`index.html`、`features/`、`about/`、`guide/`、`guide/<slug>/`、`faq/`、`plans/`、`privacy/`、`terms/`，以及 `home/`、`download/` 和 noindex 的 `summary/`
- `llms.txt`：产品事实、平台条件、明确边界和公开页面索引
- `llms-full.txt`：产品说明、教程和常见问题的完整纯文本汇总
- `robots.txt`：允许抓取页面资源，禁止 `/api/`、`/summary/`、`/tasks`
- `sitemap.xml`：只收录规范页
- `favicon.svg`、`favicon.ico`、`apple-touch-icon.png`、`og-cover.png`

预渲染的意义是让不支持 JavaScript 的搜索引擎（例如百度）也能在 HTML 源码里读到完整正文，而不仅是空挂载点。

### 重复内容处理

`/`、`/home`、`/download` 渲染的是同一个页面。三者的 canonical 都指向 `/`，sitemap 只收录 `/`，避免自我竞争。`/summary/<任务ID>` 属于用户私有结果页，带 `noindex, nofollow` 与 `X-Robots-Tag` 响应头。

### 新增教程页

在 [`frontend/src/lib/guides.ts`](frontend/src/lib/guides.ts) 的 `GUIDES` 数组中增加一项即可：路由、TDK、`Article` 结构化数据和 sitemap 条目会一起自动派生。教程列表页的分组需要在 `GUIDE_GROUPS` 中把新的 slug 加进去才会显示。

### 重新生成图标素材

```powershell
.venv\Scripts\python.exe scripts/seo_assets.py
```

脚本依赖 Pillow，只在本机生成时临时需要，产物是提交到版本库的静态文件，因此不写入 `requirements.txt`。色值取自 `frontend/src/styles/theme.css`，改主题色时需要同步脚本顶部的常量。

### 上线后需要手动完成

自动化只能覆盖标记与结构，以下步骤必须在有正式域名后人工执行：把 `sitemap.xml` 提交到 Google Search Console、百度搜索资源平台、Bing Webmaster Tools 和 360、搜狗；用 Google Rich Results Test 验证结构化数据；用 PageSpeed Insights 检查 Core Web Vitals；配置 HTTPS 与 301 重定向。完整清单见 [`docs/SEO-TDK.md`](docs/SEO-TDK.md) 第六节。

## 任务产物和恢复

下载与总结使用同一套任务引擎，但产物分开保存：

- 下载任务：`downloads/<任务ID>/`
- 总结任务：`summaries/<任务ID>/`

总结任务目录中的文件按需出现：

- `job.json`：任务状态、元数据和总结请求参数，用于重启后恢复任务记录。
- `subtitle.json`：已获取的完整字幕，成功取字幕后先写入。
- `summary.json`：总结成功后的结构化结果。
- `mindmap.json`：思维导图生成后的缓存结果。
- `qa.json`：问答会话历史，首次问答后创建。

服务重启时会重新扫描 `downloads/` 和 `summaries/`。上次运行中仍处于进行中的任务会被标记为错误并提示“服务重启导致任务中断”，不会自动续跑；已完成、失败或取消的任务记录可以恢复。后台每小时清理一次超过 `JOB_TTL_HOURS` 的终态任务，默认保留 24 小时。任务中心也支持手动删除任务及其产物。

这是基于本地文件的单实例任务记录方案，不提供多进程实例之间的共享调度或数据库事务。

## 测试

### 本地离线回归

以下脚本不依赖真实视频平台；其中总结、问答和思维导图冒烟测试会启动本地假模型服务，并创建、读取、清理任务产物，不应当视为纯只读检查：

```powershell
.venv\Scripts\python.exe scripts/bilibili_subtitles_test.py
.venv\Scripts\python.exe scripts/regression_test.py
.venv\Scripts\python.exe scripts/subtitle_parser_test.py
.venv\Scripts\python.exe scripts/summarizer_test.py
.venv\Scripts\python.exe scripts/llm_client_test.py
.venv\Scripts\python.exe scripts/qa_mindmap_test.py
.venv\Scripts\python.exe scripts/summary_smoke_test.py
```

### 前端检查

```powershell
cd frontend
npm run typecheck
npm run build:all
```

`build:all` 会依次执行客户端构建、SSR 构建和预渲染。只验证界面样式时可以单独用 `npm run build`。

### 真实平台验证

以下脚本需要网络或正在运行的本地服务，和离线回归分开执行：

```powershell
.venv\Scripts\python.exe scripts/youtube_smoke_test.py
.venv\Scripts\python.exe scripts/youtube_smoke_test.py --download
.venv\Scripts\python.exe scripts/douyin_e2e_test.py
```

YouTube 脚本直接使用 `yt-dlp`，带 `--download` 时会下载临时文件并在结束后清理。抖音端到端脚本需要先启动 `8000` 端口后端、本机浏览器会话和可用的 `ffprobe`，可能在 `downloads/` 中留下任务产物。B站字幕单元测试使用假请求，不代表当前真实平台接口一定可用；真实平台验证应记录具体视频、字幕轨道和日期。

## 当前进度

查看 [`docs/TODO.md`](docs/TODO.md)。
