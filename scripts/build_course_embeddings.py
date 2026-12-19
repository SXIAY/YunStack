from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from app.agent.course_tools import load_chunks
from app.agent.embeddings import (
    EmbeddingError,
    configure_embedding,
    embed_documents,
    get_embedding_manifest,
    get_embedding_model_id,
    get_embedding_runtime_config,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COURSE_DIR = PROJECT_ROOT / "data" / "course"
BATCH_SIZE = 64


def artifact_paths(provider: str) -> tuple[Path, Path, Path]:
    """为不同 Embedding 后端返回互不覆盖的向量文件。"""
    if provider == "local":
        stem = "chunk_embeddings"
        failure_name = "embedding_failure.json"
    elif provider == "openrouter":
        stem = "chunk_embeddings_openrouter"
        failure_name = "embedding_failure_openrouter.json"
    else:
        raise SystemExit(f"不支持的 Embedding provider：{provider}")

    output = COURSE_DIR / f"{stem}.json"
    checkpoint = COURSE_DIR / f"{stem}.checkpoint.json"
    failure = COURSE_DIR / failure_name
    return output, checkpoint, failure


def write_json(path: Path, payload: dict) -> None:
    """先写临时文件，再替换，避免中断时留下半个 JSON。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_file = path.with_suffix(path.suffix + ".tmp")
    temp_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temp_file.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="按指定 Embedding 后端生成课程向量；local 和 openrouter 使用独立文件。"
    )
    parser.add_argument(
        "--provider",
        choices=("local", "openrouter"),
        help="本次构建使用的 Embedding 后端；不填写时沿用 EMBEDDING_PROVIDER。",
    )
    args = parser.parse_args()

    if args.provider:
        # 只切换 Embedding 运行时配置，不会修改聊天模型配置或 .env 文件。
        configure_embedding(provider=args.provider)

    runtime_config = get_embedding_runtime_config()
    provider = runtime_config.provider
    output_file, checkpoint_file, failure_file = artifact_paths(provider)

    print(f"Embedding 后端：{provider}", flush=True)
    print(f"Embedding 模型：{get_embedding_model_id()}", flush=True)
    print(f"向量文件：{output_file}", flush=True)

    chunks = load_chunks()
    if not chunks:
        raise SystemExit("chunks.json 中没有文本块。")
    chunk_ids = [chunk["chunk_id"] for chunk in chunks]
    if len(set(chunk_ids)) != len(chunk_ids):
        raise SystemExit("chunks.json 中存在重复 chunk_id，请先修复。")

    texts = [f"{chunk.get('heading') or ''}\n{chunk['text']}" for chunk in chunks]
    # 同编号正文被更新时，也不能复用旧向量。
    corpus_hash = hashlib.sha256(
        json.dumps(list(zip(chunk_ids, texts)), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    manifest = {
        **get_embedding_manifest(),
        "corpus_hash": corpus_hash,
        "chunk_count": len(chunks),
    }
    saved: dict[str, list[float]] = {}

    if checkpoint_file.is_file():
        checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
        if all(checkpoint.get(key) == value for key, value in manifest.items()):
            saved = {
                item["chunk_id"]: item["embedding"]
                for item in checkpoint["vectors"]
            }
            print(
                f"[断点续跑] 已保存 {len(saved)}/{len(chunks)} 个向量。",
                flush=True,
            )
        else:
            print("[重新构建] 文本、模型或接口配置已变化，不复用旧断点。", flush=True)

    def save_progress() -> None:
        write_json(
            checkpoint_file,
            {
                **manifest,
                "vectors": [
                    {"chunk_id": chunk_id, "embedding": saved[chunk_id]}
                    for chunk_id in chunk_ids
                    if chunk_id in saved
                ],
            },
        )

    def remember(indices: list[int], vectors: list[list[float]]) -> None:
        for index, vector in zip(indices, vectors):
            saved[chunk_ids[index]] = vector
        save_progress()
        print(f"[进度已保存] {len(saved)}/{len(chunks)}", flush=True)

    pending = [index for index, chunk_id in enumerate(chunk_ids) if chunk_id not in saved]
    total_batches = (len(pending) + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_number, offset in enumerate(range(0, len(pending), BATCH_SIZE), start=1):
        indices = pending[offset : offset + BATCH_SIZE]
        print(
            f"正在生成向量：剩余批次 {batch_number}/{total_batches}，"
            f"原始文本块 {indices[0] + 1}-{indices[-1] + 1}/{len(chunks)}",
            flush=True,
        )
        try:
            batch_vectors = embed_documents([texts[index] for index in indices])
        except EmbeddingError as exc:
            if not exc.is_safety_rejection:
                raise

            print(
                "[审核拒绝] 改为逐条检查原文，成功后逐条保存；不自动跳过失败片段。",
                flush=True,
            )
            for index in indices:
                chunk = chunks[index]
                print(
                    f"[逐条检查] 第 {index + 1} 块 | {chunk['chunk_id']} | {chunk['source']}",
                    flush=True,
                )
                try:
                    vector = embed_documents([texts[index]])[0]
                except EmbeddingError as single_error:
                    write_json(
                        failure_file,
                        {
                            **manifest,
                            "chunk_number": index + 1,
                            "chunk_id": chunk["chunk_id"],
                            "source": chunk["source"],
                            "heading": chunk.get("heading"),
                            "text": texts[index],
                            "status_code": single_error.status_code,
                            "error": str(single_error),
                            "is_safety_rejection": single_error.is_safety_rejection,
                        },
                    )
                    print(
                        f"[停止] 单条请求失败：{chunk['chunk_id']}；"
                        f"详细信息已写入 {failure_file}。已保存的向量会在下次复用。",
                        flush=True,
                    )
                    raise
                remember([index], [vector])
            print("[本批完成] 逐条请求成功，继续处理下一批。", flush=True)
        else:
            remember(indices, batch_vectors)

    # 只有全部文本块生成成功，才发布完整索引；失败时不覆盖已有完整索引。
    write_json(
        output_file,
        {
            **manifest,
            "vectors": [
                {"chunk_id": chunk_id, "embedding": saved[chunk_id]}
                for chunk_id in chunk_ids
            ],
        },
    )
    if failure_file.is_file():
        failure_file.unlink()
    print(f"完成：{len(saved)} 个向量已写入 {output_file}", flush=True)


if __name__ == "__main__":
    main()
