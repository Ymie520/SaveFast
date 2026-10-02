"""认证辅助函数和当前用户依赖。"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException

from . import database
from .config import settings

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")


def normalize_username(value: str) -> str:
    username = (value or "").strip()
    if not _USERNAME_RE.fullmatch(username):
        raise HTTPException(status_code=422, detail="用户名需为 3-24 位英文字母、数字、下划线或短横线")
    return username.lower()


def normalize_login_identifier(value: str) -> str:
    identifier = (value or "").strip().lower()
    if not identifier or len(identifier) > 320 or any(ch.isspace() for ch in identifier):
        raise HTTPException(status_code=422, detail="请输入用户名或邮箱")
    if "@" in identifier:
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", identifier):
            raise HTTPException(status_code=422, detail="请输入有效的邮箱地址")
        return identifier
    if not _USERNAME_RE.fullmatch(identifier):
        raise HTTPException(status_code=422, detail="用户名格式不正确")
    return identifier
_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    """生成只返回一次的高熵令牌。数据库只保存它的哈希值。"""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _expires_after(**kwargs: int) -> str:
    return (_utc_now() + timedelta(**kwargs)).isoformat()


def create_session(user_id: str) -> tuple[str, str]:
    token = new_token()
    created_at = _utc_now().isoformat()
    expires_at = _expires_after(hours=max(1, settings.session_ttl_hours))
    database.create_session(
        token_hash=token_hash(token),
        user_id=user_id,
        created_at=created_at,
        expires_at=expires_at,
    )
    return token, expires_at


def create_verification_token(user_id: str) -> str:
    token = new_token()
    created_at = _utc_now().isoformat()
    database.create_auth_token(
        token_hash=token_hash(token),
        user_id=user_id,
        kind="email_verification",
        created_at=created_at,
        expires_at=_expires_after(hours=max(1, settings.verification_token_ttl_hours)),
    )
    return token


def create_password_reset_token(user_id: str) -> str:
    token = new_token()
    created_at = _utc_now().isoformat()
    database.create_auth_token(
        token_hash=token_hash(token),
        user_id=user_id,
        kind="password_reset",
        created_at=created_at,
        expires_at=_expires_after(minutes=max(5, settings.password_reset_token_ttl_minutes)),
    )
    return token


def session_cookie_kwargs() -> dict[str, Any]:
    return {
        "key": settings.session_cookie_name,
        "httponly": True,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
        "max_age": max(1, settings.session_ttl_hours) * 3600,
    }


def get_current_user_from_request(request: Any) -> dict[str, Any]:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(status_code=401, detail="请先登录")
    user = database.get_user_by_session(token_hash(token))
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def get_admin_user_from_request(request: Any) -> dict[str, Any]:
    user = get_current_user_from_request(request)
    if str(user.get("role") or "user") != "admin":
        raise HTTPException(status_code=403, detail="只有管理员可以访问此页面")
    return user


def get_optional_user_from_request(request: Any) -> Optional[dict[str, Any]]:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    return database.get_user_by_session(token_hash(token))


def revoke_request_session(request: Any) -> None:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        database.revoke_session(token_hash(token))


def verification_url(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/verify-email?token={token}"


def password_reset_url(token: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/reset-password?token={token}"
