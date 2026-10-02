# SaveFast AI 协作入口

> 项目概览、运行方式和开发规范见 [`README.md`](README.md)。
> 当前进度和待办见 [`docs/TODO.md`](TODO.md)。
>
> 所有回答、注释和报错说明使用简体中文。

## 项目定位

SaveFast 是基于 `yt-dlp` 的本地视频下载与 AI 解读工具：

- 解析链接、选择清晰度、下载视频和音频。
- B站、YouTube、抖音等平台字幕可导出或内嵌到视频。
- 解析后自动生成总结摘要、字幕文本、思维导图和 AI 问答。
- 只使用平台自带字幕，不做 ASR 语音转写。

## 关键目录和入口

### 后端

- `backend/main.py`：FastAPI 应用入口、生命周期、健康检查和前端静态托管。
- `backend/config.py`：环境变量和默认配置；改动 `.env` 后需要重启后端。
- `backend/models.py`：API 契约、任务类型和任务状态。
- `backend/jobs.py`：下载与总结任务、线程池、SSE、取消、删除、持久化和过期清理。
- `backend/bilibili_subtitles.py`：B站公开字幕适配器。
- `backend/ytdlp_service.py`：yt-dlp 解析、下载、字幕提取和字幕内嵌。
- `backend/summarizer.py`：AI 总结、章节时间映射和 Markdown 导出。
- `backend/qa.py`：AI 问答、流式输出和时间引用校验。
- `backend/mindmap.py`：思维导图生成、结构裁剪和结果模型。
- `backend/routers/summaries.py`：总结、字幕、问答、思维导图和重试 API。
- `backend/routers/`：解析和任务 API 路由。

### 前端

- `frontend/src/components/home/InlineDownloader.tsx`：解析结果、字幕轨道选择、下载和解析页内 AI 解读。
- `frontend/src/components/jobs/JobsPanel.tsx`：任务列表、筛选、刷新、SSE 实时状态和任务操作面板，嵌入「使用」页的任务中心 Tab。
- `frontend/src/components/summary/AiInsightPanel.tsx`：四个 AI 解读 Tab 的共用面板。
- `frontend/src/components/summary/MindmapCanvas.tsx`：思维导图缩放、拖动、全屏和导出。
- `frontend/src/components/layout/SeoManager.tsx`：路由切换时同步 title 与 meta 的无渲染组件。
- `frontend/src/views/HomeView.tsx`：带宣传语的统一使用主界面，包含解析入口、解析下载/任务中心 Tab 和工作流说明；`/`、`/download`、`/home` 共用。
- `frontend/src/views/AboutView.tsx`：公开产品说明页，集中说明产品定位、能力、平台条件、数据处理和明确边界。
- `frontend/src/views/DownloadView.tsx`：旧版独立使用页实现，当前路由已由 `HomeView` 统一承载。
- `frontend/src/views/FaqView.tsx`：常见问题页，数据来自 `lib/faqs.ts`，桌面端采用两列卡片。
- `frontend/src/views/GuideView.tsx`：教程中心与教程详情页，包含面包屑、相关教程和侧栏内链。
- `frontend/src/views/PrivacyView.tsx`：隐私政策页，说明本地存储与模型调用范围。
- `frontend/src/views/TermsView.tsx`：使用条款页，说明版权责任与能力边界。
- `frontend/src/views/SummaryView.tsx`：独立总结结果页和失败重试入口。
- `frontend/src/views/SummaryIndexView.tsx`：`/summary` 不带任务 ID 时的指引页。
- `frontend/src/lib/api.ts`：API 客户端。
- `frontend/src/lib/types.ts`：前端 API 类型，与后端模型同步。
- `frontend/src/lib/seo.ts`：全站 TDK、canonical、结构化数据和 sitemap 的唯一真源。
- `frontend/src/lib/geo.ts`：产品事实、平台边界与 `llms.txt`/`llms-full.txt` 的机器可读内容唯一真源。
- `frontend/src/lib/useSeo.ts`：客户端路由切换时的 SEO 标签同步。
- `frontend/src/lib/guides.ts`：教程正文数据，教程路由与 TDK 由此派生。
- `frontend/src/lib/faqs.ts`：常见问题数据，页面与 FAQPage 结构化数据共用。
- `frontend/src/entry-server.tsx`：预渲染入口，用 `StaticRouter` 渲染指定路径。
- `frontend/scripts/prerender.mjs`：生成各路由 HTML、robots.txt 与 sitemap.xml。
- `frontend/vite.ssr.config.ts`：SSR 构建配置，产物为 `dist-ssr/entry-server.js`。
- `frontend/src/lib/useJobStream.ts`：SSE 和轮询状态订阅。
- `frontend/src/lib/subtitleExport.ts`：字幕导出。
- `frontend/src/styles/theme.css`：唯一的前端主题颜色入口。

### 脚本

- `scripts/setup.ps1`：初始化虚拟环境、后端依赖、媒体工具和前端依赖。
- `scripts/dev.ps1`：开发模式启动后端和 Vite。
- `scripts/build.ps1`：前端类型检查、生产构建、SSR 预渲染和单端口启动。
- `scripts/seo_assets.py`：生成站点图标与社交分享图，需要临时安装 Pillow。
- `scripts/bilibili_login.py`：B站扫码登录辅助工具。
- `scripts/` 下的 `*_test.py`：离线回归、模拟冒烟和真实平台验证脚本，执行前先查看脚本顶部说明。

