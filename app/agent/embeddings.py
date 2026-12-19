from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib
import re
from typing import Literal, Sequence

from openai import OpenAI

from app.config import settings
from app.runtime_paths import executable_root


class EmbeddingError(RuntimeError):
    """保留向量服务的错误信息，供构建脚本区分审核拒绝和其他失败。"""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code

    @property
    def is_safety_rejection(self) -> bool:
        return (
            self.status_code == 422
            and "content safety screening" in str(self).lower()
        )


EmbeddingProvider = Literal["openrouter", "local"]


@dataclass(frozen=True)
class EmbeddingRuntimeConfig:
    """Embedding 运行时配置，与聊天模型配置完全分离。"""

    provider: EmbeddingProvider
    openrouter_url: str
    openrouter_api_key: str
    openrouter_model: str
    local_model_path: str
    local_device: str
    local_batch_size: int


def _setting_first(*names: str, default: object = "") -> object:
    """读取配置对象中第一个非空值，兼容新旧 Settings/测试替身。"""
    for name in names:
        value = getattr(settings, name, None)
        if value is not None and (not isinstance(value, str) or value.strip()):
            return value.strip() if isinstance(value, str) else value
    return default


def _config_from_settings() -> EmbeddingRuntimeConfig:
    """读取配置层已经按环境选好的 Embedding 配置。

    优先使用运行时别名（EMBEDDING_*），它代表当前环境；同时保留
    LOCAL_/VERCEL_ 字段回退，方便单元测试和外部宿主直接构造配置对象。
    """
    return EmbeddingRuntimeConfig(
        provider=str(_setting_first(
            "EMBEDDING_PROVIDER",
            "LOCAL_EMBEDDING_PROVIDER",
            "VERCEL_EMBEDDING_PROVIDER",
            default="local",
        )).lower(),
        openrouter_url=str(_setting_first(
            "EMBEDDING_OPENROUTER_URL",
            "LOCAL_EMBEDDING_API_URL",
            "VERCEL_EMBEDDING_API_URL",
            default="https://openrouter.ai/api/v1",
        )).rstrip("/"),
        openrouter_api_key=str(_setting_first(
            "EMBEDDING_OPENROUTER_API_KEY",
            "LOCAL_EMBEDDING_API_KEY",
            "VERCEL_EMBEDDING_API_KEY",
            default="",
        )),
        openrouter_model=str(_setting_first(
            "EMBEDDING_OPENROUTER_MODEL",
            "LOCAL_EMBEDDING_MODEL",
            "VERCEL_EMBEDDING_MODEL",
            default="",
        )),
        local_model_path=str(_setting_first("LOCAL_EMBEDDING_MODEL_PATH", default="")),
        local_device=str(_setting_first("LOCAL_EMBEDDING_DEVICE", default="auto")),
        local_batch_size=int(_setting_first("LOCAL_EMBEDDING_BATCH_SIZE", default=16)),
    )


_embedding_runtime_config = _config_from_settings()
_startup_embedding_config = _embedding_runtime_config
_runtime_config_explicitly_set = False


def get_embedding_runtime_config() -> EmbeddingRuntimeConfig:
    """返回当前进程正在使用的 Embedding 配置。

    正常运行时优先使用运行时切换结果；如果测试或宿主程序替换了 settings，
    且本进程尚未调用 configure_embedding，则同步新的默认配置。
    """
    global _embedding_runtime_config
    settings_config = _config_from_settings()
    if not _runtime_config_explicitly_set and settings_config != _embedding_runtime_config:
        _embedding_runtime_config = settings_config
    return _embedding_runtime_config


