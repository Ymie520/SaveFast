"""会员支付、每日功能次数和 Stripe 事件的 SQLite 业务存储。"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from . import database
from .config import settings

_ACTIONS = ("parse", "download", "summary", "mindmap", "qa")


def now_iso() -> str:
    return database.now_iso()


def usage_date() -> str:
    """返回服务端认定的北京时间日期，绝不使用客户端日期。"""
    return datetime.now(ZoneInfo(settings.usage_timezone)).date().isoformat()


def _limits(plan: str) -> dict[str, int]:
    values = {
        "free": {
            "parse": settings.free_parse_daily_limit,
            "download": settings.free_download_daily_limit,
            "summary": settings.free_summary_daily_limit,
            "mindmap": settings.free_mindmap_daily_limit,
            "qa": settings.free_qa_daily_limit,
        },
        "plus": {
            "parse": settings.plus_parse_daily_limit,
            "download": settings.plus_download_daily_limit,
            "summary": settings.plus_summary_daily_limit,
            "mindmap": settings.plus_mindmap_daily_limit,
            "qa": settings.plus_qa_daily_limit,
        },
        "pro": {
            "parse": settings.pro_parse_daily_limit,
            "download": settings.pro_download_daily_limit,
            "summary": settings.pro_summary_daily_limit,
            "mindmap": settings.pro_mindmap_daily_limit,
            "qa": settings.pro_qa_daily_limit,
        },
    }
    if plan not in values:
        raise ValueError("会员方案不正确")
    return values[plan]


def plan_limits(plan: str) -> dict[str, int]:
    return dict(_limits(plan))


def get_entitlement(user_id: str) -> Optional[dict[str, Any]]:
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM entitlements WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def _active_plan_from_row(row: Optional[sqlite3.Row]) -> str:
    if not row:
        return "free"
    plan = str(row["plan"])
    expires_at = row["expires_at"]
    if plan in {"plus", "pro"} and expires_at and str(expires_at) > now_iso():
        return plan
    return "free"


def ensure_free_entitlement(user_id: str) -> dict[str, Any]:
    """确保账号有权益基线；每日次数单独按日期计算。"""
    current = get_entitlement(user_id)
    if current and _active_plan_from_row(current) in {"plus", "pro"}:
        return current
    if current and str(current.get("plan")) == "free":
        return current
    timestamp = now_iso()
    with database.connection(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO entitlements
              (user_id, plan, purchase_id, starts_at, expires_at, points_total, points_remaining, created_at, updated_at)
            VALUES (?, 'free', NULL, ?, NULL, 0, 0, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              plan = 'free', purchase_id = NULL, starts_at = excluded.starts_at,
              expires_at = NULL, points_total = 0, points_remaining = 0, updated_at = excluded.updated_at
            """,
            (user_id, timestamp, timestamp, timestamp),
        )
    return get_entitlement(user_id) or {"plan": "free", "starts_at": timestamp}


def active_paid_entitlement(user_id: str) -> Optional[dict[str, Any]]:
    entitlement = get_entitlement(user_id)
    if entitlement and _active_plan_from_row(entitlement) in {"plus", "pro"}:
        return entitlement
    return None


def create_purchase(
    *, purchase_id: str, user_id: str, plan: str, amount: int, currency: str,
    checkout_attempt_id: str, idempotency_key: str,
) -> Optional[dict[str, Any]]:
    if plan not in {"plus", "pro"}:
        raise ValueError("会员方案不正确")
    ensure_free_entitlement(user_id)
    with database.connection(immediate=True) as conn:
        row = conn.execute(
            "SELECT * FROM purchases WHERE checkout_attempt_id = ? OR idempotency_key = ?",
            (checkout_attempt_id, idempotency_key),
        ).fetchone()
        if row:
            return dict(row)
        entitlement = conn.execute(
            "SELECT plan, expires_at FROM entitlements WHERE user_id = ?", (user_id,)
        ).fetchone()
        if entitlement and str(entitlement["plan"]) in {"plus", "pro"} and entitlement["expires_at"] and str(entitlement["expires_at"]) > now_iso():
            return None
        timestamp = now_iso()
        conn.execute(
            """
            INSERT INTO purchases
              (id, user_id, plan, amount, currency, status, checkout_attempt_id, idempotency_key, created_at)
            VALUES (?, ?, ?, ?, ?, 'created', ?, ?, ?)
            """,
            (purchase_id, user_id, plan, amount, currency, checkout_attempt_id, idempotency_key, timestamp),
        )
        row = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
    return dict(row) if row else None


