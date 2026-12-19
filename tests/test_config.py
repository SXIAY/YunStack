from app.config import load_settings


def _clear_config_env(monkeypatch):
    names = (
        "VERCEL",
        "LOCAL_CHAT_API_URL", "LOCAL_CHAT_API_KEY", "LOCAL_CHAT_MODEL", "LOCAL_CHAT_API_MODE",
        "VERCEL_CHAT_API_URL", "VERCEL_CHAT_API_KEY", "VERCEL_CHAT_MODEL", "VERCEL_CHAT_API_MODE",
        "LOCAL_EMBEDDING_PROVIDER", "LOCAL_EMBEDDING_API_URL", "LOCAL_EMBEDDING_API_KEY", "LOCAL_EMBEDDING_MODEL",
        "LOCAL_EMBEDDING_MODEL_PATH", "LOCAL_EMBEDDING_DEVICE", "LOCAL_EMBEDDING_BATCH_SIZE",
        "VERCEL_EMBEDDING_PROVIDER", "VERCEL_EMBEDDING_API_URL", "VERCEL_EMBEDDING_API_KEY", "VERCEL_EMBEDDING_MODEL",
        "CHAT_API_URL", "CHAT_API_KEY", "CHAT_MODEL", "CHAT_API_MODE",
        "MODEL_API_URL", "MODEL_API_KEY", "MODEL_NAME", "MODEL_API_MODE",
        "AIR_OUTER_API_URL", "AIR_OUTER_API_KEY", "AIR_OUTER_MODEL", "AIR_OUTER_API_MODE",
        "OPENROUTER_API_URL", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "OPENAI_API_MODE",
        "EMBEDDING_PROVIDER", "EMBEDDING_OPENROUTER_URL", "EMBEDDING_OPENROUTER_API_KEY", "EMBEDDING_OPENROUTER_MODEL",
    )
    for name in names:
        monkeypatch.delenv(name, raising=False)


def test_local_environment_uses_only_local_prefixed_values(monkeypatch):
    _clear_config_env(monkeypatch)
    monkeypatch.setenv("LOCAL_CHAT_API_URL", "https://local-relay.example/v1")
    monkeypatch.setenv("LOCAL_CHAT_API_KEY", "local-chat-key")
    monkeypatch.setenv("LOCAL_CHAT_MODEL", "local-chat-model")
    monkeypatch.setenv("LOCAL_CHAT_API_MODE", "responses")
    monkeypatch.setenv("VERCEL_CHAT_API_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("VERCEL_CHAT_API_KEY", "vercel-chat-key")
    monkeypatch.setenv("VERCEL_CHAT_MODEL", "vercel-chat-model")
    monkeypatch.setenv("LOCAL_EMBEDDING_PROVIDER", "local")
    monkeypatch.setenv("LOCAL_EMBEDDING_MODEL_PATH", "embed_model")
    monkeypatch.setenv("VERCEL_EMBEDDING_PROVIDER", "openrouter")
    monkeypatch.setenv("VERCEL_EMBEDDING_API_KEY", "vercel-embedding-key")

    settings = load_settings()

    assert settings.environment == "local"
    assert settings.CHAT_API_URL == "https://local-relay.example/v1"
    assert settings.CHAT_API_KEY == "local-chat-key"
    assert settings.CHAT_MODEL == "local-chat-model"
    assert settings.CHAT_API_MODE == "responses"
    assert settings.EMBEDDING_PROVIDER == "local"
    assert settings.LOCAL_EMBEDDING_MODEL_PATH == "embed_model"
    assert settings.EMBEDDING_OPENROUTER_API_KEY == ""


def test_vercel_environment_uses_only_vercel_prefixed_values(monkeypatch):
    _clear_config_env(monkeypatch)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("LOCAL_CHAT_API_URL", "https://ps.air-outer.com/v1")
    monkeypatch.setenv("LOCAL_CHAT_API_KEY", "local-chat-key")
    monkeypatch.setenv("LOCAL_CHAT_MODEL", "deepseek-v4.1-flash")
    monkeypatch.setenv("VERCEL_CHAT_API_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("VERCEL_CHAT_API_KEY", "vercel-chat-key")
    monkeypatch.setenv("VERCEL_CHAT_MODEL", "openrouter/chat-model")
    monkeypatch.setenv("VERCEL_CHAT_API_MODE", "chat_completions")
    monkeypatch.setenv("LOCAL_EMBEDDING_PROVIDER", "local")
    monkeypatch.setenv("VERCEL_EMBEDDING_PROVIDER", "openrouter")
    monkeypatch.setenv("VERCEL_EMBEDDING_API_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("VERCEL_EMBEDDING_API_KEY", "vercel-embedding-key")
    monkeypatch.setenv("VERCEL_EMBEDDING_MODEL", "openrouter/embed-model")

    settings = load_settings()

    assert settings.environment == "vercel"
    assert settings.CHAT_API_URL == "https://openrouter.ai/api/v1"
    assert settings.CHAT_API_KEY == "vercel-chat-key"
    assert settings.CHAT_MODEL == "openrouter/chat-model"
    assert settings.CHAT_API_MODE == "chat_completions"
    assert settings.EMBEDDING_PROVIDER == "openrouter"
    assert settings.EMBEDDING_OPENROUTER_API_KEY == "vercel-embedding-key"
    assert settings.EMBEDDING_OPENROUTER_MODEL == "openrouter/embed-model"


def test_chat_variables_are_independent_from_embedding(monkeypatch):
    _clear_config_env(monkeypatch)
    monkeypatch.setenv("CHAT_API_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("CHAT_API_KEY", "chat-key")
    monkeypatch.setenv("CHAT_MODEL", "chat-model")
    monkeypatch.setenv("CHAT_API_MODE", "chat_completions")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    monkeypatch.setenv("EMBEDDING_OPENROUTER_API_KEY", "embedding-key")
    monkeypatch.setenv("EMBEDDING_OPENROUTER_MODEL", "embedding-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "old-chat-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "old-chat-model")

    settings = load_settings()

    assert settings.CHAT_API_URL == "https://openrouter.ai/api/v1"
    assert settings.CHAT_API_KEY == "chat-key"
    assert settings.CHAT_MODEL == "chat-model"
    assert settings.CHAT_API_MODE == "chat_completions"
    assert settings.EMBEDDING_PROVIDER == "local"
    assert settings.EMBEDDING_OPENROUTER_API_KEY == "embedding-key"
    assert settings.EMBEDDING_OPENROUTER_MODEL == "embedding-model"


def test_legacy_chat_variables_are_supported(monkeypatch):
    _clear_config_env(monkeypatch)
    monkeypatch.setenv("MODEL_API_URL", "https://legacy.example/v1")
    monkeypatch.setenv("MODEL_API_KEY", "legacy-key")
    monkeypatch.setenv("MODEL_NAME", "legacy-model")
    monkeypatch.setenv("MODEL_API_MODE", "chat_completions")

    settings = load_settings()

    assert settings.CHAT_API_URL == "https://legacy.example/v1"
    assert settings.CHAT_API_KEY == "legacy-key"
    assert settings.CHAT_MODEL == "legacy-model"
    assert settings.CHAT_API_MODE == "chat_completions"
