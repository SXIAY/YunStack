from __future__ import annotations

import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CHUNKS_FILE = PROJECT_ROOT / "data" / "course" / "chunks.json"
REPORT_FILE = PROJECT_ROOT / "data" / "course" / "chunk_audit_report.json"

# 先用来观察问题，不代表最终切块标准。
LONG_THRESHOLD = 1500
SHORT_THRESHOLD = 120


def normalize_text(text: str) -> str:
    """把空白差异消除，用于发现正文完全重复的 chunk。"""
    return " ".join(text.split())


def percentile(values: list[int], ratio: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * ratio))
    return ordered[index]


def main() -> None:
    if not CHUNKS_FILE.is_file():
        raise SystemExit(f"找不到 chunks 文件：{CHUNKS_FILE}")

    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    if not isinstance(chunks, list):
        raise SystemExit("chunks.json 顶层必须是列表。")

    lengths: list[int] = []
    source_counter: Counter[str] = Counter()
    no_heading: list[dict] = []
    short_chunks: list[dict] = []
    long_chunks: list[dict] = []
    duplicate_groups: defaultdict[str, list[dict]] = defaultdict(list)

    for chunk in chunks:
        text = str(chunk.get("text") or "")
        length = len(text)
        lengths.append(length)
        source_counter[str(chunk.get("source") or "")] += 1

        item = {
            "chunk_id": chunk.get("chunk_id"),
            "source": chunk.get("source"),
            "heading": chunk.get("heading"),
            "chars": length,
            "preview": " ".join(text.split())[:160],
        }

        if not chunk.get("heading"):
            no_heading.append(item)
        if length < SHORT_THRESHOLD:
            short_chunks.append(item)
        if length > LONG_THRESHOLD:
            long_chunks.append(item)

        normalized = normalize_text(text)
        if normalized:
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            duplicate_groups[digest].append(item)

    duplicate_groups_list = [
        group for group in duplicate_groups.values() if len(group) > 1
    ]

    report = {
        "chunk_count": len(chunks),
        "source_count": len(source_counter),
        "length": {
            "min": min(lengths) if lengths else 0,
            "max": max(lengths) if lengths else 0,
            "average": round(statistics.mean(lengths), 1) if lengths else 0,
            "median": statistics.median(lengths) if lengths else 0,
            "p90": percentile(lengths, 0.9),
            "short_threshold": SHORT_THRESHOLD,
            "long_threshold": LONG_THRESHOLD,
            "short_count": len(short_chunks),
            "long_count": len(long_chunks),
        },
        "sources": [
            {"source": source, "chunk_count": count}
            for source, count in source_counter.most_common()
        ],
        "no_heading_count": len(no_heading),
        "no_heading_chunks": no_heading,
        "short_chunks": sorted(short_chunks, key=lambda item: item["chars"]),
        "long_chunks": sorted(
            long_chunks,
            key=lambda item: item["chars"],
            reverse=True,
        ),
        "duplicate_group_count": len(duplicate_groups_list),
        "duplicate_groups": duplicate_groups_list,
    }

    REPORT_FILE.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("========== Chunk 审计结果 ==========")
    print(f"总 chunks：{report['chunk_count']}")
    print(f"来源数量：{report['source_count']}")
    print(
        "正文长度："
        f"最短 {report['length']['min']}，"
        f"最长 {report['length']['max']}，"
        f"平均 {report['length']['average']}，"
        f"中位数 {report['length']['median']}，"
        f"P90 {report['length']['p90']}"
    )
    print(
        f"短 chunk（<{SHORT_THRESHOLD} 字符）：{len(short_chunks)}；"
        f"长 chunk（>{LONG_THRESHOLD} 字符）：{len(long_chunks)}"
    )
    print(f"无标题 chunk：{len(no_heading)}")
    print(f"疑似完全重复正文分组：{len(duplicate_groups_list)}")

    print("\n---------- 最长的 10 个 chunk ----------")
    for item in report["long_chunks"][:10]:
        print(
            f"{item['chars']:>5} 字符 | {item['chunk_id']} | "
            f"{item['heading'] or '无标题'}"
        )

    print("\n---------- 最短的 10 个 chunk ----------")
    for item in report["short_chunks"][:10]:
        print(
            f"{item['chars']:>5} 字符 | {item['chunk_id']} | "
            f"{item['heading'] or '无标题'}"
        )

    print("\n---------- 疑似重复正文 ----------")
    for group in duplicate_groups_list[:10]:
        ids = ", ".join(item["chunk_id"] for item in group[:6])
        suffix = " ..." if len(group) > 6 else ""
        print(f"{len(group)} 个：{ids}{suffix}")

    print(f"\n完整报告已保存：{REPORT_FILE}")


if __name__ == "__main__":
    main()
