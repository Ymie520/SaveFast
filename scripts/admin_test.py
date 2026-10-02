"""管理员账号与权限回归测试。

运行：.venv\\Scripts\\python.exe scripts\\admin_test.py
"""

from __future__ import annotations

import asyncio
import re
import shutil
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import HTTPException
from fastapi.responses import Response

from backend import auth, billing_store, database
from backend.config import settings
from backend.models import ResetPasswordRequest
from backend.routers import admin as admin_router
from backend.routers import auth as auth_router


class FakeRequest:
    def __init__(self, token: str) -> None:
        self.cookies = {settings.session_cookie_name: token}
        self.client = type("Client", (), {"host": "127.0.0.1"})()


def expect_http(status: int, callback) -> None:
    try:
        callback()
    except HTTPException as exc:
        assert exc.status_code == status, (exc.status_code, exc.detail)
    else:
        raise AssertionError(f"预期 HTTP {status}")


def main() -> None:
    old_db = settings.database_path
    old_admin = settings.admin_email
    old_download_dir = settings.download_dir
    old_summaries_dir = settings.summaries_dir
    old_send = admin_router.send_auth_email
    temp_dir = Path(tempfile.mkdtemp(prefix="savefast-admin-test-"))
    settings.database_path = temp_dir / "admin.sqlite3"
    settings.download_dir = temp_dir / "downloads"
    settings.summaries_dir = temp_dir / "summaries"
    settings.admin_email = "admin@example.com"
    sent_messages: list[dict[str, str]] = []

    def capture_email(*, recipient: str, subject: str, text: str) -> None:
        sent_messages.append({"recipient": recipient, "subject": subject, "text": text})

    admin_router.send_auth_email = capture_email
    try:
        database.init_db()
        assert database.create_user(
            user_id="admin-user", username="admin_user", email="admin@example.com", password_hash=auth.hash_password("password")
        )
        assert database.create_user(
            user_id="normal-user", username="normal_user", email="normal@example.com", password_hash=auth.hash_password("password")
        )
        assert database.create_user(
            user_id="delete-user", username="delete_user", email="delete@example.com", password_hash=auth.hash_password("password")
        )
        database.init_db()

        admin_token, _ = auth.create_session("admin-user")
        user_token, _ = auth.create_session("normal-user")
        delete_job_id = "admin-delete-test-job"
        database.assign_job_owner(delete_job_id, "delete-user")
        (settings.download_dir / delete_job_id).mkdir(parents=True)
        (settings.download_dir / delete_job_id / "video.mp4").write_bytes(b"test")
        (settings.summaries_dir / delete_job_id).mkdir(parents=True)
        (settings.summaries_dir / delete_job_id / "summary.json").write_text("{}", encoding="utf-8")

        result = asyncio.run(admin_router.overview(FakeRequest(admin_token)))
        assert len(result.users) == 3
        assert any(item.username == "admin_user" and item.role == "admin" for item in result.users)
        assert any(item.username == "normal_user" and item.entitlement.plan == "free" for item in result.users)
        assert len(result.active_sessions) == 2

        expect_http(403, lambda: asyncio.run(admin_router.overview(FakeRequest(user_token))))
        expect_http(400, lambda: asyncio.run(admin_router.delete_user("admin-user", FakeRequest(admin_token))))

        disabled = asyncio.run(admin_router.disable_user("normal-user", FakeRequest(admin_token)))
        assert "已禁用" in (disabled.message or "")
        assert database.get_user_by_id("normal-user")["disabled_at"]
        expect_http(401, lambda: auth.get_current_user_from_request(FakeRequest(user_token)))
        assert database.get_user_by_login_identifier("normal_user") is None

        enabled = asyncio.run(admin_router.enable_user("normal-user", FakeRequest(admin_token)))
        assert "已启用" in (enabled.message or "")
        assert database.get_user_by_id("normal-user")["disabled_at"] is None
        assert database.get_user_by_login_identifier("normal_user") is not None

        reset = asyncio.run(admin_router.reset_password("normal-user", FakeRequest(admin_token)))
        assert "一次性" in (reset.message or "")
        assert database.get_user_by_id("normal-user")["password_reset_required"] == 1
        assert database.get_user_by_session(auth.token_hash(user_token)) is None
        assert sent_messages and sent_messages[-1]["recipient"] == "normal@example.com"
        reset_token = re.search(r"token=([^\s]+)", sent_messages[-1]["text"])
        assert reset_token is not None
        reset_result = asyncio.run(
            auth_router.reset_password(
                ResetPasswordRequest(token=reset_token.group(1), password="new-password", password_confirm="new-password")
            )
        )
        assert "已重置" in reset_result.message
        assert database.get_user_by_id("normal-user")["password_reset_required"] == 0
        assert auth.verify_password("new-password", database.get_user_by_id("normal-user")["password_hash"])
        expect_http(
            400,
            lambda: asyncio.run(
                auth_router.reset_password(
                    ResetPasswordRequest(token=reset_token.group(1), password="another-password", password_confirm="another-password")
                )
            ),
        )

        deleted = asyncio.run(admin_router.delete_user("delete-user", FakeRequest(admin_token)))
        assert "已删除" in (deleted.message or "")
        assert database.get_user_by_id("delete-user") is None
        assert database.get_job_owner(delete_job_id) is None
        assert not (settings.download_dir / delete_job_id).exists()
        assert not (settings.summaries_dir / delete_job_id).exists()

        # 确认普通用户购买记录接口不会泄露内部 Stripe 字段。
        purchase = billing_store.create_purchase(
            purchase_id="admin-test-purchase", user_id="normal-user", plan="plus", amount=1900,
            currency="cny", checkout_attempt_id="admin-test-attempt-0001", idempotency_key="admin-test-idem-0001",
        )
        assert purchase
        billing_store.mark_purchase_failed("admin-test-purchase", "测试失败")
        public = billing_store.list_public_purchases("normal-user")
        assert public and public[0]["status"] == "failed"
        assert "stripe_session_id" not in public[0]
        print("管理员权限回归测试通过：管理员校验、禁用启用、会话撤销、密码重置、用户删除和数据清理")
    finally:
        admin_router.send_auth_email = old_send
        settings.database_path = old_db
        settings.download_dir = old_download_dir
        settings.summaries_dir = old_summaries_dir
        settings.admin_email = old_admin
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
