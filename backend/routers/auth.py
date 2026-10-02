"""账号认证 API。"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from .. import auth, database
from ..auth import (
    create_password_reset_token,
    create_session,
    create_verification_token,
    get_current_user_from_request,
    password_reset_url,
    revoke_request_session,
    session_cookie_kwargs,
    token_hash,
    verification_url,
    hash_password,
    verify_password,
)
from ..config import settings
from ..email_service import send_auth_email
from ..models import (
    ActionResponse,
    AuthMessageResponse,
    CurrentUserResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _normalize_email(value: str) -> str:
    email = (value or "").strip().lower()
    if len(email) > 320 or not _EMAIL_RE.fullmatch(email):
        raise HTTPException(status_code=422, detail="请输入有效的邮箱地址")
    return email


def _send_verification(user: dict[str, Any]) -> None:
    token = create_verification_token(str(user["id"]))
    send_auth_email(
        recipient=str(user["email"]),
        subject="请验证你的 SaveFast 邮箱",
        text=(
            "你好，\n\n"
            "请点击下面的链接验证 SaveFast 邮箱。链接 24 小时内有效，且只能使用一次：\n\n"
            f"{verification_url(token)}\n\n"
            "如果这不是你的操作，请忽略本邮件。"
        ),
    )


def _send_password_reset(user: dict[str, Any]) -> None:
    token = create_password_reset_token(str(user["id"]))
    send_auth_email(
        recipient=str(user["email"]),
        subject="重置你的 SaveFast 密码",
        text=(
            "你好，\n\n"
            "请点击下面的链接设置新密码。链接 30 分钟内有效，且只能使用一次：\n\n"
            f"{password_reset_url(token)}\n\n"
            "如果这不是你的操作，请忽略本邮件。"
        ),
    )


def _create_session_response(response: Response, user: dict[str, Any]) -> CurrentUserResponse:
    token, _expires_at = create_session(str(user["id"]))
    response.set_cookie(value=token, **session_cookie_kwargs())
    database.update_last_login(str(user["id"]))
    fresh_user = database.get_user_by_id(str(user["id"])) or user
    return CurrentUserResponse(user=database.public_user(fresh_user))


@router.post("/register", response_model=AuthMessageResponse, status_code=201, summary="注册账号")
async def register(payload: RegisterRequest) -> AuthMessageResponse:
    """创建账号并发送邮箱验证邮件。"""
    username = auth.normalize_username(payload.username)
    email = _normalize_email(payload.email)
    if payload.password != payload.password_confirm:
        raise HTTPException(status_code=422, detail="两次输入的密码不一致")

    user_id = uuid.uuid4().hex
    if not database.create_user(
        user_id=user_id,
        email=email,
        username=username,
        password_hash=hash_password(payload.password),
    ):
        raise HTTPException(status_code=409, detail="用户名或邮箱已注册，请更换后重试")

    user = database.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=500, detail="账号创建失败，请稍后重试")
    if (settings.auth_email_mode or "smtp").strip().lower() in {"mock", "simulated"}:
        if settings.public_deploy:
            raise HTTPException(status_code=503, detail="公网部署禁止使用模拟邮箱模式")
        database.set_email_verified(user_id)
        logger.info("模拟邮箱验证完成 user=%s", user_id)
        return AuthMessageResponse(message="注册成功（模拟邮箱已自动验证），现在可以登录")
    try:
        _send_verification(user)
    except Exception as exc:  # noqa: BLE001 - 邮件失败不能把账号创建变成未知状态
        logger.exception("发送验证邮件失败 user=%s", user_id)
        raise HTTPException(status_code=503, detail=f"账号已创建，但验证邮件发送失败：{exc}") from exc
    return AuthMessageResponse(message="注册成功，请查收验证邮件")


@router.post("/login", response_model=CurrentUserResponse, summary="登录")
async def login(payload: LoginRequest, request: Request, response: Response) -> CurrentUserResponse:
    identifier = auth.normalize_login_identifier(payload.identifier)
    rate_key = f"{identifier}|{request.client.host if request.client else 'unknown'}"
    if not database.login_rate_allowed(rate_key):
        raise HTTPException(status_code=429, detail="登录尝试次数过多，请 15 分钟后重试")
    user = database.get_user_by_login_identifier(identifier)
    if user is None or not verify_password(payload.password, str(user["password_hash"])):
        database.record_login_failure(rate_key)
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    if bool(user.get("password_reset_required")):
        raise HTTPException(status_code=403, detail="管理员要求你重置密码，请先使用重置链接设置新密码")
    database.clear_login_failures(rate_key)
    logger.info("账号登录成功 user=%s username=%s", user["id"], user.get("username"))
    return _create_session_response(response, user)


@router.post("/logout", response_model=ActionResponse, summary="退出登录")
async def logout(request: Request, response: Response) -> ActionResponse:
    revoke_request_session(request)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
    )
    return ActionResponse(ok=True, message="已退出登录")


@router.get("/me", response_model=CurrentUserResponse, summary="读取当前账号")
async def current_user(request: Request) -> CurrentUserResponse:
    user = get_current_user_from_request(request)
    return CurrentUserResponse(user=database.public_user(user))


@router.post("/verify-email", response_model=AuthMessageResponse, summary="验证邮箱")
async def verify_email(payload: VerifyEmailRequest) -> AuthMessageResponse:
    if len(payload.token) < 20:
        raise HTTPException(status_code=400, detail="邮箱验证链接无效或已过期")
    user_id = database.consume_email_verification(token_hash(payload.token))
    if not user_id:
        raise HTTPException(status_code=400, detail="邮箱验证链接无效或已过期")
    return AuthMessageResponse(message="邮箱验证成功，现在可以登录")


@router.post("/resend-verification", response_model=AuthMessageResponse, summary="重发验证邮件")
async def resend_verification(request: Request) -> AuthMessageResponse:
    user = get_current_user_from_request(request)
    if bool(user["email_verified"]):
        return AuthMessageResponse(message="邮箱已经验证，无需重复操作")
    try:
        _send_verification(user)
    except Exception as exc:  # noqa: BLE001
        logger.exception("重发验证邮件失败 user=%s", user["id"])
        raise HTTPException(status_code=503, detail=f"验证邮件发送失败：{exc}") from exc
    return AuthMessageResponse(message="验证邮件已重新发送")


@router.post("/forgot-password", response_model=AuthMessageResponse, summary="申请找回密码")
async def forgot_password(payload: ForgotPasswordRequest) -> AuthMessageResponse:
    email = _normalize_email(payload.email)
    user = database.get_user_by_email(email)
    # 邮箱不存在时仍返回同一文案，避免账号枚举。
    if user is not None:
        try:
            _send_password_reset(user)
        except Exception:
            logger.exception("发送密码找回邮件失败 user=%s", user["id"])
            # 不把邮箱是否存在泄露给请求方；本地配置错误由服务端日志定位。
    return AuthMessageResponse(message="如果该邮箱已注册，你会收到密码重置邮件")


@router.post("/reset-password", response_model=AuthMessageResponse, summary="重置密码")
async def reset_password(payload: ResetPasswordRequest) -> AuthMessageResponse:
    if len(payload.token) < 20:
        raise HTTPException(status_code=400, detail="密码重置链接无效或已过期")
    if payload.password != payload.password_confirm:
        raise HTTPException(status_code=422, detail="两次输入的密码不一致")
    user_id = database.consume_password_reset(
        token_hash(payload.token),
        hash_password(payload.password),
    )
    if not user_id:
        raise HTTPException(status_code=400, detail="密码重置链接无效或已过期")
    return AuthMessageResponse(message="密码已重置，请使用新密码登录")
