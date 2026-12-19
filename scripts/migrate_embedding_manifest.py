"""将本地课程索引的模型标识迁移到与文件夹位置无关的内容指纹。

先关闭 YunStack 桌面程序，再运行：
    python -m scripts.migrate_embedding_manifest --apply
不带 --apply 时只预览，不会写文件。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import chromadb

from app.agent.embeddings import get_embedding_model_id
from app.config import settings
from app.runtime_paths import project_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="实际更新元数据（请先关闭桌面程序）"
    )
    args = parser.parse_args()

    if settings.EMBEDDING_PROVIDER != "local":
        raise SystemExit("当前 Embedding 不是 local；为避免误迁移，已停止。")

    root = project_root()
    new_model_id = get_embedding_model_id()
    json_paths = [
        root / "data/course/chunk_embeddings.json",
        root / "data/course/chunk_embeddings.checkpoint.json",
    ]
    chroma_paths = [
        root / "data/course/chroma_db",
        root / "dist/YunStackDesktop/_internal/data/course/chroma_db",
        root / "dist/YunStackDesktop/data/course/chroma_db",
    ]

    print(f"新的本地模型标识：{new_model_id}")
    print("此操作只改清单/Chroma 集合元数据，不重算或改写向量。")
    print("请确保 YunStackDesktop.exe 已退出后再加 --apply。\n")

    for path in json_paths:
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        old_id = payload.get("embedding_model")
        print(f"JSON {path}: {old_id} -> {new_model_id}")
        if args.apply and old_id != new_model_id:
            payload["embedding_model"] = new_model_id
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    for path in chroma_paths:
        if not path.is_dir():
            continue
        client = chromadb.PersistentClient(path=str(path))
        try:
            collection = client.get_collection("course_chunks")
        except Exception as exc:
            print(f"跳过 {path}：找不到 course_chunks（{exc}）")
            continue
        metadata = dict(collection.metadata or {})
        old_id = metadata.get("embedding_model")
        print(f"Chroma {path}: {old_id} -> {new_model_id}")
        if args.apply and old_id != new_model_id:
            metadata["embedding_model"] = new_model_id
            collection.modify(metadata=metadata)

    if not args.apply:
        print("\n预览结束，未写入任何内容。确认路径后加 --apply 执行迁移。")
    else:
        print("\n迁移完成。移动到其他文件夹后，模型路径仍应设为相对路径 embed_model。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
