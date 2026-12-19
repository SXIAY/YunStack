"""一键构建课程知识库的基础文本数据。"""

from pathlib import Path
import sys
from time import perf_counter

# 允许直接执行：python scripts\build_course_data.py
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.chunk_course_text import main as chunk_course_text
from scripts.inventory_courses import main as inventory_courses
from scripts.prepare_course_text import main as prepare_course_text


def run_step(name: str, action) -> None:
    """执行一个处理步骤，并打印统一的阶段日志。"""
    print("\n" + "=" * 60)
    print(f"[开始] {name}")
    print("=" * 60)

    started_at = perf_counter()

    try:
        action()
    except SystemExit as error:
        elapsed = perf_counter() - started_at
        print(f"[失败] {name}，耗时 {elapsed:.2f} 秒")
        raise RuntimeError(str(error)) from error
    except Exception:
        elapsed = perf_counter() - started_at
        print(f"[失败] {name}，耗时 {elapsed:.2f} 秒")
        raise

    elapsed = perf_counter() - started_at
    print(f"[完成] {name}，耗时 {elapsed:.2f} 秒")


def main() -> None:
    """按固定顺序完成课程资料清单、解析和切块。"""
    total_started_at = perf_counter()

    print("课程资料处理流程启动")
    print("执行顺序：文件清单 -> 统一文本 -> 文本切块")

    steps = [
        ("生成课程文件清单", inventory_courses),
        ("解析并统一课程文档", prepare_course_text),
        ("生成课程文本块", chunk_course_text),
    ]

    try:
        for name, action in steps:
            run_step(name, action)
    except Exception as error:
        total_elapsed = perf_counter() - total_started_at
        print("\n" + "=" * 60)
        print(f"[流程终止] {error}")
        print(f"总耗时：{total_elapsed:.2f} 秒")
        print("=" * 60)
        raise SystemExit(1) from error

    total_elapsed = perf_counter() - total_started_at
    print("\n" + "=" * 60)
    print("[全部完成] 课程资料处理成功")
    print(f"总耗时：{total_elapsed:.2f} 秒")
    print("=" * 60)


if __name__ == "__main__":
    main()


# 1. inventory_courses.py
#    ↓
#    扫描 raw 目录，生成课程文件清单

# 2. prepare_course_text.py
#    ↓
#    MD / TXT / DOCX / PDF → 统一 Markdown

# 3. chunk_course_text.py
#    ↓
#    Markdown → chunks.json