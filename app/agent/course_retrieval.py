from __future__ import annotations

import hashlib
import logging
import json
from functools import lru_cache
import re
import shutil
from pathlib import Path
import chromadb
from rank_bm25 import BM25Okapi

from app.agent.embeddings import EmbeddingError, embed_query, get_embedding_manifest
from app.runtime_paths import is_frozen, is_vercel, resource_path, user_data_path

logger = logging.getLogger(__name__)

# 每种 Embedding 模型使用独立的 Chroma 目录。
# local 保留原来的路径，兼容已经生成好的本地向量库；
# openrouter 使用 chroma_db_openrouter，避免两种向量空间混用。
CHROMA_COLLECTION_NAME = "course_chunks"


def _chroma_paths(provider: str) -> tuple[Path, Path]:
    suffix = "" if provider == "local" else f"_{provider}"
    resource = resource_path("data", "course", f"chroma_db{suffix}")
    writable = (
        user_data_path("course", f"chroma_db{suffix}")
        if is_frozen() or is_vercel()
        else resource
    )
    return resource, writable


# 保留这两个常量，兼容旧脚本或调试代码；实际检索会根据 provider 动态选择路径。
CHROMA_RESOURCE_PATH, CHROMA_PATH = _chroma_paths("local")
RRF_K = 60

# 英文/数字按词检索；中文按相邻二字切词，兼顾短词和连续中文句子。
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+", re.IGNORECASE)

# 进程内只保留当前课件语料对应的 BM25 索引。课件列表由 load_chunks() 缓存，
# 因此同一进程内检索时会复用同一个列表对象。
_BM25_CHUNKS: list[dict] | None = None
_BM25_INDEX: BM25Okapi | None = None


