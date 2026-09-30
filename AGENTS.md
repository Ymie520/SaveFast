# VidGrab AI 协作入口

> 项目概览、运行方式和开发规范见 [`README.md`](README.md)。
> 当前进度和待办见 [`TODO.md`](TODO.md)。
>
> 所有回答、注释和报错说明使用简体中文。

## 项目定位

VidGrab 是基于 `yt-dlp` 的本地视频下载与 AI 解读工具：

- 解析链接、选择清晰度、下载视频和音频。
- B站、YouTube 等平台字幕可导出或内嵌到视频。
- 解析后自动生成总结摘要、字幕文本、思维导图和 AI 问答。
- 只使用平台自带字幕，不做 ASR 语音转写。

## 关键目录

- `backend/`：FastAPI、下载、字幕、AI 和任务引擎。
- `backend/bilibili_subtitles.py`：B站公开字幕适配器。
- `backend/ytdlp_service.py`：yt-dlp 解析、下载和字幕内嵌。
- `backend/jobs.py`：下载与总结任务、SSE、取消、持久化。
- `backend/summarizer.py`：AI 总结和章节时间映射。
- `backend/qa.py`：AI 问答和时间引用校验。
- `backend/mindmap.py`：思维导图生成和裁剪。
- `frontend/src/`：React 页面与组件。
- `frontend/src/components/summary/`：四个 AI 解读 Tab。
- `scripts/`：启动、构建、登录和回归测试。

## 必须遵守

1. 使用 `.venv\Scripts\python.exe`，不要使用系统 Python 或 Anaconda。
2. `ffmpeg` 和 `ffprobe` 必须同时可用；不要修改 yt-dlp 源码。
3. 每个下载任务创建独立的 `YoutubeDL` 实例，不共享实例。
4. 前端颜色只改 `frontend/src/styles/theme.css`，组件不写死颜色值。
5. 总结任务和下载任务共用任务引擎，前端根据 `job.kind` 分流。
6. 总结任务进行中状态包括 `fetching_subtitle` 和 `summarizing`。
7. B站字幕优先走 `view → dm/view → subtitle JSON`；失败时再使用 Cookie/yt-dlp 回退。
8. B站字幕签名 URL 只即时读取，不落盘；Cookie 不发送到字幕 CDN。
9. `embedsubtitles` 在库调用中不会自动注册后处理器，内嵌字幕必须显式注册 `FFmpegEmbedSubtitle`。
10. 没有平台字幕时给出中文提示，不要引入 ASR 作为默认回退。
11. 改完后端必须确认 `8000` 端口运行的是最新项目进程，并检查 `/openapi.json`。

## 常用命令

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
.venv\Scripts\python.exe scripts/regression_test.py
cd frontend; npm run typecheck; npm run build
```

## 敏感和生成文件

`.env`、`.browser-profile/`、`downloads/`、`summaries/`、`frontend/dist/`、`node_modules/` 和日志文件不提交到 Git。
