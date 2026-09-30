# VidGrab

基于 `yt-dlp` 的本地视频下载与 AI 解读工具：解析链接、选择清晰度、下载视频，并使用平台自带字幕生成总结摘要、字幕文本、思维导图和 AI 问答。

项目只使用平台已有字幕，不做语音转写（ASR）。不同平台的字幕、登录态和浏览器要求可能不同；没有可用平台字幕时，不会自动把音频送去转写。

## 技术栈

- 后端：Python 3.12 + FastAPI + Pydantic
- 下载：yt-dlp + ffmpeg + ffprobe
- 平台适配：YouTube、B站、抖音等 yt-dlp 支持的平台
- B站字幕：项目适配器按 `view → dm/view → subtitle JSON` 获取公开 CC/AI 字幕；Cookie 是可选的兼容配置
- AI：阿里云百炼 DashScope OpenAI 兼容接口，默认模型 `qwen3.8-flash`
- 前端：React 19 + TypeScript + Vite + Tailwind CSS 4
- 实时通信：SSE，下载和总结任务共用任务引擎

运行前需要 Python 3.12 和 npm。YouTube 解析还需要 Node.js 22+ 或 Deno 2.3+ 作为 JavaScript runtime；抖音解析需要本机已安装 Edge 或 Chrome。`ffmpeg` 与 `ffprobe` 必须同时可用，只有其中一个不可用时仍视为工具链未就绪。

## 目录结构

- `backend/`：FastAPI 后端、下载、字幕、AI 总结和任务引擎
- `backend/main.py`：应用入口、API 路由注册、健康检查和前端静态托管
- `backend/config.py`：环境变量和默认配置
- `backend/models.py`：API 请求、响应和任务状态模型
- `backend/routers/`：解析、任务和 AI 解读 API 路由
- `frontend/src/`：React 页面、组件和前端 API 客户端
- `frontend/src/components/summary/`：总结摘要、字幕文本、思维导图和 AI 问答 Tab
- `scripts/`：初始化、启动、构建、登录和测试脚本
- `docs/`：补充资料；当前进度以 `TODO.md` 为准
- `downloads/`：下载任务产物，默认不提交
- `summaries/`：总结任务产物，默认不提交

## AI 解读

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

B站公开字幕接口无法取得某条字幕时，可以配置 Cookie 作为兼容方案：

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
npm run build
```

### 真实平台验证

以下脚本需要网络或正在运行的本地服务，和离线回归分开执行：

```powershell
.venv\Scripts\python.exe scripts/youtube_smoke_test.py
.venv\Scripts\python.exe scripts/youtube_smoke_test.py --download
.venv\Scripts\python.exe scripts/douyin_e2e_test.py
```

YouTube 脚本需要 `yt-dlp-ejs` 和 Node/Deno；带 `--download` 时会下载临时文件并在结束后清理。抖音端到端脚本需要先启动 `8000` 端口后端、本机浏览器会话和可用的 `ffprobe`，可能在 `downloads/` 中留下任务产物。B站字幕单元测试使用假请求，不代表当前真实平台接口一定可用；真实平台验证应记录具体视频、字幕轨道和日期。

## 当前进度

查看 [`TODO.md`](TODO.md)。