def configure_embedding(
    *,
    provider: str,
    openrouter_url: str | None = None,
    openrouter_api_key: str | None = None,
    openrouter_model: str | None = None,
    local_model_path: str | None = None,
    local_device: str | None = None,
    local_batch_size: int | None = None,
) -> EmbeddingRuntimeConfig:
    """切换当前进程的 Embedding 配置，不修改聊天模型配置或 .env 文件。"""
    normalized_provider = provider.strip().lower()
    if normalized_provider not in {"openrouter", "local"}:
        raise ValueError("provider 只能是 openrouter 或 local。")

    previous = get_embedding_runtime_config()
    batch_size = previous.local_batch_size if local_batch_size is None else int(local_batch_size)
    if batch_size <= 0:
        raise ValueError("local_batch_size 必须是正整数。")

    global _embedding_runtime_config, _runtime_config_explicitly_set
    _runtime_config_explicitly_set = True
    _embedding_runtime_config = EmbeddingRuntimeConfig(
        provider=normalized_provider,  # type: ignore[arg-type]
        openrouter_url=(previous.openrouter_url if openrouter_url is None else openrouter_url.strip().rstrip("/")),
        openrouter_api_key=(previous.openrouter_api_key if openrouter_api_key is None else openrouter_api_key.strip()),
        openrouter_model=(previous.openrouter_model if openrouter_model is None else openrouter_model.strip()),
        local_model_path=(previous.local_model_path if local_model_path is None else local_model_path.strip()),
        local_device=(previous.local_device if local_device is None else local_device.strip() or "auto"),
        local_batch_size=batch_size,
    )

    # 切换模型后，不能继续复用旧模型对象或旧 Chroma 校验结果。
    _load_local_model.cache_clear()
    _local_model_content_id.cache_clear()
    try:
        from app.agent.course_retrieval import clear_retrieval_caches

        clear_retrieval_caches()
    except ImportError:
        pass
    return _embedding_runtime_config


def _embedding_env_prefix() -> str:
    """返回当前运行环境对应的 Embedding 变量前缀。"""
    return "VERCEL" if getattr(settings, "environment", "local") == "vercel" else "LOCAL"


def _local_model_path() -> Path:
    raw_path = get_embedding_runtime_config().local_model_path
    if not raw_path:
        raise EmbeddingError("缺少 LOCAL_EMBEDDING_MODEL_PATH 配置。")
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = executable_root() / path
    path = path.resolve()
    if not path.is_dir():
        raise EmbeddingError(f"本地 Embedding 模型目录不存在：{path}")
    return path


def _local_weight_file(model_path: Path) -> Path | None:
    for filename in ("model.safetensors", "pytorch_model.bin"):
        candidate = model_path / filename
        if candidate.is_file():
            return candidate
    return None


@lru_cache(maxsize=8)
def _local_model_content_id(
    files: tuple[tuple[str, str, int, int], ...],
) -> str:
    """缓存模型内容指纹；路径/大小/时间仅用于缓存失效，不写入模型 ID。"""
    digest = hashlib.sha256()
    for relative_name, absolute_path, _, _ in files:
        digest.update(relative_name.encode("utf-8"))
        digest.update(b"\0")
        with Path(absolute_path).open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        digest.update(b"\0")
    return f"local:sha256:{digest.hexdigest()}"


def get_embedding_model_id() -> str:
    """根据本地模型内容识别模型，移动/重命名文件夹不影响标识。"""
    if get_embedding_runtime_config().provider == "openrouter":
        return get_embedding_runtime_config().openrouter_model

    model_path = _local_model_path()
    weight_file = _local_weight_file(model_path)
    if weight_file is None:
        raise EmbeddingError(
            f"本地 Embedding 模型目录中找不到支持的权重文件：{model_path}"
        )

    # 权重、分词器及各模块配置都参与指纹，防止等大小的不同权重被当作同一模型。
    # 排除 README 等与推理无关的文件；外层目录名称和文件时间不参与哈希。
    model_files = {
        path for path in model_path.rglob("*")
        if path.is_file() and path.suffix in {".json", ".txt", ".model"}
    }
    model_files.add(weight_file)
    files = []
    for path in sorted(model_files, key=lambda p: p.relative_to(model_path).as_posix()):
        stat = path.stat()
        files.append((
            path.relative_to(model_path).as_posix(),
            str(path),
            stat.st_size,
            stat.st_mtime_ns,
        ))
    # 同一进程中，未修改的模型只读一次；之后的查询复用已缓存的内容指纹。
    return _local_model_content_id(tuple(files))


def get_embedding_manifest() -> dict[str, str]:
    """生成构建和查询共用的后端清单，防止不同模型生成的向量混用。"""
    manifest = {
        "embedding_provider": get_embedding_runtime_config().provider,
        "embedding_model": get_embedding_model_id(),
        "api_base_url": (
            get_embedding_runtime_config().openrouter_url
            if get_embedding_runtime_config().provider == "openrouter"
            else "local://sentence-transformers"
        ),
    }
    # 仅 OpenRouter 输入做 <img> 转义；本地推理不改变原始输入。
    if get_embedding_runtime_config().provider == "openrouter":
        manifest["embedding_input_normalization"] = "escape-img-html-v1"
    return manifest


