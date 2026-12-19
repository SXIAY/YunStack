# 切分文档数据保存为文本块
import json
import re
from pathlib import Path

# 确定输入和输出
# 输入：上一步另存的 Markdown 副本，例如「虚拟化.txt.md」。
PROCESSED_DIR = Path("data/course/processed")
# 输出：切分后的文本块清单。
OUTPUT_DIR = Path("data/course/chunks.json")
SUPPORTED_SOURCE_FORMATS = {".md", ".txt", ".docx", ".pdf"}

# 一个标题下的正文超过这个长度时，再按自然段拆分。
# 先控制长块，不做 overlap；这样方便单独评估切块规则的影响。
MAX_CHUNK_CHARS = 1200

# 标题行：行首允许有 0～3 个空格，接着是 1～6 个 #，再接空格或 Tab。
# 括号里的部分用来取出标题文字，例如「## 虚拟化」取出「虚拟化」。
HEADING_PATTERN = re.compile(r"^ {0,3}#{1,6}[ \t]+(\S.*)")

# 代码块标记：行首出现至少 3 个反引号或波浪号。
# 两对括号分别取出「标记本身」和「标记后面的文字」。
# 例如代码块起始行后面可能写着 powershell，表示代码语言。
FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)")

def split_oversized_unit(unit: str, max_chars: int) -> list[str]:
    """把单个超长段落/代码块按行拆分，避免代码围栏丢失。"""
    lines = unit.splitlines()
    if len(unit) <= max_chars:
        return [unit]

    # 超长代码块拆开时，每一块都补齐围栏，避免生成未闭合的 Markdown。
    opening_match = FENCE_PATTERN.match(lines[0]) if lines else None
    if opening_match and len(lines) >= 2:
        marker, tail = opening_match.groups()
        opening = lines[0]
        closing = marker
        content_lines = lines[1:]
        if content_lines and FENCE_PATTERN.match(content_lines[-1]):
            content_lines = content_lines[:-1]

        budget = max(1, max_chars - len(opening) - len(closing) - 2)
        parts = []
        current_lines = []
        current_length = 0

        for line in content_lines:
            extra = len(line) + (1 if current_lines else 0)
            if current_lines and current_length + extra > budget:
                parts.append("\n".join([opening, *current_lines, closing]))
                current_lines = []
                current_length = 0
                extra = len(line)
            current_lines.append(line)
            current_length += extra

        if current_lines or not parts:
            parts.append("\n".join([opening, *current_lines, closing]))
        return parts

    # 普通段落尽量在行边界拆分；若来源本身是一条超长行，则保留整行。
    parts = []
    current_lines = []
    current_length = 0
    for line in lines:
        extra = len(line) + (1 if current_lines else 0)
        if current_lines and current_length + extra > max_chars:
            parts.append("\n".join(current_lines))
            current_lines = []
            current_length = 0
            extra = len(line)
        current_lines.append(line)
        current_length += extra
    if current_lines:
        parts.append("\n".join(current_lines))
    return parts


def split_long_body(body: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """把过长正文按自然段合并成多个 chunk，代码块在超长时按行拆分。"""
    lines = body.splitlines()
    units: list[str] = []
    current: list[str] = []
    open_fence = ""

    def flush() -> None:
        if current:
            unit = "\n".join(current).strip()
            if unit:
                units.append(unit)
            current.clear()

    for line in lines:
        fence_match = FENCE_PATTERN.match(line)
        current.append(line)

        if fence_match:
            marker, tail = fence_match.groups()
            if not open_fence:
                open_fence = marker
            elif marker.startswith(open_fence) and not tail.strip():
                open_fence = ""
            continue

        # 只在普通正文的空行处切出一个自然段；代码块内部的空行不切。
        if not open_fence and not line.strip():
            flush()

    flush()

    chunks: list[str] = []
    current_chunk = ""

    for unit in units:
        for part in split_oversized_unit(unit, max_chars):
            candidate = f"{current_chunk}\n\n{part}" if current_chunk else part
            if current_chunk and len(candidate) > max_chars:
                chunks.append(current_chunk.strip())
                current_chunk = part
            else:
                current_chunk = candidate

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def split_text(text: str):
    """先按标题切分，再把过长标题正文按自然段拆分。"""
    lines = text.splitlines()
    headings = {}
    blank_lines = []
    open_fence = ""

    # 第一遍找标题和空行。代码块里的 # 和空行不参与切分。
    for index, line in enumerate(lines):
        fence_match = FENCE_PATTERN.match(line)
        if fence_match:
            marker, tail = fence_match.groups()
            if not open_fence:
                open_fence = marker
            elif marker.startswith(open_fence) and not tail.strip():
                open_fence = ""
            continue

        if open_fence:
            continue

        heading_match = HEADING_PATTERN.match(line)
        if heading_match:
            headings[index] = heading_match.group(1).strip()
        elif not line.strip():
            blank_lines.append(index)

    # 有 Markdown 标题时按标题切；没有标题时才按空行切。
    boundaries = list(headings) if headings else blank_lines
    sections = []
    start = 0
    title = None

    for end in [*boundaries, len(lines)]:
        body = "\n".join(lines[start:end]).strip("\n")
        if body.strip():
            sections.append((title, body))

        title = headings.get(end)
        start = end + 1

    # 第二阶段只拆过长正文；普通 chunk 保持原样，减少行为变化。
    chunks = []
    for title, body in sections:
        for part in split_long_body(body):
            chunks.append((title, part))

    return chunks


def main() -> None:
    if not PROCESSED_DIR.is_dir():
        raise SystemExit("找不到处理后的资料目录，请先运行上一步的正文处理脚本。")

    # records 是最后要写入 JSON 的总清单，里面每一条都是一个文本块。
    records = []

    # rglob 会连章节子目录一起找；sorted 让文件处理顺序固定。
    for path in sorted(PROCESSED_DIR.rglob("*.md")):
        if not path.is_file():
            continue

        # 先去掉处理目录的前缀，保留章节；再去掉最后一个 .md。
        # 例如「第02章/虚拟化.txt.md」会还原成「第02章/虚拟化.txt」。
        original_path = path.relative_to(PROCESSED_DIR).with_suffix("")
        if original_path.suffix.lower() not in SUPPORTED_SOURCE_FORMATS:
            # 只接收上一轮统一转换生成的受支持资料副本。
            continue

        # 统一用 / 记录路径，方便后面展示「这段内容来自哪份资料」。
        source = original_path.as_posix()
        text = path.read_text(encoding="utf-8")

        # 每份资料的文本块从 1 开始编号。不同文件都可以有第 1 块，
        # 所以编号前加上来源路径，避免两个文件的文本块编号混在一起。
        for number, (title, body) in enumerate(split_text(text), start=1):
            records.append({
                "chunk_id": f"{source}#{number}",
                "source": source,
                "heading": title,  # 没有标题时，Python 的 None 会写成 JSON 的 null。
                "text": body,
            })

    if not records:
        raise SystemExit("没有切出文本块，请确认上一步生成了有正文的文件。")

    # ensure_ascii=False 让中文直接显示，indent=2 让 JSON 分行缩进。
    # 再运行时会重写这份切分清单，不会覆盖课件或 Markdown 副本。
    OUTPUT_DIR.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"共切出 {len(records)} 个文本块：{OUTPUT_DIR.resolve()}")


# 只有直接运行这个脚本时才开始切分；从别处导入时不会自动执行。
if __name__ == "__main__":
    main()