def get_purchase(purchase_id: str) -> Optional[dict[str, Any]]:
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
    return dict(row) if row else None


def get_purchase_by_session(session_id: str) -> Optional[dict[str, Any]]:
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM purchases WHERE stripe_session_id = ?", (session_id,)).fetchone()
    return dict(row) if row else None


def get_purchase_by_payment_intent(payment_intent_id: str) -> Optional[dict[str, Any]]:
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM purchases WHERE stripe_payment_intent_id = ?", (payment_intent_id,)).fetchone()
    return dict(row) if row else None


def set_purchase_session(purchase_id: str, session_id: str) -> Optional[dict[str, Any]]:
    with database.connection(immediate=True) as conn:
        conn.execute(
            "UPDATE purchases SET stripe_session_id = ?, status = 'pending' WHERE id = ? AND status IN ('created', 'pending')",
            (session_id, purchase_id),
        )
        row = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
    return dict(row) if row else None


def mark_purchase_failed(purchase_id: str, message: str) -> None:
    with database.connection(immediate=True) as conn:
        conn.execute(
            "UPDATE purchases SET status = 'failed', error_message = ? WHERE id = ? AND status != 'paid'",
            (message[:500], purchase_id),
        )


def fulfill_purchase(purchase_id: str, *, session_id: str, payment_intent_id: Optional[str]) -> str:
    """确认一次性付款并发放 30 天会员；重复 Webhook 不重复发放。"""
    with database.connection(immediate=True) as conn:
        purchase = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
        if not purchase:
            return "invalid"
        if purchase["status"] == "paid":
            return "already_paid"
        timestamp = datetime.now(timezone.utc)
        starts = timestamp.isoformat()
        expires = (timestamp + timedelta(days=settings.membership_days)).isoformat()
        conn.execute(
            """
            UPDATE purchases SET status = 'paid', stripe_session_id = COALESCE(stripe_session_id, ?),
              stripe_payment_intent_id = COALESCE(?, stripe_payment_intent_id), paid_at = ?,
              refund_status = 'none', refunded_amount = 0, error_message = NULL WHERE id = ? AND status != 'paid'
            """,
            (session_id, payment_intent_id, starts, purchase_id),
        )
        conn.execute(
            """
            INSERT INTO entitlements
              (user_id, plan, purchase_id, starts_at, expires_at, points_total, points_remaining, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET plan = excluded.plan, purchase_id = excluded.purchase_id,
              starts_at = excluded.starts_at, expires_at = excluded.expires_at,
              points_total = 0, points_remaining = 0, updated_at = excluded.updated_at
            """,
            (purchase["user_id"], purchase["plan"], purchase_id, starts, expires, starts, starts),
        )
    return "paid"


def apply_refund(*, purchase_id: str, amount: int, full: bool) -> str:
    """记录退款。全额退款撤销当前对应会员；部分退款保留权益。"""
    with database.connection(immediate=True) as conn:
        purchase = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
        if not purchase or purchase["status"] not in {"paid", "cancelled"}:
            return "invalid"
        refund_status = "full" if full else "partial"
        conn.execute(
            "UPDATE purchases SET refund_status = ?, refunded_amount = MAX(refunded_amount, ?) WHERE id = ?",
            (refund_status, max(0, amount), purchase_id),
        )
        if full:
            conn.execute(
                "UPDATE purchases SET status = 'cancelled', error_message = ? WHERE id = ?",
                ("已全额退款，会员权益已撤销", purchase_id),
            )
            conn.execute(
                """UPDATE entitlements SET plan = 'free', purchase_id = NULL, expires_at = NULL,
                   points_total = 0, points_remaining = 0, updated_at = ?
                   WHERE user_id = ? AND purchase_id = ?""",
                (now_iso(), purchase["user_id"], purchase_id),
            )
            conn.execute("DELETE FROM memberships WHERE user_id = ? AND purchase_id = ?", (purchase["user_id"], purchase_id))
        return refund_status


