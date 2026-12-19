# 把不同格式的课程资料统一转换成 Markdown 文本。

from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


RAW_DIR = Path("data/course/raw")
PROCESS_DIR = Path("data/course/processed")
SUPPORTED_FORMATS = {".txt", ".md", ".docx", ".pdf"}


@dataclass
class ParsedDocument:
    """不同文档解析器统一返回的结果。"""

    text: str


def parse_text_file(path: Path) -> ParsedDocument:
    """读取 UTF-8 的 Markdown 或纯文本文件。"""
    text = path.read_text(encoding="utf-8-sig")
    return ParsedDocument(text=text)


def _docx_heading_level(style_name: str) -> int | None:
    """把 Word 标题样式转换成 Markdown 标题级别。"""
    normalized = style_name.strip().lower()

    for level in range(1, 7):
        if normalized in {f"heading {level}", f"标题 {level}"}:
            return level

    return None


def _docx_table_to_markdown(table: Table) -> str:
    """把 Word 表格转换成简单 Markdown 表格。"""
    rows: list[list[str]] = []

    for row in table.rows:
        cells = [
            " ".join(cell.text.split()).replace("|", "\\|")
            for cell in row.cells
        ]
        rows.append(cells)

    if not rows or not any(any(cell for cell in row) for row in rows):
        return ""

    column_count = max(len(row) for row in rows)
    normalized_rows = [
        row + [""] * (column_count - len(row))
        for row in rows
    ]

    header = normalized_rows[0]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * column_count) + " |",
    ]

    for row in normalized_rows[1:]:
        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)


def parse_docx_file(path: Path) -> ParsedDocument:
    """提取 DOCX 正文、标题和表格，并统一转换成 Markdown。"""
    document = Document(path)
    sections: list[str] = []

    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if not text:
                continue

            level = _docx_heading_level(block.style.name or "")
            if level is not None:
                sections.append(f"{'#' * level} {text}")
            else:
                sections.append(text)

        elif isinstance(block, Table):
            table_text = _docx_table_to_markdown(block)
            if table_text:
                sections.append(table_text)

    return ParsedDocument(text="\n\n".join(sections))


def parse_pdf_file(path: Path) -> ParsedDocument:
    """提取文字型 PDF；完全无法提取文字的 PDF 直接剔除。"""
    reader = PdfReader(path)
    pages: list[str] = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue

        pages.append(f"## 第 {page_number} 页\n\n{text}")

    if not pages:
        raise ValueError(
            "PDF 没有提取到可搜索文本，已剔除；当前不使用 OCR。"
        )

    return ParsedDocument(text="\n\n".join(pages))


def parse_document(path: Path) -> ParsedDocument:
    """按文件后缀选择解析器，并返回统一文本结构。"""
    suffix = path.suffix.lower()

    if suffix in {".md", ".txt"}:
        return parse_text_file(path)
    if suffix == ".docx":
        return parse_docx_file(path)
    if suffix == ".pdf":
        return parse_pdf_file(path)

    raise ValueError(f"暂不支持的文件格式：{suffix or '无扩展名'}")


def main() -> None:
    if not RAW_DIR.is_dir():
        raise SystemExit(f"找不到资料目录：{RAW_DIR.resolve()}")

    sources = sorted(
        path
        for path in RAW_DIR.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_FORMATS
    )

    if not sources:
        print("没有找到可处理的 MD、TXT、DOCX 或 PDF 文件。")
        return

    success_count = 0

    for source in sources:
        relative_path = source.relative_to(RAW_DIR)
        output = PROCESS_DIR / relative_path.parent / f"{relative_path.name}.md"

        try:
            document = parse_document(source)
            text = document.text

            if not text.strip():
                print(f"[跳过] {relative_path}：没有正文")
                continue

            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")

        except UnicodeDecodeError:
            print(f"[跳过] {relative_path}：无法按 UTF-8 读取，请检查文件编码")
            continue
        except ValueError as error:
            print(f"[跳过] {relative_path}：{error}")
            continue
        except OSError as error:
            print(f"[失败] {relative_path}：{error}")
            continue
        except Exception as error:
            print(f"[失败] {relative_path}：解析失败：{error}")
            continue

        success_count += 1
        print(f"[已生成] {output.resolve()}")

    print(
        f"支持格式资料共 {len(sources)} 个，成功 {success_count} 个，"
        f"跳过或失败 {len(sources) - success_count} 个。"
    )


if __name__ == "__main__":
    main()
