import json
from functools import lru_cache
from pathlib import Path
from app.agent.course_retrieval import hybrid_search
from app.runtime_paths import resource_path

# 课件文本属于只读打包资源。
COURSE_CHUNKS_FILE = resource_path("data", "course", "chunks.json")


class CourseMaterialError(RuntimeError):
    """课件文件不可读取或格式不正确。"""


SEARCH_COURSE_MATERIALS_TOOL = {
    "type": "function",
    "function": {
        "name": "search_course_materials",
        "description": (
            "使用 BM25 关键词检索和语义向量检索，并通过 RRF 融合排序，定位相关课件片段。"
            "只返回片段编号、来源、标题、得分和简短预览，不返回完整正文。"
            "需要完整内容时，再用 read_course_chunk 读取。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "简短检索词，例如“RPM 查询”或“虚拟机 容器”，"
                        "不要填写完整自然语言问题。"
                    ),
                    "minLength": 1,
                    "maxLength": 200,
                },
                "top_k": {
                    "type": "integer",
                    "description": "最多返回几个候选片段。",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


READ_COURSE_CHUNK_TOOL = {
    "type": "function",
    "function": {
        "name": "read_course_chunk",
        "description": (
            "根据 search_course_materials 返回的 chunk_id，"
            "读取该课件片段的完整正文。不要猜测不存在的片段编号。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "chunk_id": {
                    "type": "string",
                    "description": "搜索结果中返回的课件片段编号，例如 RPM-YUM.md#5。",
                    "minLength": 1,
                }
            },
            "required": ["chunk_id"],
            "additionalProperties": False,
        },
    },
}

# 保留结构化工具定义供独立测试或后续 Agent 模式复用；
# 当前课程问答使用固定 Python 流程，不再把工具定义传给模型。
COURSE_TOOLS = [SEARCH_COURSE_MATERIALS_TOOL, READ_COURSE_CHUNK_TOOL]

@lru_cache(maxsize=1)
def load_chunks() -> list[dict]:
    """读取并检查课件片段列表。"""
    try:
        data = json.loads(COURSE_CHUNKS_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        raise CourseMaterialError(f"读取课件片段列表失败：{e}") from e
    if not isinstance(data, list):
        raise CourseMaterialError("课件片段列表格式错误")
    required_fields = {"chunk_id", "source", "heading", "text"}
    for chunk in data:
        if not isinstance(chunk, dict) or not required_fields.issubset(chunk):
            raise CourseMaterialError("课件片段缺少必要字段。")

    return data


@lru_cache(maxsize=1)
def load_chunks_by_id() -> dict[str, dict]:
    """建立 chunk_id 到课件片段的映射，便于快速读取。"""
    return {chunk["chunk_id"]: chunk for chunk in load_chunks()}

def make_preview(text: str, limit: int = 100) -> str:
    """生成文本预览。"""
    preview = " ".join(text.split())
    if len(preview) <= limit:
        return preview
    return preview[:limit] + "..."


def find_course_chunks(keyword: str, top_k: int = 3) -> list[dict]:
    """搜索并返回完整课件片段，供出题和调试脚本复用；出题可请求更大的候选集以扩展章节覆盖。"""
    if not isinstance(keyword, str) or not keyword.strip():
        return []

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or not 1 <= top_k <= 20
    ):
        raise ValueError("top_k 必须是 1 到 20 之间的整数。")

    return hybrid_search(
        load_chunks(),
        keyword.strip(),
        top_k=top_k,
    )


def search_course_materials(query: str, top_k: int = 5) -> list[dict]:
    """
    搜索候选课件片段。

    这是工具的实际执行函数；模型只会生成名称和参数，
    真正执行搜索的是这里。
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query 不能为空。")

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or not 1 <= top_k <= 5
    ):
        raise ValueError("top_k 必须是 1 到 5 之间的整数。")

    matches = find_course_chunks(query.strip(), top_k=top_k)

    return [
        {
            "chunk_id": chunk["chunk_id"],
            "source": chunk["source"],
            "heading": chunk["heading"],
            "score": chunk["rrf_score"],
            "bm25_rank": chunk.get("bm25_rank"),
            "vector_rank": chunk.get("vector_rank"),
            "retrieval_mode": chunk.get("retrieval_mode", "hybrid"),
            "retrieval_notice": chunk.get("retrieval_notice"),
            "preview": make_preview(chunk["text"]),
        }
        for chunk in matches
    ]

def read_course_chunk(chunk_id: str) -> dict:
    """根据片段编号读取完整课件正文。"""
    if not isinstance(chunk_id, str) or not chunk_id.strip():
        raise ValueError("chunk_id 不能为空。")

    normalized_chunk_id = chunk_id.strip()

    chunk = load_chunks_by_id().get(normalized_chunk_id)
    if chunk is not None:
        return {
            "chunk_id": chunk["chunk_id"],
            "source": chunk["source"],
            "heading": chunk["heading"],
            "text": chunk["text"],
        }

    raise ValueError(f"课件中不存在片段编号：{normalized_chunk_id}")

