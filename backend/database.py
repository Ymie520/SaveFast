"""SQLite 持久化层。

账号、会话和认证令牌使用 SQLite 保存，不与下载/总结任务的 JSON 文件混用。
每次操作使用独立连接，事务由本模块统一提交或回滚，便于 FastAPI 请求和任务线程并发访问。
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from .config import settings


def now_iso() -> str:
    """返回统一的 UTC ISO 时间，便于 SQLite 比较和跨进程读取。"""
    return datetime.now(timezone.utc).isoformat()


def _legacy_username(email: str, user_id: str, existing: set[str]) -> str:
    """为旧账号生成稳定、合法且不冲突的用户名。"""
    local = email.split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9_-]+", "_", local)
    base = re.sub(r"_+", "_", base).strip("_-_")
    if len(base) < 3:
        base = f"user_{base}".strip("_")
    base = (base or "user")[:24]
    candidate = base
    if candidate.lower() in existing:
        suffix = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:6]
        candidate = f"{base[:24 - len(suffix) - 1]}_{suffix}"
    return candidate[:24]


def _database_path() -> Path:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connection(*, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """打开一条短连接，并在退出时提交或回滚。"""
    conn = sqlite3.connect(str(_database_path()), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield conn
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """初始化账号相关表和索引。

    WAL 必须在事务外设置；表结构创建仍放在显式事务中，保证初始化失败时不会留下半套结构。
    """
    conn = sqlite3.connect(str(_database_path()), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("BEGIN IMMEDIATE")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                username TEXT COLLATE NOCASE,
                role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
                password_hash TEXT NOT NULL,
                password_reset_required INTEGER NOT NULL DEFAULT 0 CHECK (password_reset_required IN (0, 1)),
                email_verified INTEGER NOT NULL DEFAULT 0 CHECK (email_verified IN (0, 1)),
                disabled_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT
            );

            CREATE TABLE IF NOT EXISTS auth_tokens (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                kind TEXT NOT NULL CHECK (kind IN ('email_verification', 'password_reset')),
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT
            );

            CREATE TABLE IF NOT EXISTS auth_login_limits (
                key TEXT PRIMARY KEY,
                failures INTEGER NOT NULL DEFAULT 0,
                window_started_at TEXT NOT NULL,
                blocked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS job_owners (
                job_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS purchases (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                plan TEXT NOT NULL CHECK (plan IN ('plus', 'pro')),
                amount INTEGER NOT NULL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('created', 'pending', 'paid', 'failed', 'cancelled')),
                checkout_attempt_id TEXT NOT NULL UNIQUE,
                idempotency_key TEXT NOT NULL UNIQUE,
                stripe_session_id TEXT UNIQUE,
                stripe_payment_intent_id TEXT,
                refund_status TEXT NOT NULL DEFAULT 'none' CHECK (refund_status IN ('none', 'partial', 'full')),
                refunded_amount INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                paid_at TEXT,
                error_message TEXT
            );

            CREATE TABLE IF NOT EXISTS memberships (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                plan TEXT NOT NULL CHECK (plan IN ('plus', 'pro')),
                purchase_id TEXT NOT NULL UNIQUE REFERENCES purchases(id),
                starts_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                points_total INTEGER NOT NULL,
                points_remaining INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS entitlements (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                plan TEXT NOT NULL CHECK (plan IN ('free', 'plus', 'pro')),
                purchase_id TEXT UNIQUE REFERENCES purchases(id),
                starts_at TEXT NOT NULL,
                expires_at TEXT,
                points_total INTEGER NOT NULL,
                points_remaining INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS usage_ledger (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                action TEXT NOT NULL CHECK (action IN ('summary', 'mindmap', 'qa', 'refund')),
                points INTEGER NOT NULL,
                request_key TEXT NOT NULL UNIQUE,
                job_id TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS usage_daily (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                usage_date TEXT NOT NULL,
                action TEXT NOT NULL CHECK (action IN ('parse', 'download', 'summary', 'mindmap', 'qa')),
                used_count INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0),
                reserved_count INTEGER NOT NULL DEFAULT 0 CHECK (reserved_count >= 0),
                PRIMARY KEY (user_id, usage_date, action)
            );

            CREATE TABLE IF NOT EXISTS usage_requests (
                request_key TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                usage_date TEXT NOT NULL,
                action TEXT NOT NULL CHECK (action IN ('parse', 'download', 'summary', 'mindmap', 'qa')),
                status TEXT NOT NULL CHECK (status IN ('reserved', 'confirmed', 'released')),
                job_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_usage_daily_user_date ON usage_daily(user_id, usage_date);
            CREATE INDEX IF NOT EXISTS idx_usage_requests_user_date ON usage_requests(user_id, usage_date);


            CREATE TABLE IF NOT EXISTS stripe_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                object_id TEXT,
                status TEXT NOT NULL CHECK (status IN ('processing', 'processed', 'ignored', 'failed')),
                created_at TEXT NOT NULL,
                processed_at TEXT,
                error_message TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_purchases_session ON purchases(stripe_session_id);
            CREATE INDEX IF NOT EXISTS idx_memberships_expires_at ON memberships(expires_at);
            CREATE INDEX IF NOT EXISTS idx_entitlements_expires_at ON entitlements(expires_at);
            CREATE INDEX IF NOT EXISTS idx_usage_user_id ON usage_ledger(user_id);
            CREATE INDEX IF NOT EXISTS idx_stripe_events_status ON stripe_events(status);

            CREATE INDEX IF NOT EXISTS idx_job_owners_user_id ON job_owners(user_id);
            CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
            CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);
            CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_kind ON auth_tokens(user_id, kind);
            CREATE INDEX IF NOT EXISTS idx_auth_tokens_expires_at ON auth_tokens(expires_at);
            """
        )
        # 旧版本数据库可能已经创建 users/purchases，但没有新字段；按列迁移，保留本地账号和订单。
        user_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "username" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN username TEXT")
        if "role" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        if "password_reset_required" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN password_reset_required INTEGER NOT NULL DEFAULT 0")
        if "disabled_at" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN disabled_at TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username COLLATE NOCASE) WHERE username IS NOT NULL AND username != ''"
        )
        existing_usernames = {
            str(row[0]).lower()
            for row in conn.execute("SELECT username FROM users WHERE username IS NOT NULL AND username != ''").fetchall()
        }
        legacy_users = conn.execute(
            "SELECT id, email FROM users WHERE username IS NULL OR username = '' ORDER BY created_at, id"
        ).fetchall()
        for legacy_user in legacy_users:
            username = _legacy_username(str(legacy_user["email"]), str(legacy_user["id"]), existing_usernames)
            conn.execute("UPDATE users SET username = ?, updated_at = ? WHERE id = ?", (username, now_iso(), legacy_user["id"]))
            existing_usernames.add(username.lower())
        if settings.admin_email:
            conn.execute(
                "UPDATE users SET role = 'admin', updated_at = ? WHERE lower(email) = lower(?)",
                (now_iso(), settings.admin_email.strip()),
            )

        # 旧版本数据库可能已经创建 purchases，但没有退款字段；按列迁移即可，避免破坏本地订单记录。
        purchase_columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(purchases)").fetchall()}
        if "refund_status" not in purchase_columns:
            conn.execute("ALTER TABLE purchases ADD COLUMN refund_status TEXT NOT NULL DEFAULT 'none'")
        if "refunded_amount" not in purchase_columns:
            conn.execute("ALTER TABLE purchases ADD COLUMN refunded_amount INTEGER NOT NULL DEFAULT 0")
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.close()


