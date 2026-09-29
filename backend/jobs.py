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
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from yt_dlp.utils import DownloadCancelled

from . import ytdlp_service
from .config import settings
from .models import JobDetail, JobMode, JobStatus
from .ytdlp_service import DownloadFailed, ProgressInfo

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
    ) -> None:
        self.id = job_id
        self.url = url
        self.format_id = format_id
        self.mode = mode
        self.title = title or "解析中…"
        self.thumbnail = thumbnail
        self.platform = platform
        self.format_label = format_label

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

        self.created_at = _now()
        self.updated_at = self.created_at

        self.cancel_event = threading.Event()
        self._deleted = threading.Event()
        self._lock = threading.RLock()

        self.output_dir = Path(settings.download_dir) / job_id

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
        return self.snapshot().model_dump(mode="json")

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Job":
        data = dict(data)
        job = cls(
            job_id=data["id"],
            url=data["url"],
            format_id=data.get("format_id"),
            mode=JobMode(data.get("mode", JobMode.CENTER)),
            title=data.get("title"),
            thumbnail=data.get("thumbnail"),
            platform=data.get("platform"),
            format_label=data.get("format_label"),
        )
        job.status = JobStatus(data.get("status", JobStatus.QUEUED))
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
        """
        base = Path(settings.download_dir)
        if not base.is_dir():
            return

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
            else:
                # 兼容早期版本落盘的 job.json：终态任务不应残留过程文案
                job.phase = None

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
        """清理失败/取消任务的产物；已删除任务直接移除整个目录。"""
        if job.is_deleted():
            shutil.rmtree(job.output_dir, ignore_errors=True)
        else:
            ytdlp_service.cleanup_partial_files(job.output_dir)

    def _run(self, job: Job) -> None:
        """worker 线程主体。所有异常都必须在这里被捕获并写入任务状态。"""
        # 已被取消的任务（提交后、执行前取消）
        if job.cancel_event.is_set() or job.is_deleted():
            self._mark_cancelled(job)
            return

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

    def _mark_cancelled(self, job: Job) -> None:
        with job._lock:
            job.status = JobStatus.CANCELLED
            job.speed = None
            job.eta = None
            # 同上：终态不应残留「下载音频流」这类过程文案
            job.phase = None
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

    def list_all(self) -> list[JobDetail]:
        with self._lock:
            jobs = list(self._jobs.values())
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
