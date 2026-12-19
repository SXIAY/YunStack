import os
from dataclasses import dataclass

from app.runtime_paths import load_environment

load_environment()


@dataclass(frozen=True)
class Settings:
    OPENAI_API_KEY: str
    OPENAI_API_URL: str
    OPENAI_MODEL: str
    OPENAI_API_MODE: str
    EMBEDDING_PROVIDER: str
    EMBEDDING_OPENROUTER_URL: str
    EMBEDDING_OPENROUTER_API_KEY: str
    EMBEDDING_OPENROUTER_MODEL: str
    LOCAL_EMBEDDING_MODEL_PATH: str
    LOCAL_EMBEDDING_DEVICE: str
    LOCAL_EMBEDDING_BATCH_SIZE: int


def load_settings():
    """加载聊天模型和 Embedding 模型配置。"""
    embedding_provider = os.getenv("EMBEDDING_PROVIDER", "openrouter").strip().lower()
    if embedding_provider not in {"openrouter", "local"}:
        raise ValueError("EMBEDDING_PROVIDER 只能是 openrouter 或 local。")

    batch_size = int(os.getenv("LOCAL_EMBEDDING_BATCH_SIZE", "16").strip())
    if batch_size <= 0:
        raise ValueError("LOCAL_EMBEDDING_BATCH_SIZE 必须是正整数。")

    return Settings(
        OPENAI_API_KEY=os.getenv("OPENROUTER_API_KEY", "").strip(),
        OPENAI_API_URL=os.getenv(
            "OPENROUTER_API_URL", "https://openrouter.ai/api/v1"
        ).strip(),
        OPENAI_MODEL=os.getenv("OPENROUTER_MODEL", "").strip(),
        OPENAI_API_MODE=os.getenv("OPENAI_API_MODE", "auto").strip().lower(),
        EMBEDDING_PROVIDER=embedding_provider,
        # Embedding 使用独立中转配置，绝不复用聊天模型的 OPENROUTER_* 配置。
        EMBEDDING_OPENROUTER_URL=os.getenv(
            "EMBEDDING_OPENROUTER_URL", "https://openrouter.ai/api/v1"
        ).strip(),
        EMBEDDING_OPENROUTER_API_KEY=os.getenv(
            "EMBEDDING_OPENROUTER_API_KEY", ""
        ).strip(),
        EMBEDDING_OPENROUTER_MODEL=os.getenv(
            "EMBEDDING_OPENROUTER_MODEL", ""
        ).strip(),
        LOCAL_EMBEDDING_MODEL_PATH=os.getenv(
            "LOCAL_EMBEDDING_MODEL_PATH", ""
        ).strip(),
        LOCAL_EMBEDDING_DEVICE=os.getenv("LOCAL_EMBEDDING_DEVICE", "auto").strip(),
        LOCAL_EMBEDDING_BATCH_SIZE=batch_size,
    )


# 创建一个全局变量来保存配置
settings = load_settings()