def create_user(
    *,
    user_id: str,
    email: str,
    password_hash: str,
    username: Optional[str] = None,
    created_at: Optional[str] = None,
) -> bool:
    """创建用户。邮箱或用户名唯一冲突时返回 False，不覆盖已有账号。"""
    timestamp = created_at or now_iso()
    role = "admin" if settings.admin_email and str(settings.admin_email).strip().lower() == email.lower() else "user"
    try:
        with connection(immediate=True) as conn:
            username_value = username
            if not username_value:
                existing_usernames = {
                    str(row[0]).lower()
                    for row in conn.execute("SELECT username FROM users WHERE username IS NOT NULL AND username != ''").fetchall()
                }
                username_value = _legacy_username(email, user_id, existing_usernames)
            conn.execute(
                """
                INSERT INTO users (id, email, username, role, password_hash, email_verified, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (user_id, email, username_value, role, password_hash, timestamp, timestamp),
            )
    except sqlite3.IntegrityError:
        return False
    return True


def get_user_by_email(email: str) -> Optional[dict[str, Any]]:
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: str) -> Optional[dict[str, Any]]:
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def get_user_by_login_identifier(identifier: str) -> Optional[dict[str, Any]]:
    """按用户名或邮箱读取账号，两个字段均大小写不敏感。"""
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE (email = ? OR username = ?) AND disabled_at IS NULL",
            (identifier, identifier),
        ).fetchone()
    return dict(row) if row else None


def set_email_verified(user_id: str) -> bool:
    """标记邮箱已验证；重复调用保持成功且不重复生成任何权益。"""
    with connection(immediate=True) as conn:
        cursor = conn.execute(
            "UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?",
            (now_iso(), user_id),
        )
    return cursor.rowcount == 1


def update_last_login(user_id: str) -> None:
    with connection(immediate=True) as conn:
        conn.execute(
            "UPDATE users SET last_login_at = ?, updated_at = ? WHERE id = ?",
            (now_iso(), now_iso(), user_id),
        )


def create_session(
    *,
    token_hash: str,
    user_id: str,
    created_at: str,
    expires_at: str,
) -> None:
    with connection(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (token_hash, user_id, created_at, expires_at),
        )


def get_user_by_session(token_hash: str) -> Optional[dict[str, Any]]:
    with connection() as conn:
        row = conn.execute(
            """
            SELECT u.*
            FROM sessions AS s
            JOIN users AS u ON u.id = s.user_id
            WHERE s.token_hash = ?
              AND s.revoked_at IS NULL
              AND s.expires_at > ?
              AND u.disabled_at IS NULL
            """,
            (token_hash, now_iso()),
        ).fetchone()
    return dict(row) if row else None


def revoke_session(token_hash: str) -> None:
    with connection(immediate=True) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (now_iso(), token_hash),
        )


def revoke_all_sessions(user_id: str) -> None:
    with connection(immediate=True) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (now_iso(), user_id),
        )


def create_auth_token(
    *,
    token_hash: str,
    user_id: str,
    kind: str,
    created_at: str,
    expires_at: str,
) -> None:
    if kind not in {"email_verification", "password_reset"}:
        raise ValueError("认证令牌类型不正确")
    with connection(immediate=True) as conn:
        # 同一用户同一用途只保留最新令牌，旧邮件链接立即失效。
        conn.execute(
            """
            UPDATE auth_tokens
            SET used_at = COALESCE(used_at, ?)
            WHERE user_id = ? AND kind = ? AND used_at IS NULL
            """,
            (created_at, user_id, kind),
        )
        conn.execute(
            """
            INSERT INTO auth_tokens (token_hash, user_id, kind, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (token_hash, user_id, kind, created_at, expires_at),
        )


def consume_email_verification(token_hash: str) -> Optional[str]:
    """原子消费邮箱验证令牌，成功返回 user_id。"""
    with connection(immediate=True) as conn:
        row = conn.execute(
            """
            SELECT user_id FROM auth_tokens
            WHERE token_hash = ? AND kind = 'email_verification'
              AND used_at IS NULL AND expires_at > ?
            """,
            (token_hash, now_iso()),
        ).fetchone()
        if not row:
            return None
        timestamp = now_iso()
        cursor = conn.execute(
            "UPDATE auth_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL",
            (timestamp, token_hash),
        )
        if cursor.rowcount != 1:
            return None
        conn.execute(
            "UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?",
            (timestamp, row["user_id"]),
        )
        return str(row["user_id"])


def consume_password_reset(token_hash: str, password_hash: str) -> Optional[str]:
    """原子消费密码找回令牌、更新密码并撤销旧会话。"""
    with connection(immediate=True) as conn:
        row = conn.execute(
            """
            SELECT user_id FROM auth_tokens
            WHERE token_hash = ? AND kind = 'password_reset'
              AND used_at IS NULL AND expires_at > ?
            """,
            (token_hash, now_iso()),
        ).fetchone()
        if not row:
            return None
        user_id = str(row["user_id"])
        timestamp = now_iso()
        cursor = conn.execute(
            "UPDATE auth_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL",
            (timestamp, token_hash),
        )
        if cursor.rowcount != 1:
            return None
        conn.execute(
            "UPDATE users SET password_hash = ?, password_reset_required = 0, updated_at = ? WHERE id = ?",
            (password_hash, timestamp, user_id),
        )
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (timestamp, user_id),
        )
        return user_id


