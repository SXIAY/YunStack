from __future__ import annotations

import argparse
from pathlib import Path

import chromadb

from app.agent.embeddings import configure_embedding, get_embedding_runtime_config, embed_query
from scripts.import_course_vectors import artifact_paths


def main() -> int:
    parser = argparse.ArgumentParser(description="检查指定 Embedding 后端的 Chroma 向量库。")
    parser.add_argument("--provider", choices=("local", "openrouter"))
    args = parser.parse_args()

    if args.provider:
        configure_embedding(provider=args.provider)
    provider = get_embedding_runtime_config().provider
    _, chroma_path = artifact_paths(provider)

    if not chroma_path.is_dir():
        raise SystemExit(
            f"Chroma 数据库不存在：{chroma_path}\n"
            f"请先运行：python -m scripts.build_course_embeddings --provider {provider}\n"
            f"再运行：python -m scripts.import_course_vectors --provider {provider}"
        )

    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_collection("course_chunks")

    print(f"Embedding 后端：{provider}")
    print("Chroma 路径：", chroma_path)
    print("记录数量：", collection.count())
    print("集合元数据：", collection.metadata)

    query = "RPM 如何查询已经安装的软件包？"
    query_vector = embed_query(query)
    result = collection.query(
        query_embeddings=[query_vector],
        n_results=3,
        include=["documents", "metadatas", "distances"],
    )

    print("\n查询：", query)
    for rank, (chunk_id, metadata, distance) in enumerate(
        zip(
            result["ids"][0],
            result["metadatas"][0],
            result["distances"][0],
        ),
        start=1,
    ):
        print(f"\n第 {rank} 名")
        print("chunk_id：", chunk_id)
        print("source：", metadata.get("source"))
        print("heading：", metadata.get("heading"))
        print("distance：", distance)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