def clear_retrieval_caches() -> None:
    """清理模型或课件切换后不能继续复用的检索缓存。"""
    global _BM25_CHUNKS, _BM25_INDEX
    _BM25_CHUNKS = None
    _BM25_INDEX = None
    _load_vector_collection_cached.cache_clear()


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for segment in _TOKEN_RE.findall(text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", segment):
            if len(segment) == 1:
                tokens.append(segment)
            else:
                tokens.extend(segment[i : i + 2] for i in range(len(segment) - 1))
        else:
            tokens.append(segment)
    return tokens

def _get_bm25_index(chunks: list[dict]) -> BM25Okapi:
    """同一份课件块只建立一次 BM25 索引。"""
    global _BM25_CHUNKS, _BM25_INDEX

    if _BM25_CHUNKS is not chunks or _BM25_INDEX is None:
        corpus = [
            tokenize(f"{chunk.get('heading') or ''} {chunk.get('text') or ''}")
            for chunk in chunks
        ]
        _BM25_INDEX = BM25Okapi(corpus)
        _BM25_CHUNKS = chunks

    return _BM25_INDEX


def bm25_search(chunks: list[dict], query: str, top_k: int = 20) -> list[dict]:
    """使用 BM25 排序；候选集会在后续与向量结果做 RRF 融合。"""
    query_tokens = tokenize(query)
    if not query_tokens or not chunks:
        return []
    scores = _get_bm25_index(chunks).get_scores(query_tokens)
    ranked = sorted(enumerate(scores), key=lambda pair: pair[1], reverse=True)
    return [
        {**chunks[index], "bm25_score": float(score), "bm25_rank": rank}
        for rank, (index, score) in enumerate(ranked[:top_k], start=1)
        if score > 0
    ]

# 计算语料hash校验
def calculate_corpus_hash(chunks: list[dict]) -> str:
     """计算当前课件文本的哈希，用于判断 Chroma 中的数据是否过期。"""
     texts = [
        f"{chunk.get('heading') or ''}\n{chunk.get('text') or ''}"
        for chunk in chunks
    ]

     return hashlib.sha256(
        json.dumps(
            [
                (chunk["chunk_id"], text)
                for chunk, text in zip(chunks, texts)
            ],
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()

# 加载向量数据库
@lru_cache(maxsize=2)
def _load_vector_collection_cached(
    chunk_count: int,
    current_provider: str,
    current_model: str,
    current_corpus_hash: str,
):
    """按 provider、课件版本和模型配置加载并校验对应的 Chroma 集合。"""
    resource_path, chroma_path = _chroma_paths(current_provider)

    if (is_frozen() or is_vercel()) and not chroma_path.exists():
        if not resource_path.is_dir():
            raise FileNotFoundError(f"只读资源中找不到 Chroma 数据库：{resource_path}")
        chroma_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(resource_path, chroma_path)

    if not chroma_path.is_dir():
        raise FileNotFoundError(
            f"{current_provider} Embedding 的 Chroma 数据库不存在：{chroma_path}。"
            f"请先运行 python -m scripts.import_course_vectors --provider {current_provider}"
        )

    try:
        client = chromadb.PersistentClient(path=str(chroma_path))
        collection = client.get_collection(name=CHROMA_COLLECTION_NAME)
    except Exception as exc:
        raise FileNotFoundError(
            f"无法打开 {current_provider} 的 Chroma 集合 {CHROMA_COLLECTION_NAME}：{exc}"
        ) from exc

    stored_count = collection.count()
    if stored_count != chunk_count:
        raise ValueError(
            f"Chroma 记录数为 {stored_count}，"
            f"但当前课件块数量为 {chunk_count}。"
            "请重新导入课件向量。"
        )

    collection_metadata = collection.metadata or {}

    stored_provider = collection_metadata.get("embedding_provider")
    if stored_provider is not None and stored_provider != current_provider:
        raise ValueError(
            "Chroma 中的 Embedding 后端与当前配置不一致。"
            "请使用当前后端重新生成并导入向量。"
        )

    if collection_metadata.get("embedding_model") != current_model:
        raise ValueError(
            "Chroma 中的 Embedding 模型与当前配置不一致。"
            "请使用当前模型重新生成并导入向量。"
        )

    if collection_metadata.get("corpus_hash") != current_corpus_hash:
        raise ValueError(
            "Chroma 中的课件内容版本与当前 chunks.json 不一致。"
            "请重新生成并导入向量。"
        )

    return collection


def load_vector_collection(chunks: list[dict]):
    """根据课件版本复用已加载并校验过的 Chroma 集合。"""
    current_manifest = get_embedding_manifest()
    return _load_vector_collection_cached(
        len(chunks),
        current_manifest["embedding_provider"],
        current_manifest["embedding_model"],
        calculate_corpus_hash(chunks),
    )

# 向量检索
def get_vector_index_status(chunks: list[dict]) -> dict[str, object]:
    """检查当前 Embedding 配置是否可以使用现有 Chroma 索引。

    该函数只做本地配置/索引一致性检查，不主动调用远程 Embedding API，
    因此设置页刷新不会消耗 OpenRouter 额度。
    """
    try:
        current_manifest = get_embedding_manifest()
        current_corpus_hash = calculate_corpus_hash(chunks)
        collection = _load_vector_collection_cached(
            len(chunks),
            current_manifest["embedding_provider"],
            current_manifest["embedding_model"],
            current_corpus_hash,
        )
        return {
            "vector_enabled": True,
            "mode": "hybrid",
            "message": "BM25 + 向量检索已就绪。",
            "embedding_provider": current_manifest["embedding_provider"],
            "embedding_model": current_manifest["embedding_model"],
            "collection_count": collection.count(),
        }
    except Exception as exc:
        return {
            "vector_enabled": False,
            "mode": "bm25",
            "message": "当前无法使用向量检索，将自动退回 BM25 关键词检索。",
            "reason": str(exc),
        }


def vector_search(
    chunks: list[dict],
    query: str,
    top_k: int = 30,
) -> list[dict]:
    """使用 Chroma 查询向量相似的课件片段。"""
    if not chunks:
        return []

    collection = load_vector_collection(chunks)
    query_vector = embed_query(query.strip())

    chunk_by_id = {
        chunk["chunk_id"]: chunk
        for chunk in chunks
    }

    result = collection.query(
        query_embeddings=[query_vector],
        n_results=min(top_k, len(chunks)),
        include=["metadatas", "distances"],
    )

    ids = result.get("ids", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]

    vector_results: list[dict] = []

    for rank, (chunk_id, metadata, distance) in enumerate(
        zip(ids, metadatas, distances),
        start=1,
    ):
        chunk = chunk_by_id.get(chunk_id)
        if chunk is None:
            continue

        # Chroma 使用的是 cosine distance。
        # distance 越小，表示越相似。
        # 这里转成一个便于阅读的相似度分数。
        vector_score = 1.0 - float(distance)

        vector_results.append(
            {
                **chunk,
                "vector_score": vector_score,
                "vector_distance": float(distance),
                "vector_rank": rank,
            }
        )

    return vector_results

def hybrid_search(
    chunks: list[dict],
    query: str,
    top_k: int = 3,
    *,
    candidate_k: int = 30,
) -> list[dict]:
    """BM25 + dense vectors，优先 RRF；向量不可用时安全退回 BM25。"""
    if not isinstance(query, str) or not query.strip() or not chunks:
        return []

    bm25_results = bm25_search(chunks, query, top_k=min(candidate_k, len(chunks)))
    vector_results: list[dict] = []
    fallback_reason: str | None = None
    try:
        vector_results = vector_search(chunks, query, top_k=min(candidate_k, len(chunks)))
    except (EmbeddingError, FileNotFoundError, ValueError) as exc:
        fallback_reason = str(exc)
        logger.warning("向量检索不可用，退回 BM25：%s", exc)

    if not vector_results:
        notice = "当前使用 BM25 关键词检索；如需语义检索，请配置 Embedding 并重建向量索引。"
        if fallback_reason:
            notice = f"{notice} 原因：{fallback_reason}"
        results = []
        for rank, item in enumerate(bm25_results[:top_k], start=1):
            results.append({
                **item,
                "rrf_score": 1 / (RRF_K + rank),
                "retrieval_mode": "bm25",
                "retrieval_notice": notice,
            })
        return results

    merged: dict[str, dict] = {}
    for rank, item in enumerate(bm25_results, start=1):
        entry = merged.setdefault(item["chunk_id"], {**item, "bm25_rank": rank})
        entry["bm25_score"] = item["bm25_score"]
        entry["rrf_score"] = entry.get("rrf_score", 0.0) + 1 / (RRF_K + rank)
    for rank, item in enumerate(vector_results, start=1):
        entry = merged.setdefault(item["chunk_id"], {**item})
        entry["vector_score"] = item["vector_score"]
        entry["vector_rank"] = rank
        entry["rrf_score"] = entry.get("rrf_score", 0.0) + 1 / (RRF_K + rank)

    return [
        {
            **item,
            "retrieval_mode": "hybrid",
            "retrieval_notice": "当前使用 BM25 + 向量检索，并通过 RRF 融合排序。",
        }
        for item in sorted(merged.values(), key=lambda item: item["rrf_score"], reverse=True)[:top_k]
    ]
