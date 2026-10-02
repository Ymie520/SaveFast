"""账号认证离线回归测试。

不连接真实邮件服务、不访问外网：用内存捕获器替代 SMTP，覆盖密码哈希、
注册、登录、会话、邮箱验证、令牌一次性消费、密码重置和数据库清理。

运行：.venv\\Scripts\\python.exe scripts/auth_test.py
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
from fastapi.responses import Response

from backend import database
from backend.auth import hash_password, token_hash, verify_password
from backend.config import settings
from backend.models import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from backend.routers import auth as auth_router


class MailCapture:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def send(self, *, recipient: str, subject: str, text: str) -> None:
        self.messages.append({"recipient": recipient, "subject": subject, "text": text})


class FakeRequest:
    def __init__(self, host: str = "127.0.0.1") -> None:
        self.client = type("Client", (), {"host": host})()
        self.cookies: dict[str, str] = {}


def expect_http(status: int, callback) -> None:
    try:
        callback()
    except HTTPException as exc:
        assert exc.status_code == status, (exc.status_code, exc.detail)
    else:
        raise AssertionError(f"预期 HTTP {status}")


def main() -> None:
    old_db = settings.database_path
    old_send = auth_router.send_auth_email
    old_email_mode = settings.auth_email_mode
    temp_dir = Path(tempfile.mkdtemp(prefix="savefast-auth-test-"))
    settings.database_path = temp_dir / "auth.sqlite3"
    settings.auth_email_mode = "smtp"
    capture = MailCapture()
    auth_router.send_auth_email = capture.send

    try:
        database.init_db()

        password = "安全密码-123456"
        request = RegisterRequest(
            username="auth_test_user",
            email=" User@Example.com ",
            password=password,
            password_confirm=password,
        )
        created = asyncio.run(auth_router.register(request))
        assert "注册成功" in created.message
        user = database.get_user_by_email("user@example.com")
        assert user is not None
        assert user["email_verified"] == 0
        assert user["password_hash"] != password
        assert user["password_hash"].startswith("$argon2")
        assert verify_password(password, user["password_hash"])
        assert not verify_password("错误密码", user["password_hash"])
        assert len(capture.messages) == 1
        verification_url = capture.messages[-1]["text"].splitlines()[4]
        verification_token = verification_url.split("token=", 1)[1]

        expect_http(
            409,
            lambda: asyncio.run(auth_router.register(request)),
        )

        response = Response()
        login_result = asyncio.run(auth_router.login(LoginRequest(identifier="user@example.com", password=password), FakeRequest(), response))
        assert login_result.user.email == "user@example.com"
        set_cookie = response.headers.get("set-cookie", "")
        assert settings.session_cookie_name in set_cookie
        session_token = set_cookie.split(f"{settings.session_cookie_name}=", 1)[1].split(";", 1)[0]
        session_user = database.get_user_by_session(token_hash(session_token))
        assert session_user is not None and session_user["id"] == user["id"]

        verified = asyncio.run(auth_router.verify_email(VerifyEmailRequest(token=verification_token)))
        assert "验证成功" in verified.message
        assert database.get_user_by_id(user["id"])["email_verified"] == 1
        expect_http(
            400,
            lambda: asyncio.run(auth_router.verify_email(VerifyEmailRequest(token=verification_token))),
        )

        reset_result = asyncio.run(auth_router.forgot_password(ForgotPasswordRequest(email="user@example.com")))
        assert "如果该邮箱已注册" in reset_result.message
        reset_url = capture.messages[-1]["text"].splitlines()[4]
        reset_token = reset_url.split("token=", 1)[1]
        new_password = "新安全密码-654321"
        reset = asyncio.run(
            auth_router.reset_password(
                ResetPasswordRequest(token=reset_token, password=new_password, password_confirm=new_password)
            )
        )
        assert "已重置" in reset.message
        assert database.get_user_by_session(token_hash(session_token)) is None
        response2 = Response()
        asyncio.run(auth_router.login(LoginRequest(identifier="auth_test_user", password=new_password), FakeRequest(), response2))

        limited_request = FakeRequest("192.0.2.10")
        for _ in range(5):
            expect_http(
                401,
                lambda: asyncio.run(
                    auth_router.login(LoginRequest(identifier="user@example.com", password="错误密码"), limited_request, Response())
                ),
            )
        expect_http(
            429,
            lambda: asyncio.run(
                auth_router.login(LoginRequest(identifier="user@example.com", password=new_password), limited_request, Response())
            ),
        )

        expect_http(
            400,
            lambda: asyncio.run(
                auth_router.reset_password(
                    ResetPasswordRequest(token=reset_token, password=new_password, password_confirm=new_password)
                )
            ),
        )

        unknown = asyncio.run(auth_router.forgot_password(ForgotPasswordRequest(email="nobody@example.com")))
        assert unknown.message == reset_result.message
        database.cleanup_expired_auth_data()
        print("账号认证回归测试通过：密码哈希、注册、登录、会话、邮箱验证、找回密码和令牌幂等")
    finally:
        auth_router.send_auth_email = old_send
        settings.database_path = old_db
        settings.auth_email_mode = old_email_mode
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
