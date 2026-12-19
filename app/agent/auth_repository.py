"""SQLite/PostgreSQL 认证数据仓库。

这个模块只负责认证数据的持久化，不负责 HTTP 接口、密码校验或 JWT 生成。
密码应当由上层先完成安全哈希后，再通过 ``create_user`` 保存；登录令牌也只在
数据库中保存 SHA-256 摘要，不保存可直接使用的原始 refresh token。
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.agent.sqlite_repositories import connection, default_database_path


@dataclass(frozen=True)
class AuthUser:
    """从 users 表读取的用户记录。"""

    user_id: str
    username: str
    email: str | None
    password_hash: str
    display_name: str | None
    is_active: bool
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class AuthSession:
    """从 refresh_tokens 表读取的登录会话记录。

    不包含原始 token，只包含数据库中的 token_id 和关联用户信息。
    """

    token_id: str
    user_id: str
    expires_at: str
    created_at: str
    revoked_at: str | None
    last_used_at: str | None
    user_agent: str | None
    ip_address: str | None


class SQLiteAuthRepository:
    """通过统一数据库连接保存用户和登录会话（本地 SQLite / 部署 PostgreSQL）。"""

    def __init__(self, database_path: Path | str | None = None) -> None:
        self.database_path = Path(database_path or default_database_path())
        self._initialize_tables()

    def _initialize_tables(self) -> None:
        """创建认证相关表；不会删除或修改已有业务表。"""
        with connection(self.database_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT UNIQUE,
                    password_hash TEXT NOT NULL,
                    display_name TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_lower "
                "ON users (lower(username))"
            )
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower "
                "ON users (lower(email)) WHERE email IS NOT NULL"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    revoked_at TEXT,
                    last_used_at TEXT,
                    user_agent TEXT,
                    ip_address TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id
                ON refresh_tokens(user_id)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_refresh_tokens_expires_at
                ON refresh_tokens(expires_at)
                """
            )

    @staticmethod
    def _normalize(value: str, field_name: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError(f"{field_name} 不能为空。")
        return value

    @staticmethod
    def _token_hash(token: str) -> str:
        token = SQLiteAuthRepository._normalize(token, "token")
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _now_text() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _is_expired(expires_at: str) -> bool:
        """兼容 ISO-8601 和 SQLite CURRENT_TIMESTAMP 两种时间格式。"""
        value = expires_at.strip()
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc) <= datetime.now(timezone.utc)

    @staticmethod
    def _to_user(row: sqlite3.Row) -> AuthUser:
        return AuthUser(
            user_id=row["user_id"],
            username=row["username"],
            email=row["email"],
            password_hash=row["password_hash"],
            display_name=row["display_name"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _to_session(row: sqlite3.Row) -> AuthSession:
        return AuthSession(
            token_id=row["token_id"],
            user_id=row["user_id"],
            expires_at=row["expires_at"],
            created_at=row["created_at"],
            revoked_at=row["revoked_at"],
            last_used_at=row["last_used_at"],
            user_agent=row["user_agent"],
            ip_address=row["ip_address"],
        )

    def get_user_by_email(self, email: str | None) -> AuthUser | None:
        """按邮箱查找用户；邮箱匹配不区分大小写。"""
        if email is None or not email.strip():
            return None
        email = self._normalize(email, "email")
        with connection(self.database_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE lower(email) = lower(?)",
                (email,),
            ).fetchone()
        return None if row is None else self._to_user(row)

    def get_user_by_username(self, username: str) -> AuthUser | None:
        """按用户名查找用户；用户名匹配不区分大小写。"""
        username = self._normalize(username, "username")
        with connection(self.database_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?)",
                (username,),
            ).fetchone()
        return None if row is None else self._to_user(row)

    def get_user(self, user_id: str) -> AuthUser | None:
        """按用户编号查找用户。"""
        user_id = self._normalize(user_id, "user_id")
        with connection(self.database_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return None if row is None else self._to_user(row)

    def create_user(
        self,
        *,
        username: str,
        email: str | None,
        password_hash: str,
        display_name: str | None = None,
        user_id: str | None = None,
    ) -> AuthUser:
        """创建用户并返回记录。

        ``password_hash`` 必须是上层密码哈希库生成的结果，不能传明文密码。
        """
        username = self._normalize(username, "username")
        email = email.strip().lower() if email is not None and email.strip() else None
        password_hash = self._normalize(password_hash, "password_hash")
        user_id = self._normalize(user_id, "user_id") if user_id else str(uuid4())
        display_name = display_name.strip() if display_name is not None else None

        try:
            with connection(self.database_path) as conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, username, email, password_hash, display_name
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, username, email, password_hash, display_name),
                )
                row = conn.execute(
                    "SELECT * FROM users WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("用户名、邮箱或用户编号已经存在。") from exc

        if row is None:
            raise RuntimeError("用户创建成功后未能读取用户记录。")
        return self._to_user(row)

    def save_session_token(
        self,
        *,
        user_id: str,
        token: str,
        expires_at: str,
        token_id: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthSession:
        """保存一个 refresh token 会话。

        调用方拿到的 ``token`` 可以返回给客户端，但数据库只保存其 SHA-256 摘要。
        ``expires_at`` 建议传 UTC ISO-8601 字符串，例如 ``2026-12-31T12:00:00+00:00``。
        """
        user_id = self._normalize(user_id, "user_id")
        token = self._normalize(token, "token")
        expires_at = self._normalize(expires_at, "expires_at")
        token_id = self._normalize(token_id, "token_id") if token_id else str(uuid4())
        token_hash = self._token_hash(token)

        if self.get_user(user_id) is None:
            raise ValueError("用户不存在。")

        try:
            with connection(self.database_path) as conn:
                conn.execute(
                    """
                    INSERT INTO refresh_tokens (
                        token_id, user_id, token_hash, expires_at,
                        user_agent, ip_address
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        token_id,
                        user_id,
                        token_hash,
                        expires_at,
                        user_agent,
                        ip_address,
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM refresh_tokens WHERE token_id = ?",
                    (token_id,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("token_id 或 token 已经存在。") from exc

        if row is None:
            raise RuntimeError("登录会话保存成功后未能读取会话记录。")
        return self._to_session(row)

    def get_session_token(
        self,
        token: str,
        *,
        include_expired: bool = False,
        include_revoked: bool = False,
        mark_used: bool = False,
    ) -> AuthSession | None:
        """读取登录会话。

        默认只返回仍有效的会话：未撤销且未过期。需要审计历史时，可以打开
        ``include_expired`` 或 ``include_revoked``。传入 ``mark_used=True`` 时，
        读取成功后会更新 ``last_used_at``。
        """
        token_hash = self._token_hash(token)
        with connection(self.database_path) as conn:
            row = conn.execute(
                "SELECT * FROM refresh_tokens WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()

            if row is None:
                return None
            if not include_revoked and row["revoked_at"] is not None:
                return None
            if not include_expired and self._is_expired(row["expires_at"]):
                return None

            if mark_used:
                used_at = self._now_text()
                conn.execute(
                    """
                    UPDATE refresh_tokens
                    SET last_used_at = ?
                    WHERE token_id = ?
                    """,
                    (used_at, row["token_id"]),
                )
                row = conn.execute(
                    "SELECT * FROM refresh_tokens WHERE token_id = ?",
                    (row["token_id"],),
                ).fetchone()

        return self._to_session(row)

    def revoke_session_token(self, token: str) -> bool:
        """撤销一个登录会话；返回本次是否实际撤销了记录。"""
        token_hash = self._token_hash(token)
        with connection(self.database_path) as conn:
            cursor = conn.execute(
                """
                UPDATE refresh_tokens
                SET revoked_at = COALESCE(revoked_at, ?)
                WHERE token_hash = ? AND revoked_at IS NULL
                """,
                (self._now_text(), token_hash),
            )
        return cursor.rowcount > 0

    def revoke_user_sessions(self, user_id: str) -> int:
        """撤销用户的全部有效登录会话，返回实际撤销数量。"""
        user_id = self._normalize(user_id, "user_id")
        with connection(self.database_path) as conn:
            cursor = conn.execute(
                """
                UPDATE refresh_tokens
                SET revoked_at = COALESCE(revoked_at, ?)
                WHERE user_id = ? AND revoked_at IS NULL
                """,
                (self._now_text(), user_id),
            )
        return cursor.rowcount