@lru_cache(maxsize=1)
def _load_local_model(model_path: str, device: str):
    """进程内只加载一次本地模型，避免逐批请求时反复占内存。"""
    try:
        from sentence_transformers import SentenceTransformer
    except ModuleNotFoundError as exc:
        raise EmbeddingError(
            "缺少本地 Embedding 依赖，请先运行 pip install -r requirements。"
        ) from exc

    try:
        return SentenceTransformer(
            model_path,
            device=None if device in {"", "auto"} else device,
            local_files_only=True,
        )
    except Exception as exc:
        raise EmbeddingError(f"加载本地 Embedding 模型失败：{exc}") from exc


def _embed_local(
    texts: list[str],
    *,
    prompt_name: str | None,
) -> list[list[float]]:
    model_path = str(_local_model_path())
    model = _load_local_model(model_path, get_embedding_runtime_config().local_device)

    encode_kwargs = {
        "batch_size": get_embedding_runtime_config().local_batch_size,
        "normalize_embeddings": True,
        "show_progress_bar": False,
        "convert_to_numpy": True,
    }
    # Qwen3 模型自带 query 提示词；普通模型没有该提示词时按原文本编码。
    prompts = getattr(model, "prompts", {}) or {}
    if prompt_name and prompt_name in prompts:
        encode_kwargs["prompt_name"] = prompt_name

    try:
        vectors = model.encode(texts, **encode_kwargs)
    except Exception as exc:
        raise EmbeddingError(f"本地 Embedding 推理失败：{exc}") from exc

    result = vectors.tolist() if hasattr(vectors, "tolist") else list(vectors)
    if len(result) != len(texts) or any(not vector for vector in result):
        raise EmbeddingError("本地 Embedding 返回的向量数量或内容不正确。")
    return result


def _normalize_embedding_text(text: str) -> str:
    """转义 Embedding 服务会拒绝的原始 <img> 标签；不修改存储的课件原文。"""
    return re.sub(
        r"</?img\b[^>]*>",
        lambda match: match.group(0).replace("<", "&lt;").replace(">", "&gt;"),
        text,
        flags=re.IGNORECASE,
    )


def _embed_openrouter(texts: list[str]) -> list[list[float]]:
    runtime_config = get_embedding_runtime_config()
    model = runtime_config.openrouter_model
    if not runtime_config.openrouter_api_key:
        raise EmbeddingError(f"缺少 {_embedding_env_prefix()}_EMBEDDING_API_KEY 配置。")
    if not runtime_config.openrouter_url:
        raise EmbeddingError(f"缺少 {_embedding_env_prefix()}_EMBEDDING_API_URL 配置。")
    if not model:
        raise EmbeddingError(f"缺少 {_embedding_env_prefix()}_EMBEDDING_MODEL 配置。")
    normalized_texts = [_normalize_embedding_text(text) for text in texts]

    try:
        with OpenAI(
            api_key=runtime_config.openrouter_api_key,
            base_url=runtime_config.openrouter_url,
            default_headers={
                "HTTP-Referer": "http://localhost:8000",
                "X-Title": "YunStackAgent",
            },
        ) as client:
            response = client.embeddings.create(model=model, input=normalized_texts)

        ordered = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in ordered] != list(range(len(texts))):
            raise ValueError("向量响应数量或索引与输入文本不一致")
        vectors = [item.embedding for item in ordered]
        if any(not vector for vector in vectors):
            raise ValueError("向量服务返回了空向量")
        return vectors
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        raise EmbeddingError(
            f"向量生成失败，HTTP状态码：{status_code}；原始错误：{exc}",
            status_code=status_code,
        ) from exc


def embed_texts(
    texts: Sequence[str],
    *,
    prompt_name: str | None = None,
) -> list[list[float]]:
    """按当前配置生成文本向量；本地模型只从指定目录加载。"""
    text_list = list(texts)
    if not text_list:
        return []

    if get_embedding_runtime_config().provider == "local":
        return _embed_local(text_list, prompt_name=prompt_name)
    return _embed_openrouter(text_list)


def embed_documents(texts: Sequence[str]) -> list[list[float]]:
    """建立索引时使用，文档侧不添加查询指令。"""
    return embed_texts(texts)


def embed_query(query: str) -> list[float]:
    """检索时使用，Qwen3 等模型会应用自带的 query 指令。"""
    vectors = embed_texts([query], prompt_name="query")
    if len(vectors) != 1:
        raise EmbeddingError("查询向量返回数量不正确。")
    return vectors[0]
