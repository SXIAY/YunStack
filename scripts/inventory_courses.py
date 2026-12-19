import json
from collections import Counter #统计可迭代对象出现的元素次数
from pathlib import Path
from datetime import datetime,timezone


# 读取数据所在目录
RAW_DIR = Path("data/course/raw")
OUTPUT_DIR = Path("data/course/inventory.json")

# 可支持的文件表单
SUPPORTED_EXTENSIONS = [".md", ".txt", ".docx", ".pdf"]

# 格式化文件大小
def format_size(size: int) -> str:
     size = float(size)
     units = ["B", "KB", "MB", "GB", "TB"]
     for unit in units:
         if size < 1024:
             return f"{size:.1f} {unit}"
         size /= 1024
     return f"{size:.1f} {unit}"

def main():
    if not RAW_DIR.exists():
        raise RuntimeError(f"目录 {RAW_DIR} 不存在")
    # rglob("*") 连章节子目录也会找；is_file() 让我们只登记文件，不登记文件夹。
    # sorted() 让清单按路径排列，方便对照原目录检查。
    files = sorted(path for path in RAW_DIR.rglob("*") if path.is_file())
    
    records = []           # 所有文件的详细记录
    extension_counts = Counter()  # 按后缀计数，例如 {".pptx": 2}
    unsupported_files = []  # 后缀不在处理名单里的文件路径
    empty_files = []        # 大小恰好是 0 字节的文件路径
    paths_by_stem = {}      # 按不带后缀的文件名分组，例如 "课件" → [路径1, 路径2]

    for path in files:
        # 去掉资料目录前缀，但保留章节，如 “第02章/课件.PPTX”。
        # as_posix() 让 JSON 里的目录分隔符统一显示为 /。
        relative_path = path.relative_to(RAW_DIR).as_posix()
        suffix = path.suffix.lower()      # .PPTX 和 .pptx 算同一种格式
        size_bytes = path.stat().st_size  # 向系统查文件大小，不读取正文
        supported = suffix in SUPPORTED_EXTENSIONS

        # 没有后缀时，suffix 是空字符串，归到“无扩展名”这一类。
        extension_counts[suffix or "(无扩展名)"] += 1

        records.append({
            "relative_path": relative_path,
            "extension": suffix,
            "size_bytes": size_bytes,
            "size_readable": format_size(size_bytes),
            "supported": supported,
        })

        # 两项独立检查：文件可以同时“不支持”且“为空”。
        if not supported:
            unsupported_files.append(relative_path)
        if size_bytes == 0:
            empty_files.append(relative_path)

        if supported:
            # 课件.pptx 和 课件.docx 的 stem 都是“课件”。
            # 第一次遇到“课件”就创建一个空名单，再把路径加进去。
            stem = path.stem
            if stem not in paths_by_stem:
                paths_by_stem[stem] = []
            paths_by_stem[stem].append(relative_path)

    # 一组有两条或更多路径才算同名。跨章节也会被列出；
    # 这只是提醒，不代表内容相同，也不会改名或删除文件。
    duplicate_stems = {
        stem: paths
        for stem, paths in paths_by_stem.items()
        if len(paths) > 1
    }

    summary = {
        "file_count": len(records),
        "supported_count": len(records) - len(unsupported_files),
        "unsupported_count": len(unsupported_files),
        "empty_count": len(empty_files),
        "by_extension": dict(extension_counts),
    }

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_directory": RAW_DIR.as_posix(),
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        "summary": summary,
        "duplicate_stems": duplicate_stems,
        "unsupported_files": unsupported_files,
        "empty_files": empty_files,
        "files": records,
    }

    # ensure_ascii=False 让中文文件名直接显示；indent=2 让清单分行缩进。
    # 再次运行只会更新 inventory.json，不会改动原始资料。
    OUTPUT_DIR.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"文件总数：{summary['file_count']}")
    print(f"支持格式：{summary['supported_count']}")
    print(f"不支持格式：{summary['unsupported_count']}")
    print(f"空文件：{summary['empty_count']}")
    print(f"同名文件：{len(duplicate_stems)} 组")
    print(f"完整清单：{OUTPUT_DIR.resolve()}")

if __name__ == "__main__":
    main()