def login_rate_allowed(key: str, *, max_failures: int = 5, window_seconds: int = 900) -> bool:
    """检查登录失败窗口；超过次数后暂时拒绝继续尝试。"""
    now = datetime.now(timezone.utc)
    with connection(immediate=True) as conn:
        row = conn.execute(
            "SELECT failures, window_started_at, blocked_until FROM auth_login_limits WHERE key = ?",
            (key,),
        ).fetchone()
        if not row:
            return True
        try:
            window_started = datetime.fromisoformat(str(row["window_started_at"]))
        except ValueError:
            window_started = now
        if (now - window_started).total_seconds() >= window_seconds:
            conn.execute("DELETE FROM auth_login_limits WHERE key = ?", (key,))
            return True
        blocked_until = row["blocked_until"]
        if blocked_until:
            try:
                if datetime.fromisoformat(str(blocked_until)) > now:
                    return False
            except ValueError:
                pass
        return int(row["failures"] or 0) < max_failures


def record_login_failure(key: str, *, max_failures: int = 5, block_seconds: int = 900) -> None:
    now = datetime.now(timezone.utc)
    now_text = now.isoformat()
    with connection(immediate=True) as conn:
        row = conn.execute(
            "SELECT failures, window_started_at FROM auth_login_limits WHERE key = ?",
            (key,),
        ).fetchone()
        if not row:
            failures = 1
            window_started = now_text
        else:
            try:
                started = datetime.fromisoformat(str(row["window_started_at"]))
            except ValueError:
                started = now
            if (now - started).total_seconds() >= 900:
                failures = 1
                window_started = now_text
            else:
                failures = int(row["failures"] or 0) + 1
                window_started = str(row["window_started_at"])
        blocked_until = (
            (now + timedelta(seconds=block_seconds)).isoformat()
            if failures >= max_failures
            else None
        )
        conn.execute(
            """
            INSERT INTO auth_login_limits (key, failures, window_started_at, blocked_until)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                failures = excluded.failures,
                window_started_at = excluded.window_started_at,
                blocked_until = excluded.blocked_until
            """,
            (key, failures, window_started, blocked_until),
        )


