# 简单关键词检索


import json
from pathlib import Path


# 直接读上一步的切分结果，不再打开原始课件。
# 这个相对路径从运行命令时所在的 YunStack 根目录开始找。
CHUNKS_FILE = Path("data/course/chunks.json")


def search_chunks(chunks: list[dict], query: str, top_k: int = 3) -> list[dict]:
    """从文本块清单中找关键词，返回得分最高的几块。"""

    # split() 按空白拆词，例如「虚拟化 虚拟机」拆成两个词。
    # set() 去掉重复词，避免输入「虚拟化 虚拟化」时重复加分。
    # lower() 让 IaaS 和 iaas 在搜索时被当作同一个词。
    keywords = set(query.lower().split())
    if not keywords:
        return []

    results = []
    for chunk in chunks:
        # 无标题的块在 JSON 里是 null，读进 Python 后是 None。
        # 搜索时把它当空字符串；这不会改动原来的标题或正文。
        heading = (chunk["heading"] or "").lower()
        text = chunk["text"].lower()
        score = 0

        for word in keywords:
            # `in` 只检查这个词有没有出现，不统计出现了几次。
            # 同一个词若标题和正文都有，这个词一共加 3 分。
            if word in heading:
                score += 2
            if word in text:
                score += 1

        if score > 0:
            # **chunk 把原标题、正文、来源和编号复制到结果里，
            # 再加一个 score 字段。原始文本块不变。
            results.append({**chunk, "score": score})

    # 每条结果按 score 排序，reverse=True 让高分排在前面。
    # [:top_k] 只取前几条；如果只找到一条，就返回一条。
    results.sort(key=lambda result: result["score"], reverse=True)
    return results[:top_k]


def main():
    if not CHUNKS_FILE.is_file():
        raise SystemExit(f"找不到切分结果：{CHUNKS_FILE.resolve()}")

    # read_text 读到的是 JSON 字符串，json.loads 把它转成 Python 列表。
    # 列表里的每一项就是上一步生成的一个文本块。
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))
    query = input("请输入关键词（多个词用空格分隔）：").strip()
    if not query:
        print("请输入至少一个关键词。")
        return

    results = search_chunks(chunks, query)
    if not results:
        print("没有找到匹配的文本块，请换一个课件里出现过的词。")
        return

    for rank, result in enumerate(results, start=1):
        title = result["heading"] or "无标题"
        print(f"\n第 {rank} 条：{title}（{result['score']} 分）")
        print(f"来源：{result['source']}")

        # 终端只展示前 200 个字符，方便浏览。
        # search_chunks 返回的仍是完整正文，后面可以交给模型。
        preview = result["text"][:200]
        if len(result["text"]) > 200:
            preview += "……"
        print(preview)


# 直接运行脚本才会提示输入。以后后端导入 search_chunks 时不会弹出提示。
if __name__ == "__main__":
    main()