## 必须遵守

1. 始终使用 `.venv\Scripts\python.exe`，不要使用系统 Python 或 Anaconda。后端脚本、测试和手动命令都遵循这一点。
2. `ffmpeg` 和 `ffprobe` 必须同时可用；优先使用项目的工具链解析逻辑，不要只验证其中一个，也不要修改 yt-dlp 源码。
3. 每个下载任务创建独立的 `YoutubeDL` 实例，不共享实例。所有 yt-dlp 定制通过 `ydl_opts` 或项目适配器完成。
4. 总结任务和下载任务共用 `backend/jobs.py` 的任务引擎；前端和 API 必须根据 `job.kind` 区分 `download` 与 `summary`，不能另起一套平行任务状态。
5. 总结任务的进行中状态包括 `queued`、`fetching_subtitle` 和 `summarizing`；失败、取消和完成后应清理不再适用的阶段文案。
6. B站字幕读取以项目适配器的 `view → dm/view → subtitle JSON` 链路为准。未配置 Cookie 时使用公开请求；配置 `BILIBILI_COOKIE` 后可以作为 B站 API 请求的兼容补充。适配器无法列出轨道时，当前提取路径可以回退到 yt-dlp；已经列出轨道但正文读取失败时，不能把自动回退写成无条件保证。新增回退逻辑时必须在实现、错误提示和测试中同时体现。
7. B站字幕签名 URL 只用于即时读取，不落盘；Cookie 只能发送给 B站 API，不能发送到字幕 CDN。所有字幕重定向和域名校验必须保持安全边界。
8. 通过 yt-dlp 库调用内嵌字幕时，不能只设置 `embedsubtitles` 选项；必须显式注册 `FFmpegEmbedSubtitle` 后处理器。B站公开接口字幕允许沿用项目已有的直接 ffmpeg 内嵌路径，但完成后必须用 `ffprobe` 确认实际字幕流。
9. 没有平台字幕时给出中文、可操作的提示，不要引入 ASR 作为默认回退。抖音通常没有字幕时，应明确说明本项目不会转写音频。
10. 完整字幕与模型输入必须分开处理：`subtitle.json` 保存已取回的完整字幕；模型输入可以受 `SUMMARY_MAX_CHARS` 截断。字幕查看、搜索和导出不能误用截断后的总结片段。
11. API 契约变更必须同时检查 `backend/models.py`、相关路由、`frontend/src/lib/types.ts` 和调用组件；状态名、字段名和错误提示不能只改一端。
12. 前端颜色只改 `frontend/src/styles/theme.css`，组件中不写死颜色值。新增组件沿用现有主题变量和 UI 组件。
13. 不要把当前未实现的能力写成已完成：思维导图当前支持缩放、拖动、全屏和 PNG/SVG 导出，但没有节点展开/折叠；用户注册、限流、配额、支付和字幕翻译仍未完成。
14. 修改后端后必须确认 `8000` 端口运行的是最新项目进程，并检查 `/openapi.json`；如果改动了前端生产资源，还要先重新构建 `frontend/dist` 再重启后端。
15. 所有新增回答、注释、日志和面向用户的错误说明使用简体中文；环境变量名、API 路径、命令和代码标识符按实际名称保留。
16. SEO 文案（标题、描述、关键词、canonical、结构化数据）统一在 `frontend/src/lib/seo.ts` 维护，不要在组件或 `frontend/index.html` 里各写一份。教程正文写在 `frontend/src/lib/guides.ts`，常见问题写在 `frontend/src/lib/faqs.ts`。
17. `FAQPage` 结构化数据必须与页面上真实渲染的问答一致，两者都取自 `lib/faqs.ts`。不要把没有真实数据的 `AggregateRating`、`Review` 或虚构作者信息写进结构化数据。
18. 改动前端后需要走完整构建流程（`scripts/build.ps1` 或 `npm run build:all`），否则预渲染产物的 TDK 会与源码不一致。预渲染失败时后端只会返回旧的 `dist`。
19. `/summary/<任务ID>` 是用户私有结果页，必须保持 `noindex`；`/`、`/home`、`/download` 的 canonical 都指向 `/`，不要给别名页写自指 canonical。

## 常用命令

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
.venv\Scripts\python.exe scripts/regression_test.py
.venv\Scripts\python.exe scripts/summary_smoke_test.py
cd frontend; npm run typecheck; npm run build:all
```

后端修改后的最低检查建议：

1. 使用 `.venv\Scripts\python.exe` 启动或重启后端。
2. 确认 `http://127.0.0.1:8000/openapi.json` 已包含最新路由和字段。
3. 访问 `http://127.0.0.1:8000/api/health`，确认 `ffmpeg` 与 `ffprobe` 都是可用状态。
4. 按改动范围执行对应的离线回归；真实平台验证脚本需要网络、浏览器或正在运行的服务时，单独记录前提。

## 敏感和生成文件

`.env`、`.browser-profile/`、`downloads/`、`summaries/`、`frontend/dist/`、`node_modules/`、`__pycache__/` 和日志文件不提交到 Git。测试产生的临时任务目录也应在测试结束后清理，不要把真实 Cookie、签名字幕 URL 或下载产物写入文档和源码。
