"""任务注册表：并发调度、进度回传、取消、SSE 事件分发。

设计要点
--------
- **线程池隔离**：yt-dlp 是同步阻塞的，靠 ThreadPoolExecutor 并发。
  并发数由 config.MAX_CONCURRENT_DOWNLOADS 控制（默认 2）。
- **每任务独立实例**：真正的 YoutubeDL 实例在 ytdlp_service.download 内部创建，
  本模块只负责调度与状态维护。
- **落盘持久化**：每个任务的元数据写 job.json，进程重启后列表仍可恢复。
  这是「不用数据库」的轻量方案，代价是不支持多实例横向扩展。
- **SSE 扇出**：每个订阅者拿到独立的 queue.Queue，避免多标签页互相抢消息。
"""

from __future__ import annotations

import json
import logging
import queue
import shutil
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from yt_dlp.utils import DownloadCancelled

from . import ytdlp_service
from .config import settings
from .llm_client import LLMCancelled
from .models import JobDetail, JobKind, JobMode, JobStatus, MindmapResult, SubtitleDocument, SummaryResult, SummarySegment
from .mindmap import MindmapInput, run_mindmap
from .summarizer import SummaryError, SummaryInput, run_summary
from .subtitle_parser import build_segments, parse_subtitle, truncate_segments
from .ytdlp_service import DownloadFailed, NoSubtitleError, ProgressInfo, SubtitleError

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