def claim_stripe_event(event_id: str, event_type: str, object_id: Optional[str]) -> bool:
    try:
        with database.connection(immediate=True) as conn:
            conn.execute(
                "INSERT INTO stripe_events (event_id, event_type, object_id, status, created_at) VALUES (?, ?, ?, 'processing', ?)",
                (event_id, event_type, object_id, now_iso()),
            )
    except sqlite3.IntegrityError:
        with database.connection(immediate=True) as conn:
            row = conn.execute("SELECT status, created_at FROM stripe_events WHERE event_id = ?", (event_id,)).fetchone()
            if not row:
                return False
            status = str(row["status"])
            if status == "processing":
                stale_before = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
                if str(row["created_at"]) < stale_before:
                    conn.execute(
                        "UPDATE stripe_events SET status = 'processing', created_at = ?, processed_at = NULL, error_message = NULL WHERE event_id = ? AND status = 'processing'",
                        (now_iso(), event_id),
                    )
                    return True
                return False
            if status in {"processed", "ignored"}:
                return False
            conn.execute("UPDATE stripe_events SET status = 'processing', created_at = ?, processed_at = NULL, error_message = NULL WHERE event_id = ?", (now_iso(), event_id))
    return True


def finish_stripe_event(event_id: str, status: str, error_message: Optional[str] = None) -> None:
    with database.connection(immediate=True) as conn:
        conn.execute(
            "UPDATE stripe_events SET status = ?, processed_at = ?, error_message = ? WHERE event_id = ?",
            (status, now_iso(), error_message[:500] if error_message else None, event_id),
        )


def _usage_state(conn: sqlite3.Connection, user_id: str, date: str, action: str, plan: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT used_count, reserved_count FROM usage_daily WHERE user_id = ? AND usage_date = ? AND action = ?",
        (user_id, date, action),
    ).fetchone()
    used = int(row["used_count"]) if row else 0
    reserved = int(row["reserved_count"]) if row else 0
    limit = _limits(plan)[action]
    return {"action": action, "used": used, "reserved": reserved, "limit": limit, "remaining": max(0, limit - used - reserved)}


def reserve_usage(user_id: str, *, action: str, request_key: str, job_id: Optional[str] = None) -> tuple[bool, dict[str, Any]]:
    """原子预留一次功能额度；重复 request_key 绝不会重复执行或扣减。"""
    if action not in _ACTIONS or not request_key or len(request_key) > 120:
        raise ValueError("功能用量参数不正确")
    date = usage_date()
    with database.connection(immediate=True) as conn:
        entitlement = conn.execute("SELECT * FROM entitlements WHERE user_id = ?", (user_id,)).fetchone()
        plan = _active_plan_from_row(entitlement)
        if not entitlement:
            timestamp = now_iso()
            conn.execute(
                "INSERT INTO entitlements (user_id, plan, starts_at, points_total, points_remaining, created_at, updated_at) VALUES (?, 'free', ?, 0, 0, ?, ?)",
                (user_id, timestamp, timestamp, timestamp),
            )
        existing = conn.execute("SELECT * FROM usage_requests WHERE request_key = ?", (request_key,)).fetchone()
        if existing:
            state = _usage_state(conn, user_id, str(existing["usage_date"]), action, plan)
            state.update({"duplicate": True, "request_status": str(existing["status"]), "job_id": existing["job_id"]})
            return False, state
        state = _usage_state(conn, user_id, date, action, plan)
        if state["remaining"] <= 0:
            state.update({"duplicate": False, "request_status": "limited"})
            return False, state
        timestamp = now_iso()
        conn.execute(
            "INSERT INTO usage_daily (user_id, usage_date, action, used_count, reserved_count) VALUES (?, ?, ?, 0, 1) ON CONFLICT(user_id, usage_date, action) DO UPDATE SET reserved_count = reserved_count + 1",
            (user_id, date, action),
        )
        conn.execute(
            "INSERT INTO usage_requests (request_key, user_id, usage_date, action, status, job_id, created_at, updated_at) VALUES (?, ?, ?, ?, 'reserved', ?, ?, ?)",
            (request_key, user_id, date, action, job_id, timestamp, timestamp),
        )
        state = _usage_state(conn, user_id, date, action, plan)
        state.update({"duplicate": False, "request_status": "reserved", "job_id": job_id})
        return True, state