def clear_login_failures(key: str) -> None:
    with connection(immediate=True) as conn:
        conn.execute("DELETE FROM auth_login_limits WHERE key = ?", (key,))


def assign_job_owner(job_id: str, user_id: str) -> None:
    """为新任务建立唯一归属；重复写入同一归属是幂等的。"""
    with connection(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO job_owners (job_id, user_id, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET user_id = excluded.user_id
            """,
            (job_id, user_id, now_iso()),
        )


def get_job_owner(job_id: str) -> Optional[str]:
    with connection() as conn:
        row = conn.execute("SELECT user_id FROM job_owners WHERE job_id = ?", (job_id,)).fetchone()
    return str(row["user_id"]) if row else None


def list_job_ids_for_user(user_id: str) -> set[str]:
    with connection() as conn:
        rows = conn.execute("SELECT job_id FROM job_owners WHERE user_id = ?", (user_id,)).fetchall()
    return {str(row["job_id"]) for row in rows}


def remove_job_owner(job_id: str) -> None:
    with connection(immediate=True) as conn:
        conn.execute("DELETE FROM job_owners WHERE job_id = ?", (job_id,))


def set_password_reset_required(user_id: str, required: bool) -> bool:
    """设置管理员要求用户重置密码的标记。"""
    with connection(immediate=True) as conn:
        cursor = conn.execute(
            "UPDATE users SET password_reset_required = ?, updated_at = ? WHERE id = ?",
            (1 if required else 0, now_iso(), user_id),
        )
    return cursor.rowcount == 1


def disable_user(user_id: str) -> bool:
    """禁用用户并立即撤销其全部会话。"""
    timestamp = now_iso()
    with connection(immediate=True) as conn:
        cursor = conn.execute(
            "UPDATE users SET disabled_at = COALESCE(disabled_at, ?), updated_at = ? WHERE id = ?",
            (timestamp, timestamp, user_id),
        )
        if cursor.rowcount != 1:
            return False
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
            (timestamp, user_id),
        )
    return True


def enable_user(user_id: str) -> bool:
    """启用用户；旧会话不会恢复。"""
    with connection(immediate=True) as conn:
        cursor = conn.execute(
            "UPDATE users SET disabled_at = NULL, updated_at = ? WHERE id = ?",
            (now_iso(), user_id),
        )
    return cursor.rowcount == 1


def delete_user(user_id: str) -> bool:
    """删除用户；外键级联负责清理其认证、任务归属、订单和用量数据。"""
    with connection(immediate=True) as conn:
        cursor = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cursor.rowcount == 1


def count_admins() -> int:
    with connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS count FROM users WHERE role = 'admin' AND disabled_at IS NULL").fetchone()
    return int(row["count"] if row else 0)


def list_user_job_ids(user_id: str) -> set[str]:
    return list_job_ids_for_user(user_id)


def list_users() -> list[dict[str, Any]]:
    """按注册时间返回管理员用户目录。"""
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT id, email, username, role, email_verified, disabled_at,
                   password_reset_required, created_at, last_login_at
            FROM users ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_active_sessions() -> list[dict[str, Any]]:
    """返回尚未撤销且未过期的会话摘要，不包含会话令牌。"""
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.role, u.email_verified,
                   u.last_login_at, COUNT(s.token_hash) AS active_session_count,
                   MAX(s.created_at) AS latest_session_at
            FROM sessions AS s
            JOIN users AS u ON u.id = s.user_id
            WHERE s.revoked_at IS NULL AND s.expires_at > ?
            GROUP BY u.id
            ORDER BY latest_session_at DESC
            """,
            (now_iso(),),
        ).fetchall()
    return [dict(row) for row in rows]
def cleanup_expired_auth_data() -> None:
    """清理过期会话和已使用/过期认证令牌，避免数据库无限增长。"""
    timestamp = now_iso()
    with connection(immediate=True) as conn:
        conn.execute(
            "DELETE FROM sessions WHERE expires_at <= ? OR revoked_at IS NOT NULL",
            (timestamp,),
        )
        conn.execute(
            "DELETE FROM auth_tokens WHERE expires_at <= ? OR used_at IS NOT NULL",
            (timestamp,),
        )


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """只返回可以交给前端的用户字段，绝不包含密码哈希。"""
    return {
        "id": str(user["id"]),
        "username": str(user.get("username") or ""),
        "email": str(user["email"]),
        "role": str(user.get("role") or "user"),
        "email_verified": bool(user["email_verified"]),
        "created_at": str(user["created_at"]),
    }
