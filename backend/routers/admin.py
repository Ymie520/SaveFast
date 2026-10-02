"""管理员账号与运营 API。"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .. import auth, billing_store, database
from ..config import settings
from ..email_service import send_auth_email
from ..jobs import registry
from ..models import ActionResponse, AdminOverviewResponse, AdminSessionResponse, AdminUserResponse, AuthMessageResponse
from .billing import _public_entitlement

router = APIRouter(prefix="/admin", tags=["admin"])


def _admin(request: Request) -> dict[str, Any]:
    return auth.get_admin_user_from_request(request)


def _target_user(user_id: str) -> dict[str, Any]:
    user = database.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


def _guard_target(admin: dict[str, Any], target: dict[str, Any], *, allow_admin: bool = False) -> None:
    if str(admin["id"]) == str(target["id"]):
        raise HTTPException(status_code=400, detail="不能对当前管理员账号执行此操作")
    if not allow_admin and str(target.get("role") or "user") == "admin":
        raise HTTPException(status_code=400, detail="不能直接操作其他管理员账号")


def _delete_task_artifacts(job_id: str) -> None:
    if registry.delete(job_id):
        return
    # 任务可能已经不在当前进程的注册表中，但目录仍需清理。
    for base in (settings.download_dir, settings.summaries_dir):
        shutil.rmtree(Path(base) / job_id, ignore_errors=True)
    database.remove_job_owner(job_id)


@router.get("/overview", response_model=AdminOverviewResponse, summary="读取管理员概览")
async def overview(request: Request) -> AdminOverviewResponse:
    _admin(request)
    users: list[AdminUserResponse] = []
    for user in database.list_users():
        user_id = str(user["id"])
        users.append(
            AdminUserResponse(
                id=user_id,
                username=str(user.get("username") or ""),
                email=str(user["email"]),
                role=str(user.get("role") or "user"),
                email_verified=bool(user.get("email_verified")),
                disabled_at=user.get("disabled_at"),
                password_reset_required=bool(user.get("password_reset_required")),
                created_at=str(user["created_at"]),
                last_login_at=user.get("last_login_at"),
                entitlement=_public_entitlement(user_id),
                purchases=billing_store.list_purchases(user_id),
            )
        )
    sessions = [AdminSessionResponse(**item) for item in database.list_active_sessions()]
    return AdminOverviewResponse(users=users, active_sessions=sessions)


@router.post("/users/{user_id}/disable", response_model=ActionResponse, summary="禁用用户")
async def disable_user(user_id: str, request: Request) -> ActionResponse:
    admin = _admin(request)
    target = _target_user(user_id)
    _guard_target(admin, target)
    if str(target.get("role") or "user") == "admin" and database.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="不能禁用最后一个管理员")
    if not database.disable_user(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    return ActionResponse(ok=True, message=f"已禁用用户「{target['username']}」，其现有会话已失效")


@router.post("/users/{user_id}/enable", response_model=ActionResponse, summary="启用用户")
async def enable_user(user_id: str, request: Request) -> ActionResponse:
    admin = _admin(request)
    target = _target_user(user_id)
    _guard_target(admin, target)
    if not database.enable_user(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    return ActionResponse(ok=True, message=f"已启用用户「{target['username']}」，请让用户重新登录")


@router.post("/users/{user_id}/reset-password", response_model=AuthMessageResponse, summary="发起管理员密码重置")
async def reset_password(user_id: str, request: Request) -> AuthMessageResponse:
    admin = _admin(request)
    target = _target_user(user_id)
    _guard_target(admin, target)
    token = auth.create_password_reset_token(user_id)
    try:
        send_auth_email(
            recipient=str(target["email"]),
            subject="请重置你的 SaveFast 密码",
            text=(
                "你好，\n\n"
                "管理员已要求你重置 SaveFast 密码。请点击下面的链接设置新密码；"
                f"链接 {settings.password_reset_token_ttl_minutes} 分钟内有效，且只能使用一次：\n\n"
                f"{auth.password_reset_url(token)}\n\n"
                "设置新密码后才能重新登录。如果这不是你的操作，请联系管理员。"
            ),
        )
    except Exception as exc:  # noqa: BLE001 - 账号状态保持可恢复，具体原因写入服务端日志
        raise HTTPException(status_code=503, detail=f"重置邮件发送失败：{exc}") from exc
    database.set_password_reset_required(user_id, True)
    database.revoke_all_sessions(user_id)
    return AuthMessageResponse(message=f"已向「{target['email']}」发送一次性密码重置链接")


@router.delete("/users/{user_id}", response_model=ActionResponse, summary="删除用户")
async def delete_user(user_id: str, request: Request) -> ActionResponse:
    admin = _admin(request)
    target = _target_user(user_id)
    _guard_target(admin, target)
    if str(target.get("role") or "user") == "admin":
        if database.count_admins() <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一个管理员")
        raise HTTPException(status_code=400, detail="不能直接删除其他管理员账号")

    job_ids = database.list_user_job_ids(user_id)
    for job_id in job_ids:
        _delete_task_artifacts(job_id)
    if not database.delete_user(user_id):
        raise HTTPException(status_code=404, detail="用户不存在")
    return ActionResponse(ok=True, message=f"已删除用户「{target['username']}」及其 {len(job_ids)} 个任务")
