"""用户注册、登录和 Bearer 会话认证服务。"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.agent.auth_repository import AuthUser, SQLiteAuthRepository


_ITERATIONS = 310_000
_SALT_BYTES = 16
_KEY_LENGTH = 32
_TOKEN_TTL = timedelta(days=7)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    """认证业务异常基类。"""


class AuthConflictError(AuthError):
    """用户名或邮箱已经被占用。"""


class AuthInvalidCredentialsError(AuthError):
    """登录凭证不正确。"""


class AuthTokenError(AuthError):
    """Bearer token 无效、过期、撤销或对应用户已禁用。"""


@dataclass(frozen=True)
class LoginResult:
    """登录成功后返回给 API 层的数据。"""

    access_token: str
    expires_at: str
    user: AuthUser


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _ITERATIONS,
        dklen=_KEY_LENGTH,
    )
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations_text, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_text)
        expected = bytes.fromhex(digest_hex)
        salt = bytes.fromhex(salt_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


class AuthService:
    """认证领域服务；仓库只负责 SQLite，规则集中放在这里。"""

    def __init__(
        self,
        repository: SQLiteAuthRepository,
        *,
        token_ttl: timedelta = _TOKEN_TTL,
    ) -> None:
        self.repository = repository
        self.token_ttl = token_ttl

    @staticmethod
    def _validate_registration(
        username: str,
        email: str | None,
        password: str,
    ) -> tuple[str, str | None, str]:
        username = username.strip()
        if not 2 <= len(username) <= 50:
            raise AuthError("用户名长度必须是 2 到 50 个字符。")
        if any(character.isspace() for character in username):
            raise AuthError("用户名不能包含空格。")

        normalized_email = email.strip().lower() if email and email.strip() else None
        if normalized_email and not _EMAIL_RE.fullmatch(normalized_email):
            raise AuthError("邮箱格式不正确。")

        if not 8 <= len(password) <= 128:
            raise AuthError("密码长度必须是 8 到 128 个字符。")
        return username, normalized_email, password

    def register(
        self,
        *,
        username: str,
        email: str | None,
        password: str,
        display_name: str | None = None,
    ) -> AuthUser:
        username, email, password = self._validate_registration(
            username, email, password
        )
        if self.repository.get_user_by_username(username) is not None:
            raise AuthConflictError("用户名已经被注册。")
        if email and self.repository.get_user_by_email(email) is not None:
            raise AuthConflictError("邮箱已经被注册。")

        try:
            return self.repository.create_user(
                username=username,
                email=email,
                password_hash=_hash_password(password),
                display_name=display_name,
            )
        except ValueError as error:
            # 处理并发注册造成的唯一约束冲突。
            raise AuthConflictError("用户名、邮箱或用户编号已经存在。") from error

    def login(
        self,
        *,
        username_or_email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> LoginResult:
        identifier = username_or_email.strip()
        user = self.repository.get_user_by_email(identifier)
        if user is None:
            user = self.repository.get_user_by_username(identifier)

        if user is None or not user.is_active or not _verify_password(
            password, user.password_hash
        ):
            raise AuthInvalidCredentialsError("用户名、邮箱或密码不正确。")

        access_token = secrets.token_urlsafe(32)
        expires_at = _iso(_now() + self.token_ttl)
        self.repository.save_session_token(
            user_id=user.user_id,
            token=access_token,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return LoginResult(
            access_token=access_token,
            expires_at=expires_at,
            user=user,
        )

    def authenticate_token(self, token: str) -> AuthUser:
        token = token.strip()
        if not token:
            raise AuthTokenError("登录凭证不能为空。")
        session = self.repository.get_session_token(token, mark_used=True)
        if session is None:
            raise AuthTokenError("登录凭证无效或已过期。")
        user = self.repository.get_user(session.user_id)
        if user is None or not user.is_active:
            raise AuthTokenError("用户不存在或已被禁用。")
        return user

    def logout(self, token: str) -> None:
        if token.strip():
            self.repository.revoke_session_token(token)