class Job:
    """单个下载任务的运行时状态。

    线程模型：worker 线程写，HTTP 线程读。所有字段访问都持锁。
    """

    def __init__(
        self,
        job_id: str,
        url: str,
        format_id: Optional[str],
        mode: JobMode,
        *,
        title: Optional[str] = None,
        thumbnail: Optional[str] = None,
        platform: Optional[str] = None,
        format_label: Optional[str] = None,
        subtitle_language: Optional[str] = None,
        subtitle_is_auto: bool = False,
        owner_user_id: Optional[str] = None,
        kind: JobKind = JobKind.DOWNLOAD,
        summary_request: Optional[dict[str, Any]] = None,
    ) -> None:
        self.id = job_id
        self.url = url
        self.kind = kind
        self.format_id = format_id
        self.mode = mode
        # 任务归属是权限判断的唯一来源；旧版任务缺失时保持 None，不对新用户暴露。
        self.owner_user_id = owner_user_id
        self.title = title or "解析中…"
        self.thumbnail = thumbnail
        self.platform = platform
        self.format_label = format_label
        # 期望内嵌的字幕轨道（解析阶段用户选定），以及实际是否内嵌成功。
        # 两者分开存：yt-dlp 不保证一定拿到字幕（限流、需要登录态），
        # 界面必须能如实区分「要下但没下到」与「下到了」。
        self.subtitle_language = subtitle_language
        self.subtitle_is_auto = subtitle_is_auto
        self.subtitle_embedded = False

        self.status = JobStatus.QUEUED
        self.progress: Optional[float] = None
        self.downloaded_bytes = 0
        self.total_bytes: Optional[int] = None
        self.speed: Optional[float] = None
        self.eta: Optional[int] = None
        self.elapsed: Optional[float] = None
        self.filename: Optional[str] = None
        self.filesize: Optional[int] = None
        self.error: Optional[str] = None
        self.stream_index = 1
        self.phase: Optional[str] = None
        # 总结任务的细阶段文案（「正在取字幕」等）。下载任务保持 None。
        self.stage: Optional[str] = None

        # 总结任务的输入参数（url/language/is_auto/时长等），随 job.json 一起落盘，
        # 这样进程重启后仍能知道该任务原本要总结什么。
        self.summary_request: dict[str, Any] = dict(summary_request or {})
        # 总结结果。体积较大，单独存 summary.json，不进 job.json。
        self.summary_result: Optional[SummaryResult] = None
        self.subtitle_document: Optional[SubtitleDocument] = None
        self.summary_preview: Optional[str] = None
        # 思维导图。按需生成，单独存 mindmap.json。
        self.mindmap: Optional[MindmapResult] = None
        # 同一任务的导图只会生成一次。多个请求同时点开导图 Tab 时，
        # 用这把锁把并发的模型调用串起来，避免重复消耗额度。
        self.mindmap_lock = threading.Lock()
        # 问答会话。懒加载，存在 qa.json 里；内存里只保留一份副本。
        self.conversation: Optional[list[dict[str, Any]]] = None

        self.created_at = _now()
        self.updated_at = self.created_at

        self.cancel_event = threading.Event()
        self._deleted = threading.Event()
        self._lock = threading.RLock()

        # 下载产物与总结结果分目录，便于各自独立清理与统计
        base = settings.summaries_dir if kind is JobKind.SUMMARY else settings.download_dir
        self.output_dir = Path(base) / job_id

    # -- 状态读写 ---------------------------------------------------------

    def is_deleted(self) -> bool:
        return self._deleted.is_set()

    def mark_deleted(self) -> None:
        self._deleted.set()
        self.cancel_event.set()

    def snapshot(self) -> JobDetail:
        with self._lock:
            return JobDetail(
                id=self.id,
                url=self.url,
                kind=self.kind,
                title=self.title,
                thumbnail=self.thumbnail,
                platform=self.platform,
                format_id=self.format_id,
                format_label=self.format_label,
                mode=self.mode,
                status=self.status,
                progress=self.progress,
                downloaded_bytes=self.downloaded_bytes,
                total_bytes=self.total_bytes,
                speed=self.speed,
                eta=self.eta,
                elapsed=self.elapsed,
                filename=self.filename,
                filesize=self.filesize,
                error=self.error,
                stream_index=self.stream_index,
                phase=self.phase,
                subtitle_language=self.subtitle_language,
                subtitle_is_auto=self.subtitle_is_auto,
                subtitle_embedded=self.subtitle_embedded,
                stage=self.stage,
                summary_preview=self.summary_preview,
                created_at=self.created_at,
                updated_at=self.updated_at,
            )

    def is_terminal(self) -> bool:
        with self._lock:
            return self.status in (
                JobStatus.FINISHED,
                JobStatus.ERROR,
                JobStatus.CANCELLED,
            )

    def file_path(self) -> Optional[Path]:
        """返回产物文件的绝对路径，若不存在则返回 None。"""
        with self._lock:
            name = self.filename
        if not name:
            return None
        candidate = self.output_dir / name
        return candidate if candidate.is_file() else None

    def to_json(self) -> dict[str, Any]:
        payload = self.snapshot().model_dump(mode="json")
        payload["owner_user_id"] = self.owner_user_id
        # 重启后重试仍要沿用同一轨道及视频元数据；此前只存 JobDetail，
        # summary_request 丢失后会退回默认字幕，导致旧任务重试内容改变。
        if self.kind is JobKind.SUMMARY:
            payload["summary_request"] = self.summary_request
        return payload

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Job":
        data = dict(data)
        # 兼容旧版本落盘的 job.json：这些字段在早期版本里不存在。
        # 下载任务永远不需要 summary_request，缺失时给空字典即可。
        try:
            kind = JobKind(data.get("kind", JobKind.DOWNLOAD))
        except ValueError:
            # 未知类型（例如从更新版本回退）按下载处理，避免整条记录加载失败
            kind = JobKind.DOWNLOAD

        job = cls(
            job_id=data["id"],
            url=data["url"],
            format_id=data.get("format_id"),
            mode=JobMode(data.get("mode", JobMode.CENTER)),
            title=data.get("title"),
            thumbnail=data.get("thumbnail"),
            platform=data.get("platform"),
            format_label=data.get("format_label"),
            subtitle_language=data.get("subtitle_language"),
            subtitle_is_auto=bool(data.get("subtitle_is_auto")),
            owner_user_id=data.get("owner_user_id"),
            kind=kind,
            summary_request=data.get("summary_request") or {},
        )
        try:
            job.status = JobStatus(data.get("status", JobStatus.QUEUED))
        except ValueError:
            # 状态值异常时按排队处理，宁可重跑也不要让历史列表整体加载失败
            job.status = JobStatus.QUEUED
        job.progress = data.get("progress")
        job.downloaded_bytes = data.get("downloaded_bytes") or 0
        job.total_bytes = data.get("total_bytes")
        job.speed = data.get("speed")
        job.eta = data.get("eta")
        job.elapsed = data.get("elapsed")
        job.filename = data.get("filename")
        job.filesize = data.get("filesize")
        job.error = data.get("error")
        job.stream_index = data.get("stream_index") or 1
        job.phase = data.get("phase")
        job.stage = data.get("stage")
        job.summary_preview = data.get("summary_preview")
        job.subtitle_embedded = bool(data.get("subtitle_embedded"))
        for field_name in ("created_at", "updated_at"):
            raw = data.get(field_name)
            if raw:
                try:
                    setattr(job, field_name, datetime.fromisoformat(raw))
                except (TypeError, ValueError):
                    pass
        return job


