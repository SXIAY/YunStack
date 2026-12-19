"""应用配置。

聊天模型和 Embedding 模型分别按运行环境读取配置：

- 本地开发/桌面版：``LOCAL_CHAT_*``、``LOCAL_EMBEDDING_*``
- Vercel Functions：``VERCEL_CHAT_*``、``VERCEL_EMBEDDING_*``

这样本地 Air Outer 配置不会被 Vercel 的 OpenRouter 配置覆盖，聊天模型
配置也不会影响 Embedding 配置。为避免旧部署突然失效，仍保留旧变量的
只读兼容回退；新项目请只填写上面两组变量。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.runtime_paths import is_vercel, load_environment

load_environment()


def _env_first(*names: str, default: str = "") -> str:
    """按优先级返回第一个非空环境变量。"""
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return value.strip()
    return default


def _int_env_first(*names: str, default: int) -> int:
    raw = _env_first(*names, default=str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{names[0]} 必须是正整数。") from exc
    if value <= 0:
        raise ValueError(f"{names[0]} 必须是正整数。")
    return value


@dataclass(frozen=True)
class Settings:
    """同时保存两套配置，并暴露当前运行环境的兼容别名。"""

    environment: str

    # 本地聊天模型：Air Outer 等 OpenAI 兼容中转
    LOCAL_CHAT_API_KEY: str
    LOCAL_CHAT_API_URL: str
    LOCAL_CHAT_MODEL: str
    LOCAL_CHAT_API_MODE: str

    # Vercel 聊天模型：OpenRouter 等线上服务
    VERCEL_CHAT_API_KEY: str
    VERCEL_CHAT_API_URL: str
    VERCEL_CHAT_MODEL: str
    VERCEL_CHAT_API_MODE: str

    # 本地 Embedding。provider 可以是 local 或 openrouter
    LOCAL_EMBEDDING_PROVIDER: str
    LOCAL_EMBEDDING_API_URL: str
    LOCAL_EMBEDDING_API_KEY: str
    LOCAL_EMBEDDING_MODEL: str
    LOCAL_EMBEDDING_MODEL_PATH: str
    LOCAL_EMBEDDING_DEVICE: str
    LOCAL_EMBEDDING_BATCH_SIZE: int

    # Vercel Embedding，线上默认使用 OpenRouter
    VERCEL_EMBEDDING_PROVIDER: str
    VERCEL_EMBEDDING_API_URL: str
    VERCEL_EMBEDDING_API_KEY: str
    VERCEL_EMBEDDING_MODEL: str

    @property
    def _is_vercel(self) -> bool:
        return self.environment == "vercel"

    # 下面这些是现有业务代码使用的“当前运行时配置”别名。
    # 业务层不需要知道当前是在本地还是 Vercel。
    @property
    def CHAT_API_KEY(self) -> str:
        return self.VERCEL_CHAT_API_KEY if self._is_vercel else self.LOCAL_CHAT_API_KEY

    @property
    def CHAT_API_URL(self) -> str:
        return self.VERCEL_CHAT_API_URL if self._is_vercel else self.LOCAL_CHAT_API_URL

    @property
    def CHAT_MODEL(self) -> str:
        return self.VERCEL_CHAT_MODEL if self._is_vercel else self.LOCAL_CHAT_MODEL

    @property
    def CHAT_API_MODE(self) -> str:
        return self.VERCEL_CHAT_API_MODE if self._is_vercel else self.LOCAL_CHAT_API_MODE

    @property
    def EMBEDDING_PROVIDER(self) -> str:
        return (
            self.VERCEL_EMBEDDING_PROVIDER
            if self._is_vercel
            else self.LOCAL_EMBEDDING_PROVIDER
        )

    @property
    def EMBEDDING_OPENROUTER_URL(self) -> str:
        return (
            self.VERCEL_EMBEDDING_API_URL
            if self._is_vercel
            else self.LOCAL_EMBEDDING_API_URL
        )

    @property
    def EMBEDDING_OPENROUTER_API_KEY(self) -> str:
        return (
            self.VERCEL_EMBEDDING_API_KEY
            if self._is_vercel
            else self.LOCAL_EMBEDDING_API_KEY
        )

    @property
    def EMBEDDING_OPENROUTER_MODEL(self) -> str:
        return (
            self.VERCEL_EMBEDDING_MODEL
            if self._is_vercel
            else self.LOCAL_EMBEDDING_MODEL
        )

    # 旧代码兼容属性。新代码不要使用这些名称配置环境变量。
    @property
    def OPENAI_API_KEY(self) -> str:
        return self.CHAT_API_KEY

    @property
    def OPENAI_API_URL(self) -> str:
        return self.CHAT_API_URL

    @property
    def OPENAI_MODEL(self) -> str:
        return self.CHAT_MODEL

    @property
    def OPENAI_API_MODE(self) -> str:
        return self.CHAT_API_MODE


def _prefixed_env(
    prefix: str,
    suffix: str,
    *legacy_names: str,
    default: str = "",
) -> str:
    """读取 PREFIX_SUFFIX，并在迁移期回退到旧变量。"""
    return _env_first(f"{prefix}_{suffix}", *legacy_names, default=default)


def load_settings() -> Settings:
    """按当前运行环境读取配置。

    选择规则：

    - ``VERCEL=1``：当前运行时别名来自 ``VERCEL_*``；
    - 其他环境：当前运行时别名来自 ``LOCAL_*``；
    - 旧版统一变量只作为迁移期回退，不会覆盖新的环境专用变量。
    """
    environment = "vercel" if is_vercel() else "local"
    selected_prefix = "VERCEL" if environment == "vercel" else "LOCAL"
    selected_embedding_default = "openrouter" if environment == "vercel" else "local"

    legacy_chat_key = ("CHAT_API_KEY", "MODEL_API_KEY", "AIR_OUTER_API_KEY", "OPENROUTER_API_KEY")
    legacy_chat_url = ("CHAT_API_URL", "MODEL_API_URL", "AIR_OUTER_API_URL", "OPENROUTER_API_URL")
    legacy_chat_model = ("CHAT_MODEL", "MODEL_NAME", "AIR_OUTER_MODEL", "OPENROUTER_MODEL")
    legacy_chat_mode = ("CHAT_API_MODE", "MODEL_API_MODE", "AIR_OUTER_API_MODE", "OPENAI_API_MODE")
    legacy_embedding_provider = ("EMBEDDING_PROVIDER",)
    legacy_embedding_url = ("EMBEDDING_OPENROUTER_URL",)
    legacy_embedding_key = ("EMBEDDING_OPENROUTER_API_KEY",)
    legacy_embedding_model = ("EMBEDDING_OPENROUTER_MODEL",)

    local_chat_url = _prefixed_env("LOCAL", "CHAT_API_URL", *legacy_chat_url, default="https://ps.air-outer.com/v1")
    local_chat_model = _prefixed_env("LOCAL", "CHAT_MODEL", *legacy_chat_model, default="deepseek-v4.1-flash")
    local_chat_mode = _prefixed_env("LOCAL", "CHAT_API_MODE", *legacy_chat_mode, default="responses")
    vercel_chat_url = _prefixed_env("VERCEL", "CHAT_API_URL", *legacy_chat_url, default="https://openrouter.ai/api/v1")
    vercel_chat_model = _prefixed_env("VERCEL", "CHAT_MODEL", *legacy_chat_model)
    vercel_chat_mode = _prefixed_env("VERCEL", "CHAT_API_MODE", *legacy_chat_mode, default="chat_completions")

    local_embedding_provider = _prefixed_env(
        "LOCAL", "EMBEDDING_PROVIDER", *legacy_embedding_provider, default="local"
    ).lower()
    vercel_embedding_provider = _prefixed_env(
        "VERCEL", "EMBEDDING_PROVIDER", *legacy_embedding_provider, default="openrouter"
    ).lower()
    selected_provider = (
        vercel_embedding_provider if selected_prefix == "VERCEL" else local_embedding_provider
    )
    if selected_provider not in {"openrouter", "local"}:
        raise ValueError(
            f"{selected_prefix}_EMBEDDING_PROVIDER 只能是 openrouter 或 local。"
        )

    local_batch_size = _int_env_first("LOCAL_EMBEDDING_BATCH_SIZE", default=16)

    return Settings(
        environment=environment,
        LOCAL_CHAT_API_KEY=_prefixed_env("LOCAL", "CHAT_API_KEY", *legacy_chat_key),
        LOCAL_CHAT_API_URL=local_chat_url.rstrip("/"),
        LOCAL_CHAT_MODEL=local_chat_model,
        LOCAL_CHAT_API_MODE=local_chat_mode.lower(),
        VERCEL_CHAT_API_KEY=_prefixed_env("VERCEL", "CHAT_API_KEY", *legacy_chat_key),
        VERCEL_CHAT_API_URL=vercel_chat_url.rstrip("/"),
        VERCEL_CHAT_MODEL=vercel_chat_model,
        VERCEL_CHAT_API_MODE=vercel_chat_mode.lower(),
        LOCAL_EMBEDDING_PROVIDER=local_embedding_provider,
        LOCAL_EMBEDDING_API_URL=_prefixed_env(
            "LOCAL", "EMBEDDING_API_URL", *legacy_embedding_url,
            default="https://openrouter.ai/api/v1",
        ).rstrip("/"),
        LOCAL_EMBEDDING_API_KEY=_prefixed_env(
            "LOCAL", "EMBEDDING_API_KEY", *legacy_embedding_key,
        ),
        LOCAL_EMBEDDING_MODEL=_prefixed_env(
            "LOCAL", "EMBEDDING_MODEL", *legacy_embedding_model,
        ),
        LOCAL_EMBEDDING_MODEL_PATH=_env_first("LOCAL_EMBEDDING_MODEL_PATH"),
        LOCAL_EMBEDDING_DEVICE=_env_first("LOCAL_EMBEDDING_DEVICE", default="auto"),
        LOCAL_EMBEDDING_BATCH_SIZE=local_batch_size,
        VERCEL_EMBEDDING_PROVIDER=vercel_embedding_provider,
        VERCEL_EMBEDDING_API_URL=_prefixed_env(
            "VERCEL", "EMBEDDING_API_URL", *legacy_embedding_url,
            default="https://openrouter.ai/api/v1",
        ).rstrip("/"),
        VERCEL_EMBEDDING_API_KEY=_prefixed_env(
            "VERCEL", "EMBEDDING_API_KEY", *legacy_embedding_key,
        ),
        VERCEL_EMBEDDING_MODEL=_prefixed_env(
            "VERCEL", "EMBEDDING_MODEL", *legacy_embedding_model,
        ),
    )


# 应用启动时读取一次；运行时切换模型仍由各自的 API 负责。
settings = load_settings()
