"""第二阶段任务归属与权限隔离回归测试。

不访问真实平台、不调用模型：使用临时 SQLite、临时产物目录和本地任务对象，
验证两个账号只能看到和操作自己的任务，旧版无 owner 任务不会出现在用户列表中。

运行：.venv\\Scripts\\python.exe scripts\\owner_isolation_test.py
"""

from __future__ import annotations

import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import HTTPException

from backend import auth, database, ytdlp_service
from backend.config import settings
from backend.jobs import Job, JobKind, JobMode, JobRegistry
from backend.routers import jobs as jobs_router
from backend.routers import summaries as summaries_router


class FakeRequest:
    def __init__(self, token: str, host: str = "127.0.0.1") -> None:
        self.cookies = {settings.session_cookie_name: token}
        self.client = type("Client", (), {"host": host})()


def expect_http(status: int, callback) -> None:
    try:
        callback()
    except HTTPException as exc:
        assert exc.status_code == status, (exc.status_code, exc.detail)
    else:
        raise AssertionError(f"预期 HTTP {status}")


def main() -> None:
    old_db = settings.database_path
    old_download = settings.download_dir
    old_summaries = settings.summaries_dir
    old_jobs_registry = jobs_router.registry
    old_summaries_registry = summaries_router.registry
    old_download_impl = ytdlp_service.download
    temp_dir = Path(tempfile.mkdtemp(prefix="savefast-owner-test-"))
    settings.database_path = temp_dir / "auth.sqlite3"
    settings.download_dir = temp_dir / "downloads"
    settings.summaries_dir = temp_dir / "summaries"

    registry = JobRegistry()
    def fake_download(*args, **kwargs):
        raise ytdlp_service.DownloadFailed("测试桩：不执行真实下载")

    ytdlp_service.download = fake_download
    try:
        database.init_db()
        assert database.create_user(
            user_id="user-a", email="a@example.com", password_hash=auth.hash_password("password-a")
        )
        assert database.create_user(
            user_id="user-b", email="b@example.com", password_hash=auth.hash_password("password-b")
        )
        token_a, _ = auth.create_session("user-a")
        token_b, _ = auth.create_session("user-b")
        request_a = FakeRequest(token_a)
        request_b = FakeRequest(token_b)

        registry.startup()
        jobs_router.registry = registry
        summaries_router.registry = registry

        job_a = registry.create(
            "https://example.com/a",
            "__best__",
            JobMode.CENTER,
            title="账号 A 的任务",
            owner_user_id="user-a",
        )
        job_b = registry.create(
            "https://example.com/b",
            "__best__",
            JobMode.CENTER,
            title="账号 B 的任务",
            owner_user_id="user-b",
        )
        database.assign_job_owner(job_a.id, "user-a")
        database.assign_job_owner(job_b.id, "user-b")
        legacy = registry.create(
            "https://example.com/legacy",
            "__best__",
            JobMode.CENTER,
            title="旧版无归属任务",
        )

        # 直接调用路由函数，FakeRequest 携带真实数据库会话 Cookie。
        listed_a = asyncio.run(jobs_router.list_jobs(request_a))
        listed_b = asyncio.run(jobs_router.list_jobs(request_b))
        assert [item.id for item in listed_a] == [job_a.id], listed_a
        assert [item.id for item in listed_b] == [job_b.id], listed_b
        assert legacy.id not in {item.id for item in listed_a + listed_b}

        assert asyncio.run(jobs_router.get_job(job_a.id, request_a)).title == "账号 A 的任务"
        expect_http(404, lambda: asyncio.run(jobs_router.get_job(job_a.id, request_b)))
        expect_http(404, lambda: asyncio.run(jobs_router.cancel_job(job_a.id, request_b)))
        expect_http(404, lambda: asyncio.run(jobs_router.delete_job(job_a.id, request_b)))
        expect_http(404, lambda: asyncio.run(jobs_router.job_events(job_a.id, request_b)))

        # owner_user_id 必须写入 job.json，并可在重启扫描后恢复。
        assert job_a.owner_user_id == "user-a"
        persisted = job_a.output_dir / "job.json"
        assert '"owner_user_id": "user-a"' in persisted.read_text(encoding="utf-8")
        restored = Job.from_json(job_a.to_json())
        assert restored.owner_user_id == "user-a"

        # 总结结果接口同样使用 404 隐藏跨账号任务是否存在。
        summary = Job(
            "summary-a",
            "https://example.com/summary",
            None,
            JobMode.CENTER,
            kind=JobKind.SUMMARY,
            owner_user_id="user-a",
        )
        registry._jobs[summary.id] = summary
        database.assign_job_owner(summary.id, "user-a")
        expect_http(
            404,
            lambda: summaries_router._require_summary_job(summary.id, request_b),
        )
        assert summaries_router._require_summary_job(summary.id, request_a) is summary
        # 正确账号可以继续得到状态错误，而不是越权的 404。
        expect_http(409, lambda: asyncio.run(summaries_router.get_summary(summary.id, request_a)))

        print("任务归属回归测试通过：列表隔离、详情隔离、取消/删除/SSE 隔离、旧任务隐藏和 owner 持久化")
    finally:
        jobs_router.registry = old_jobs_registry
        summaries_router.registry = old_summaries_registry
        registry.shutdown()
        settings.database_path = old_db
        settings.download_dir = old_download
        settings.summaries_dir = old_summaries
        ytdlp_service.download = old_download_impl
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