class JobRegistry:
    """全局任务注册表。单例，由 main.py 初始化。"""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._futures: dict[str, Future] = {}
        self._subscribers: dict[str, set[queue.Queue]] = {}
        self._lock = threading.RLock()
        self._executor: Optional[ThreadPoolExecutor] = None

    # -- 生命周期 ---------------------------------------------------------

    def startup(self) -> None:
        """启动时调用：建线程池、加载历史任务、标记中断任务。"""
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, settings.max_concurrent_downloads),
            thread_name_prefix="vidgrab-worker",
        )
        self._load_from_disk()
        logger.info(
            "任务注册表就绪，并发数=%d，已加载 %d 条历史任务",
            settings.max_concurrent_downloads,
            len(self._jobs),
        )

    def shutdown(self) -> None:
        """关闭线程池。进行中的任务会被打断并标记为已取消。"""
        with self._lock:
            for job in self._jobs.values():
                if not job.is_terminal():
                    job.cancel_event.set()
        if self._executor:
            self._executor.shutdown(wait=False, cancel_futures=True)
        logger.info("任务注册表已关闭")

    def _load_from_disk(self) -> None:
        """从各任务的 job.json 恢复历史记录。

        上次运行中被中断的任务（状态仍是 downloading/queued）会被标记为
        error，因为它们对应的线程池已经不存在了。

        下载产物在 downloads/，总结结果在 summaries/，两边都要扫描，
        否则重启后任务中心会丢掉全部总结记录。
        """
        for base in (Path(settings.download_dir), Path(settings.summaries_dir)):
            if not base.is_dir():
                continue
            self._load_dir(base)

    def _load_dir(self, base: Path) -> None:
        for child in base.iterdir():
            if not child.is_dir():
                continue
            meta = child / "job.json"
            if not meta.is_file():
                continue
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                job = Job.from_json(data)
            except (OSError, ValueError, KeyError) as exc:
                logger.warning("跳过损坏的任务记录 %s: %s", meta, exc)
                continue

            if not job.is_terminal():
                # 进程重启导致的中断
                job.status = JobStatus.ERROR
                job.error = "服务重启导致任务中断"
                job.speed = None
                job.eta = None
                job.progress = None
                job.phase = None
                job.stage = None
            else:
                # 兼容早期版本落盘的 job.json：终态任务不应残留过程文案
                job.phase = None
                job.stage = None

            with self._lock:
                self._jobs[job.id] = job

    # -- 持久化 -----------------------------------------------------------

    def _persist(self, job: Job) -> None:
        """把任务元数据写入 job.json，供重启后恢复。

        删除任务与 worker 线程可能同时发生。持有注册表锁写入，并先确认对象
        仍是注册表中的同一个任务，避免删除后 worker 又把 job.json 写回来。
        """
        with self._lock:
            if self._jobs.get(job.id) is not job:
                return
            try:
                job.output_dir.mkdir(parents=True, exist_ok=True)
                tmp = job.output_dir / "job.json.tmp"
                tmp.write_text(
                    json.dumps(job.to_json(), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                tmp.replace(job.output_dir / "job.json")
            except OSError as exc:
                logger.warning("持久化任务失败 %s: %s", job.id, exc)

    # -- 事件分发 ---------------------------------------------------------

    def _subscribe(self, job_id: str) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=64)
        with self._lock:
            self._subscribers.setdefault(job_id, set()).add(q)
        return q

    def _unsubscribe(self, job_id: str, q: queue.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id)
            if subs:
                subs.discard(q)
                if not subs:
                    self._subscribers.pop(job_id, None)

    def _broadcast(self, job: Job) -> None:
        """向所有订阅者推送最新状态。队列满时丢弃最旧消息，避免阻塞 worker。"""
        with self._lock:
            # 删除后 worker 可能还会收到最后一个回调，不再向已删除任务的
            # 订阅者发送状态，避免前端重新看到已经消失的任务。
            if self._jobs.get(job.id) is not job:
                return
            subs = list(self._subscribers.get(job.id, ()))
        payload = job.snapshot().model_dump(mode="json")
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()  # 丢弃一条旧消息再放新的
                    q.put_nowait(payload)
                except (queue.Empty, queue.Full):
                    logger.debug("订阅队列拥塞，丢弃一次推送 job=%s", job.id)

    def stream(self, job_id: str):
        """生成 SSE 事件流。

        先推一次当前快照，之后实时推送变更；任务进入终态后推完最后一条即结束。
        """
        job = self.get(job_id)
        if job is None:
            return

        q = self._subscribe(job_id)
        try:
            # 首帧：让前端立刻拿到当前状态，不必等下一次变更
            yield job.snapshot().model_dump(mode="json")

            if job.is_terminal():
                return

            while True:
                try:
                    payload = q.get(timeout=20)
                except queue.Empty:
                    # 心跳，保持连接不被中间层断开
                    yield None
                    if job.is_terminal():
                        return
                    continue

                yield payload
                if payload.get("status") in ("finished", "error", "cancelled"):
                    return
        finally:
            self._unsubscribe(job_id, q)

    # -- 任务操作 ---------------------------------------------------------

    def create(
        self,
        url: str,
        format_id: Optional[str],
        mode: JobMode,
        *,
        title: Optional[str] = None,
        thumbnail: Optional[str] = None,
        platform: Optional[str] = None,
        format_label: Optional[str] = None,
        subtitle_language: Optional[str] = None,
        subtitle_is_auto: bool = False,
        owner_user_id: Optional[str] = None,
        kind: JobKind = JobKind.DOWNLOAD,
        summary_request: Optional[dict[str, Any]] = None,
    ) -> Job:
        job_id = uuid.uuid4().hex[:16]
        job = Job(
            job_id,
            url,
            format_id,
            mode,
            title=title,
            thumbnail=thumbnail,
            platform=platform,
            format_label=format_label,
            subtitle_language=subtitle_language,
            subtitle_is_auto=subtitle_is_auto,
            owner_user_id=owner_user_id,
            kind=kind,
            summary_request=summary_request,
        )
        with self._lock:
            self._jobs[job_id] = job
        self._persist(job)

        if self._executor is None:
            raise RuntimeError("任务注册表尚未启动")

        future = self._executor.submit(self._run, job)
        with self._lock:
            self._futures[job_id] = future
        future.add_done_callback(lambda _f: self._forget_future(job_id))
        return job

    def _forget_future(self, job_id: str) -> None:
        with self._lock:
            self._futures.pop(job_id, None)

    def _cleanup_worker_files(self, job: Job) -> None:
        """清理失败/取消任务的产物；已删除任务直接移除整个目录。

        总结任务没有 yt-dlp 的中间文件，结果文件由 _save_summary 原子写入，
        因此不对它调用下载侧的清理逻辑（那会误删 summary.json）。
        """
        if job.is_deleted():
            shutil.rmtree(job.output_dir, ignore_errors=True)
        elif job.kind is JobKind.DOWNLOAD:
            ytdlp_service.cleanup_partial_files(job.output_dir)

    def _run(self, job: Job) -> None:
        """worker 线程主体：按任务类型分派。

        取消与删除的前置判断两种任务共用，放在分派之前统一处理。
        """
        # 已被取消的任务（提交后、执行前取消）
        if job.cancel_event.is_set() or job.is_deleted():
            self._mark_cancelled(job)
            return

        if job.kind is JobKind.SUMMARY:
            self._run_summary(job)
        else:
            self._run_download(job)

    def _fail(self, job: Job, message: str) -> None:
        """把任务置为失败并广播。下载与总结共用。"""
        with job._lock:
            job.status = JobStatus.ERROR
            job.error = message
            job.speed = None
            job.eta = None
            job.phase = None
            job.stage = None
            job.updated_at = _now()
        self._persist(job)
        self._broadcast(job)

    def _run_download(self, job: Job) -> None:
        """下载任务主体。所有异常都必须在这里被捕获并写入任务状态。"""
        with job._lock:
            job.status = JobStatus.DOWNLOADING
            job.updated_at = _now()
        self._broadcast(job)

        def on_progress(info: ProgressInfo) -> None:
            """进度回调，在 worker 线程中执行。"""
            if job.is_deleted():
                return
            with job._lock:
                if info.status == "postprocessing":
                    job.status = JobStatus.POSTPROCESSING
                    # 后处理阶段速率无意义，清空避免前端显示误导信息
                    job.speed = None
                    job.eta = None
                    job.phase = info.phase or "处理中"
                    if info.total_bytes:
                        job.total_bytes = info.total_bytes
                        job.downloaded_bytes = info.downloaded_bytes
                        job.progress = 100.0
                else:
                    # 必须回写状态：合并下载时 yt-dlp 会先下视频流再下音频流，
                    # 中间夹着一次 stream_finished 回调。若这里不回写，状态会被
                    # 上一次的 POSTPROCESSING 粘住，导致下载音频流时界面
                    # 一直显示「处理中」，用户以为卡住了。
                    job.status = JobStatus.DOWNLOADING
                    job.downloaded_bytes = info.downloaded_bytes
                    # stream_finished 表示这一路已下完，进度按 100% 呈现更符合直觉
                    if info.status == "stream_finished" and info.total_bytes:
                        job.total_bytes = info.total_bytes
                        job.downloaded_bytes = info.total_bytes
                        job.progress = 100.0
                    else:
                        if info.total_bytes:
                            job.total_bytes = info.total_bytes
                        job.progress = info.progress
                    job.speed = info.speed
                    job.eta = info.eta
                    job.elapsed = info.elapsed
                    job.stream_index = info.stream_index
                    job.phase = info.phase
                if info.filename:
                    job.filename = Path(info.filename).name
                job.updated_at = _now()
            self._broadcast(job)

        try:
            result = ytdlp_service.download(
                job.url,
                job.format_id,
                job.output_dir,
                cancel_event=job.cancel_event,
                on_progress=on_progress,
                title_hint=job.title,
                subtitle_language=job.subtitle_language,
                subtitle_is_auto=job.subtitle_is_auto,
            )
        except DownloadCancelled:
            logger.info("任务已取消 job=%s", job.id)
            self._cleanup_worker_files(job)
            self._mark_cancelled(job)
            return
        except DownloadFailed as exc:
            logger.warning("任务失败 job=%s reason=%s", job.id, exc.message)
            self._cleanup_worker_files(job)
            with job._lock:
                job.status = JobStatus.ERROR
                job.error = exc.message
                job.speed = None
                job.eta = None
                job.phase = None
                job.updated_at = _now()
            self._persist(job)
            self._broadcast(job)
            return
        except Exception as exc:  # noqa: BLE001 - 兜底，防止 worker 线程静默死亡
            logger.exception("任务发生未预期错误 job=%s", job.id)
            self._cleanup_worker_files(job)
            with job._lock:
                job.status = JobStatus.ERROR
                job.error = f"内部错误：{exc}"
                job.speed = None
                job.eta = None
                job.phase = None
                job.updated_at = _now()
            self._persist(job)
            self._broadcast(job)
            return

        # 删除可能发生在 yt-dlp 返回成功之后。此时任务已不再属于注册表，
        # 丢弃产物并结束 worker，避免删除后又把完成状态写回磁盘。
        if job.is_deleted():
            self._cleanup_worker_files(job)
            return

        # 成功
        with job._lock:
            job.status = JobStatus.FINISHED
            job.progress = 100.0
            job.filename = Path(result.filepath).name
            job.filesize = result.filesize
            job.downloaded_bytes = result.filesize
            job.total_bytes = result.filesize
            job.speed = None
            job.eta = None
            job.error = None
            # 清空阶段文案：否则任务会带着「合并中」一直留在已完成状态里，
            # 前端会把这条过期文案展示在已完成的任务上，造成困惑。
            job.phase = None
            job.stream_index = 1
            # 实际是否内嵌成功（由 ffprobe 探测产物得出）。失败时任务依然成功，
            # 只是界面要如实告诉用户「这条视频没拿到字幕」。
            job.subtitle_embedded = result.subtitle_embedded
            # 补齐解析阶段可能缺失的元数据
            if result.title and job.title == "解析中…":
                job.title = result.title
            if result.thumbnail and not job.thumbnail:
                job.thumbnail = result.thumbnail
            if result.platform and not job.platform:
                job.platform = result.platform
            job.updated_at = _now()

        self._persist(job)
        self._broadcast(job)

    # -- 总结任务 ---------------------------------------------------------

    def _subtitle_path(self, job: Job) -> Path:
        return job.output_dir / "subtitle.json"

    def _save_subtitle(self, job: Job, document: SubtitleDocument) -> None:
        """字幕一到就先落盘，AI 总结失败也不影响用户查看完整字幕。"""
        path = self._subtitle_path(job)
        job.output_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(document.model_dump(mode="json"), ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        with job._lock:
            job.subtitle_document = document
        self._broadcast(job)

    def subtitle_result(self, job: Job) -> Optional[SubtitleDocument]:
        with job._lock:
            if job.subtitle_document is not None:
                return job.subtitle_document
        path = self._subtitle_path(job)
        if not path.is_file():
            return None
        try:
            document = SubtitleDocument.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.exception("读取字幕结果失败 job=%s", job.id)
            return None
        with job._lock:
            job.subtitle_document = document
        return document

    def _summary_path(self, job: Job) -> Path:
        return job.output_dir / "summary.json"

    def _subtitle_error_message(self, message: str, platform: Optional[str]) -> str:
        """给字幕失败信息补上平台相关的可操作提示。

        B站 的公开字幕接口优先不需要登录；只有接口返回登录限制、或平台没有公开下发轨道时，
        才提示用户配置 Cookie，避免把「有字幕但匿名接口已返回」误报成登录问题。
        """
        host_platform = (platform or "").lower()
        if "bilibili" in host_platform:
            return (
                f"{message}。B站 公开字幕接口未返回可用轨道；如果播放器确认有字幕，"
                "请在 .env 中配置 BILIBILI_COOKIE（值为浏览器里的 SESSDATA）后重启后端。"
            )
        if "douyin" in host_platform or "抖音" in host_platform:
            return f"{message}。抖音视频通常没有字幕轨道，而本功能不做语音转写，因此无法总结。"
        return f"{message}。本功能需要视频自带字幕（人工或自动均可）。"

    def _save_summary(self, job: Job) -> None:
        """把总结结果单独落盘。

        结果体积较大（含全文字幕对照），不适合塞进 job.json；先用临时文件写入
        再原子替换，避免进程被杀时留下半个 JSON。
        """
        with job._lock:
            result = job.summary_result
        if result is None:
            return
        try:
            job.output_dir.mkdir(parents=True, exist_ok=True)
            path = self._summary_path(job)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(result.model_dump(mode="json"), ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError:
            logger.exception("写入总结结果失败 job=%s", job.id)
            raise

    def summary_result(self, job: Job) -> Optional[SummaryResult]:
        """读取总结结果。优先用内存副本，否则从磁盘加载。"""
        with job._lock:
            if job.summary_result is not None:
                return job.summary_result

        path = self._summary_path(job)
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            result = SummaryResult.model_validate(payload)
        except (OSError, ValueError):
            logger.exception("读取总结结果失败 job=%s", job.id)
            return None

        with job._lock:
            job.summary_result = result
        return result

    # -- 思维导图 ---------------------------------------------------------

    def _mindmap_path(self, job: Job) -> Path:
        return job.output_dir / "mindmap.json"

    def mindmap_result(self, job: Job) -> Optional[MindmapResult]:
        """读取已生成的导图。优先用内存副本，否则从磁盘加载。"""
        with job._lock:
            if job.mindmap is not None:
                return job.mindmap

        path = self._mindmap_path(job)
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            result = MindmapResult.model_validate(payload)
        except (OSError, ValueError):
            logger.exception("读取思维导图失败 job=%s", job.id)
            return None

        with job._lock:
            job.mindmap = result
        return result

    def save_mindmap(self, job: Job, result: MindmapResult) -> None:
        """把导图写入 mindmap.json。与 summary.json 一样先写临时文件再原子替换。"""
        with job._lock:
            job.mindmap = result
        try:
            job.output_dir.mkdir(parents=True, exist_ok=True)
            path = self._mindmap_path(job)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(result.model_dump(mode="json"), ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError:
            logger.exception("写入思维导图失败 job=%s", job.id)

    # -- 问答会话 ---------------------------------------------------------

    def _conversation_path(self, job: Job) -> Path:
        return job.output_dir / "qa.json"

    def conversation(self, job: Job) -> list[dict[str, Any]]:
        """读取问答会话，按时间正序。

        只存 role / content / created_at：历史由前端随请求回传，
        服务端不做上下文拼接，这里落盘的意义是「页面刷新后对话还在」。
        """
        with job._lock:
            if job.conversation is not None:
                return list(job.conversation)

        path = self._conversation_path(job)
        messages: list[dict[str, Any]] = []
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    messages = [item for item in payload if isinstance(item, dict)]
            except (OSError, ValueError):
                logger.exception("读取问答会话失败 job=%s", job.id)

        with job._lock:
            job.conversation = messages
        return list(messages)

    def append_conversation(self, job: Job, question: str, answer: str) -> None:
        """追加一轮问答并落盘。"""
        messages = self.conversation(job)
        stamp = _now().isoformat()
        messages.append({"role": "user", "content": question, "created_at": stamp})
        messages.append({"role": "assistant", "content": answer, "created_at": stamp})
        # 只保留最近 40 条（约 20 轮），避免文件与内存随追问无限增长
        messages = messages[-40:]
        with job._lock:
            job.conversation = messages
        self._write_conversation(job, messages)

    def clear_conversation(self, job: Job) -> None:
        """清空问答会话。"""
        with job._lock:
            job.conversation = []
        self._write_conversation(job, [])

    def _write_conversation(self, job: Job, messages: list[dict[str, Any]]) -> None:
        try:
            job.output_dir.mkdir(parents=True, exist_ok=True)
            path = self._conversation_path(job)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(messages, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError:
            logger.exception("写入问答会话失败 job=%s", job.id)

    def _run_summary(self, job: Job) -> None:
        """总结任务主体：取字幕 -> 分段与截断 -> 调模型 -> 落盘。

        四个阶段各自把异常转成可读中文写入 job.error，不把 500 抛给前端。
        每个阶段之间都检查取消与删除，避免用户取消后仍在后台跑完整条链路。

        本功能只吃平台自带的字幕（人工或自动均可），**不做语音转写**：
        没有字幕轨道的视频直接给出中文提示，而不是花几分钟去转写音频。
        """
        request = job.summary_request or {}
        language = request.get("language")
        is_auto = bool(request.get("is_auto"))

        subtitle: Optional[ytdlp_service.SubtitleResult] = None

        # --- 阶段一：取字幕 ---
        with job._lock:
            job.status = JobStatus.FETCHING_SUBTITLE
            job.stage = "正在获取字幕"
            job.progress = None
            job.updated_at = _now()
        self._broadcast(job)

        if job.cancel_event.is_set() or job.is_deleted():
            self._cleanup_worker_files(job)
            self._mark_cancelled(job)
            return

        try:
            subtitle = ytdlp_service.extract_best_subtitle(job.url, language, is_auto, "vtt")
        except DownloadCancelled:
            logger.info("总结任务已取消（取字幕阶段）job=%s", job.id)
            self._cleanup_worker_files(job)
            self._mark_cancelled(job)
            return
        except NoSubtitleError as exc:
            # 平台确实没有字幕轨道：这是最常见的失败，提示要具体到平台，
            # 否则用户会以为是自己操作错了。
            logger.info("视频没有字幕轨道 job=%s reason=%s", job.id, exc.message)
            self._fail(job, self._subtitle_error_message(exc.message, job.platform))
            return
        except SubtitleError as exc:
            logger.info("总结任务取字幕失败 job=%s reason=%s", job.id, exc.message)
            self._fail(job, self._subtitle_error_message(exc.message, job.platform))
            return
        except Exception:  # noqa: BLE001 - 兜底，防止 worker 静默死亡
            logger.exception("取字幕时发生未预期错误 job=%s", job.id)
            self._fail(job, "获取字幕时发生内部错误，请重试")
            return

        if job.is_deleted():
            self._cleanup_worker_files(job)
            return

        # --- 阶段二：切分与截断 ---
        try:
            cues = parse_subtitle(subtitle.content)
            segments = build_segments(cues)
            cue_count = len(cues)
        except Exception:  # noqa: BLE001
            logger.exception("解析字幕失败 job=%s", job.id)
            self._fail(job, "解析字幕内容失败，请重试")
            return

        if not segments:
            self._fail(job, "字幕内容为空，无法生成总结")
            return

        # 先保留并落盘全文（未截断的原始时间段）。字幕 Tab 与导出
        # 不应因为模型上下文预算较小而只剩下视频的开头部分。
        document = SubtitleDocument(
            segments=[SummarySegment(start=cue.start, end=cue.end, text=cue.text) for cue in cues],
            language=subtitle.language,
            is_auto=subtitle.is_auto,
        )
        try:
            self._save_subtitle(job, document)
        except OSError:
            logger.exception("写入字幕结果失败 job=%s", job.id)
            self._fail(job, "保存字幕失败，请检查磁盘空间或目录权限")
            return

        kept, truncated = truncate_segments(segments, settings.summary_max_chars)
        logger.info(
            "总结任务字幕就绪 job=%s 语言=%s 片段=%d 语义段=%d 送入=%d 截断=%s",
            job.id,
            subtitle.language,
            cue_count,
            len(segments),
            len(kept),
            truncated,
        )

        # --- 阶段三：调用模型 ---
        with job._lock:
            job.status = JobStatus.SUMMARIZING
            job.stage = "正在生成总结"
            # 该阶段无法给出真实百分比，置为不确定进度，让前端显示动画条
            job.progress = None
            job.updated_at = _now()
        self._broadcast(job)

        if job.cancel_event.is_set() or job.is_deleted():
            self._cleanup_worker_files(job)
            self._mark_cancelled(job)
            return

        last_preview_push = [0.0]

        def on_summary_delta(delta: str) -> None:
            with job._lock:
                job.summary_preview = (job.summary_preview or "") + delta
            now = time.monotonic()
            if now - last_preview_push[0] >= 0.5:
                last_preview_push[0] = now
                self._broadcast(job)

        def on_summary_retry(reason: str) -> None:
            # 重试会重新流式输出一遍，先清空预览，免得新旧内容拼在一起
            with job._lock:
                job.summary_preview = ""
                job.stage = reason
                job.updated_at = _now()
            self._broadcast(job)

        try:
            result = run_summary(
                SummaryInput(
                    segments=kept,
                    title=job.title,
                    duration=request.get("duration"),
                    uploader=request.get("uploader"),
                    platform=job.platform,
                    truncated=truncated,
                ),
                # 把取消信号透进流式循环，用户取消后立即停止生成，
                # 而不是等整段输出完再丢弃结果（那样既慢又白花额度）
                should_cancel=job.cancel_event.is_set,
                on_delta=on_summary_delta,
                on_retry=on_summary_retry,
            )
        except LLMCancelled:
            logger.info("总结任务已取消（生成阶段）job=%s", job.id)
            self._cleanup_worker_files(job)
            self._mark_cancelled(job)
            return
        except SummaryError as exc:
            # 模型若失败，完整字幕仍保留，用户可查看字幕并重新生成。
            self._fail(job, exc.message)
            return
        except Exception:  # noqa: BLE001
            logger.exception("调用模型时发生未预期错误 job=%s", job.id)
            self._fail(job, "生成总结时发生内部错误，请重试")
            return

        # 删除或取消发生在模型返回之后：丢弃结果，既不写回磁盘也不标记成功。
        # 这段检查不能省：取消信号可能恰好在最后一帧之后到达，此时流式循环
        # 已经退出，只能在这里兜住。
        if job.is_deleted() or job.cancel_event.is_set():
            self._cleanup_worker_files(job)
            if job.is_deleted():
                return
            self._mark_cancelled(job)
            return

        result.subtitle_language = subtitle.language
        result.subtitle_is_auto = subtitle.is_auto

        with job._lock:
            job.summary_result = result
            # 平台字幕里带的标题比「解析中…」准确，回填一次。
            if subtitle.title and job.title in ("", "解析中…"):
                job.title = subtitle.title

        try:
            self._save_summary(job)
        except OSError:
            with job._lock:
                job.summary_result = None
            self._fail(job, "保存总结失败，请检查磁盘空间或目录权限")
            return

        with job._lock:
            job.status = JobStatus.FINISHED
            job.progress = 100.0
            job.error = None
            job.stage = None
            job.phase = None
            job.summary_preview = None
            job.updated_at = _now()
        self._persist(job)
        self._broadcast(job)
        logger.info("总结任务完成 job=%s 章节=%d", job.id, len(result.chapters))

    def _mark_cancelled(self, job: Job) -> None:
        with job._lock:
            job.status = JobStatus.CANCELLED
            job.speed = None
            job.eta = None
            # 同上：终态不应残留「下载音频流」这类过程文案
            job.phase = None
            job.stage = None
            # 合并下载时，视频流下完会把进度推到 100，随后还有音频流。
            # 若此时取消，100% 与「已取消」自相矛盾（进度是单路相对值，
            # 不是任务整体的完成度）。置空让前端显示为未知，而不是假装下完了。
            if job.progress is not None and job.progress >= 100.0:
                job.progress = None
            job.updated_at = _now()
        self._persist(job)
        self._broadcast(job)

    def cancel(self, job_id: str) -> bool:
        """置位取消信号。返回 False 表示任务不存在或已结束。"""
        job = self.get(job_id)
        if job is None or job.is_terminal():
            return False
        job.cancel_event.set()
        logger.info("已请求取消任务 job=%s", job_id)
        return True

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def find_existing_summary(
        self,
        *,
        owner_user_id: str,
        url: str,
        language: Optional[str],
        is_auto: bool,
    ) -> Optional[Job]:
        """查找同一用户、同一视频和同一字幕轨道的未失败总结任务。"""
        with self._lock:
            candidates = list(self._jobs.values())
        candidates.sort(key=lambda item: item.created_at, reverse=True)
        for job in candidates:
            if job.kind is not JobKind.SUMMARY or job.owner_user_id != owner_user_id or job.url != url:
                continue
            if job.status in {JobStatus.ERROR, JobStatus.CANCELLED}:
                continue
            request = job.summary_request or {}
            if request.get("language") == language and bool(request.get("is_auto")) == bool(is_auto):
                return job
        return None

    def list_all(self, owner_user_id: Optional[str] = None) -> list[JobDetail]:
        with self._lock:
            jobs = [
                job
                for job in self._jobs.values()
                if owner_user_id is None and job.owner_user_id is None
                or owner_user_id is not None and job.owner_user_id == owner_user_id
            ]
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return [j.snapshot() for j in jobs]

    def delete(self, job_id: str) -> bool:
        """删除任务记录与磁盘产物。进行中的任务会先被取消。"""
        # 先拿注册表锁，再拿任务锁，与 _persist 保持一致，避免锁顺序死锁。
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            # 无论任务是否已结束都标记为删除，防止极窄竞态下的 worker
            # 延迟回调重新广播或落盘。
            job.mark_deleted()
            self._jobs.pop(job_id, None)
            self._futures.pop(job_id, None)
            self._subscribers.pop(job_id, None)

        try:
            if job.output_dir.is_dir():
                shutil.rmtree(job.output_dir, ignore_errors=True)
        except OSError as exc:
            logger.warning("删除任务目录失败 %s: %s", job.output_dir, exc)

        return True

    def cleanup_expired(self) -> int:
        """清理超过 TTL 的终态任务。由后台定时任务调用。"""
        from datetime import timedelta

        cutoff = _now() - timedelta(hours=settings.job_ttl_hours)
        removed = 0
        for job in [j.snapshot() for j in self._jobs.values()]:
            if job.updated_at > cutoff:
                continue
            if job.status not in (JobStatus.FINISHED, JobStatus.ERROR, JobStatus.CANCELLED):
                continue
            if self.delete(job.id):
                removed += 1
        if removed:
            logger.info("清理了 %d 个过期任务", removed)
        return removed


# 全局单例，由 main.py 在 startup 时调用 registry.startup()
registry = JobRegistry()
