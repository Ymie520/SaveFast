# VidGrab

基于 `yt-dlp` 的本地视频下载与 AI 解读工具：解析链接、选择清晰度、下载视频，并使用平台自带字幕生成总结摘要、字幕文本、思维导图和 AI 问答。

项目只使用平台已有字幕，不做语音转写（ASR）。

## 技术栈

- 后端：Python 3.12 + FastAPI + Pydantic
- 下载：yt-dlp + ffmpeg + ffprobe
- 平台适配：YouTube、B站、抖音等 yt-dlp 支持的平台
- B站字幕：公开 `view → dm/view → subtitle JSON`，Cookie 仅作为备用方案
- AI：阿里云百炼 DashScope OpenAI 兼容接口，默认模型 `qwen3.8-flash`
- 前端：React 19 + TypeScript + Vite + Tailwind CSS 4
- 实时通信：SSE，下载和总结任务共用任务引擎

## 目录结构

- `/backend` - FastAPI 后端、下载、字幕、AI 总结和任务引擎
- `/backend/routers` - API 路由
- `/frontend/src` - React 页面、组件和前端 API 客户端
- `/scripts` - 初始化、启动、构建和回归测试脚本
- `/docs` - 补充资料；开发进度见 `TODO.md`
- `/downloads` - 下载产物，已忽略
- `/summaries` - 总结产物，已忽略

## AI 解读

解析视频后会自动创建解读任务，结果页包含四个 Tab：

1. **总结摘要**：一句话结论、结构化摘要、标签和带时间戳的章节。
2. **字幕文本**：完整字幕、关键词搜索、时间跳转和 SRT/VTT/TXT 导出。
3. **思维导图**：自动生成层级结构，支持展开、缩放、拖动、全屏及 PNG/SVG 导出。
4. **AI 问答**：基于同一份字幕进行流式多轮问答，并校验时间引用。

## 开发规范

- 始终使用 `.venv\Scripts\python.exe`，不要使用系统 Python 或 Anaconda。
- 不修改 yt-dlp 源码；所有定制通过 `ydl_opts` 或项目适配器完成。
- 每个下载任务创建独立的 `YoutubeDL` 实例。
- ffmpeg 和 ffprobe 必须同时可用。
- 前端配色只修改 `frontend/src/styles/theme.css`，组件不写死颜色值。
- 总结任务与下载任务共用任务引擎，前端必须根据 `job.kind` 区分两者。
- B站字幕签名 URL 只用于即时读取，不落盘；Cookie 不发送到字幕 CDN。
- 没有平台字幕的视频不能生成 AI 解读，不引入 ASR 作为默认回退。

## 配置

在项目根目录创建 `.env`：

```dotenv
VIDGRAB_DASHSCOPE_API_KEY=你的百炼 API Key
```

B站公开字幕接口无法取得某条字幕时，可配置登录 Cookie：

```dotenv
BILIBILI_COOKIE=SESSDATA=你的值
```

也可以运行扫码登录助手：

```powershell
.venv\Scripts\python.exe scripts/bilibili_login.py
```

`.env`、浏览器登录态、下载产物、总结产物和前端构建物均不会提交到 Git。

## 如何运行

首次初始化：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```

开发模式：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
```

访问：

- 前端：`http://127.0.0.1:5173`
- API 文档：`http://127.0.0.1:8000/docs`

生产构建：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

## 测试

```powershell
.venv\Scripts\python.exe scripts/bilibili_subtitles_test.py
.venv\Scripts\python.exe scripts/regression_test.py
.venv\Scripts\python.exe scripts/subtitle_parser_test.py
.venv\Scripts\python.exe scripts/llm_client_test.py
.venv\Scripts\python.exe scripts/qa_mindmap_test.py
.venv\Scripts\python.exe scripts/summary_smoke_test.py
cd frontend
npm run typecheck
npm run build
```

## 当前进度

查看 [`TODO.md`](TODO.md)。