def confirm_usage(request_key: str, *, job_id: Optional[str] = None) -> bool:
    with database.connection(immediate=True) as conn:
        row = conn.execute("SELECT * FROM usage_requests WHERE request_key = ?", (request_key,)).fetchone()
        if not row:
            return False
        if row["status"] == "confirmed":
            return True
        if row["status"] != "reserved":
            return False
        timestamp = now_iso()
        conn.execute("UPDATE usage_daily SET reserved_count = MAX(0, reserved_count - 1), used_count = used_count + 1 WHERE user_id = ? AND usage_date = ? AND action = ?", (row["user_id"], row["usage_date"], row["action"]))
        conn.execute("UPDATE usage_requests SET status = 'confirmed', job_id = COALESCE(?, job_id), updated_at = ? WHERE request_key = ? AND status = 'reserved'", (job_id, timestamp, request_key))
        return True


def release_usage(request_key: str) -> bool:
    with database.connection(immediate=True) as conn:
        row = conn.execute("SELECT * FROM usage_requests WHERE request_key = ?", (request_key,)).fetchone()
        if not row or row["status"] != "reserved":
            return False
        conn.execute("UPDATE usage_daily SET reserved_count = MAX(0, reserved_count - 1) WHERE user_id = ? AND usage_date = ? AND action = ?", (row["user_id"], row["usage_date"], row["action"]))
        conn.execute("UPDATE usage_requests SET status = 'released', updated_at = ? WHERE request_key = ? AND status = 'reserved'", (now_iso(), request_key))
        return True


def usage_request(request_key: str) -> Optional[dict[str, Any]]:
    with database.connection() as conn:
        row = conn.execute("SELECT * FROM usage_requests WHERE request_key = ?", (request_key,)).fetchone()
    return dict(row) if row else None


def entitlement_summary(user_id: str) -> dict[str, Any]:
    item = ensure_free_entitlement(user_id)
    plan = str(item.get("plan", "free")) if item.get("expires_at") and str(item["expires_at"]) > now_iso() else "free"
    date = usage_date()
    with database.connection() as conn:
        usage = {action: _usage_state(conn, user_id, date, action, plan) for action in _ACTIONS}
    result = dict(item)
    result.update({"plan": plan, "usage_date": date, "usage": usage})
    return result


def list_purchases(user_id: str) -> list[dict[str, Any]]:
    with database.connection() as conn:
        rows = conn.execute("SELECT * FROM purchases WHERE user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()
    return [dict(row) for row in rows]


def list_public_purchases(user_id: str) -> list[dict[str, Any]]:
    """返回普通用户可见的订阅结果，不暴露 Stripe 技术字段。"""
    purchases = list_purchases(user_id)
    result: list[dict[str, Any]] = []
    for purchase in purchases:
        status = str(purchase.get("status") or "")
        refund_status = str(purchase.get("refund_status") or "none")
        if status in {"created", "pending"}:
            continue
        if refund_status in {"full", "partial"} or status == "cancelled":
            display_status = "refunded"
        elif status == "paid":
            display_status = "success"
        else:
            display_status = "failed"
        result.append(
            {
                "plan": str(purchase["plan"]),
                "status": display_status,
                "created_at": str(purchase["created_at"]),
                "paid_at": purchase.get("paid_at"),
                "refund_status": refund_status,
            }
        )
    return result
