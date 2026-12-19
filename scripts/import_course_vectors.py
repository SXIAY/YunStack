from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import chromadb

from app.agent.course_tools import load_chunks
from app.agent.embeddings import (
    configure_embedding,
    get_embedding_manifest,
    get_embedding_runtime_config,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COURSE_DIR = PROJECT_ROOT / "data" / "course"
COLLECTION_NAME = "course_chunks"
BATCH_SIZE = 64


def artifact_paths(provider: str) -> tuple[Path, Path]:
    """返回指定 Embedding 后端的向量 JSON 和 Chroma 目录。"""
    if provider == "local":
        return (
            COURSE_DIR / "chunk_embeddings.json",
            COURSE_DIR / "chroma_db",
        )
    if provider == "openrouter":
        return (
            COURSE_DIR / "chunk_embeddings_openrouter.json",
            COURSE_DIR / "chroma_db_openrouter",
        )
    raise SystemExit(f"不支持的 Embedding provider：{provider}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把指定 Embedding 后端生成的向量导入对应的 Chroma 数据库。"
    )
    parser.add_argument(
        "--provider",
        choices=("local", "openrouter"),
        help="本次导入使用的 Embedding 后端；不填写时沿用 EMBEDDING_PROVIDER。",
    )
    args = parser.parse_args()

    if args.provider:
        # 只切换 Embedding 运行时配置，不修改聊天模型配置或 .env 文件。
        configure_embedding(provider=args.provider)

    provider = get_embedding_runtime_config().provider
    vector_index_file, chroma_path = artifact_paths(provider)

    if not vector_index_file.is_file():
        raise SystemExit(
            f"向量索引不存在：{vector_index_file}\n"
            f"请先运行：python -m scripts.build_course_embeddings --provider {provider}"
        )

    index_data = json.loads(vector_index_file.read_text(encoding="utf-8"))
    chunks = load_chunks()
    vectors = index_data.get("vectors")
    if not isinstance(vectors, list):
        raise SystemExit("向量索引格式不正确，缺少 vectors 列表。")

    # 检查向量索引的模型、provider 是否与本次导入配置一致。
    current_manifest = get_embedding_manifest()
    for key, value in current_manifest.items():
        if index_data.get(key) != value:
            raise SystemExit(
                f"向量索引的 {key} 与当前配置不一致。"
                "请确认当前使用的是生成这批向量的 Embedding 模型。"
            )

    chunks_by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
    vectors_by_id = {
        item["chunk_id"]: item["embedding"]
        for item in vectors
        if isinstance(item, dict)
        and isinstance(item.get("chunk_id"), str)
        and isinstance(item.get("embedding"), list)
    }

    if len(chunks_by_id) != len(chunks):
        raise SystemExit("chunks.json 中存在重复 chunk_id。")
    if set(chunks_by_id) != set(vectors_by_id):
        raise SystemExit("chunks.json 与向量索引的 chunk_id 不一致。")

    chunk_ids = [chunk["chunk_id"] for chunk in chunks]
    texts = [f"{chunk.get('heading') or ''}\n{chunk['text']}" for chunk in chunks]
    corpus_hash = hashlib.sha256(
        json.dumps(list(zip(chunk_ids, texts)), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if index_data.get("corpus_hash") != corpus_hash:
        raise SystemExit("课件文本与向量索引不匹配。请先重新生成向量索引。")

    dimensions = {len(vectors_by_id[chunk_id]) for chunk_id in chunk_ids}
    if len(dimensions) != 1:
        raise SystemExit(f"向量维度不一致：{dimensions}")
    dimension = dimensions.pop()

    chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}},
        metadata={
            "embedding_provider": provider,
            "embedding_model": index_data["embedding_model"],
            "corpus_hash": corpus_hash,
        },
    )

    # 已有数据库只能接收同一 provider、同一模型、同一语料的向量。
    collection_metadata = collection.metadata or {}
    expected_metadata = {
        "embedding_provider": provider,
        "embedding_model": index_data["embedding_model"],
        "corpus_hash": corpus_hash,
    }
    for key, expected_value in expected_metadata.items():
        existing_value = collection_metadata.get(key)
        if existing_value is not None and existing_value != expected_value:
            raise SystemExit(
                f"Chroma 集合的 {key} 与当前向量索引不一致。"
                "为避免混用不同模型或不同课件的向量，已停止导入。"
            )

    # 兼容旧的本地 Chroma：如果旧集合缺少 provider 元数据，则补齐；
    # 不改变已经生成的本地向量。
    if any(collection_metadata.get(key) != value for key, value in expected_metadata.items()):
        collection.modify(metadata=expected_metadata)

    for start in range(0, len(chunk_ids), BATCH_SIZE):
        batch_ids = chunk_ids[start : start + BATCH_SIZE]
        batch_chunks = [chunks_by_id[chunk_id] for chunk_id in batch_ids]
        batch_texts = [texts[start + offset] for offset in range(len(batch_ids))]
        batch_vectors = [vectors_by_id[chunk_id] for chunk_id in batch_ids]

        if any(len(vector) != dimension for vector in batch_vectors):
            raise SystemExit("发现维度不正确的向量。")

        batch_metadatas = [
            {
                "source": chunk["source"],
                "heading": chunk.get("heading") or "",
            }
            for chunk in batch_chunks
        ]
        collection.upsert(
            ids=batch_ids,
            embeddings=batch_vectors,
            documents=batch_texts,
            metadatas=batch_metadatas,
        )
        print(f"[已写入] {min(start + BATCH_SIZE, len(chunk_ids))}/{len(chunk_ids)}")

    print()
    print(f"Embedding 后端：{provider}")
    print(f"向量维度：{dimension}")
    print(f"导入完成：{collection.count()} 条记录")
    print(f"Chroma 数据目录：{chroma_path}")
    print(f"集合名称：{COLLECTION_NAME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
