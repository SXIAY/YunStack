import json
from pathlib import Path

from app.agent.course_retrieval import bm25_search, hybrid_search
from app.agent.course_tools import load_chunks

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASES_FILE = PROJECT_ROOT / "data" / "course" / "retrieval_cases.json"
TOP_K = 3


def score_case(results: list[dict], expected_ids: set[str]) -> tuple[bool, float, int | None]:
    for rank, result in enumerate(results, start=1):
        if result["chunk_id"] in expected_ids:
            return True, 1 / rank, rank
    return False, 0.0, None


def main() -> None:
    cases_data = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    cases = cases_data["cases"]
    chunks = load_chunks()
    answerable = [case for case in cases if case["answerable"]]
    metrics = {
        "BM25": {"hits": 0, "rrf": 0.0},
        "BM25 + 向量 + RRF": {"hits": 0, "rrf": 0.0},
    }

    for case in cases:
        query = case.get("search_query", case["query"])
        expected_ids = set(case["relevant_chunk_ids"])
        bm25_results = bm25_search(chunks, query, top_k=TOP_K)
        hybrid_results = hybrid_search(chunks, query, top_k=TOP_K)

        print(f"\n[{case['id']}] 用户问题：{case['query']}")
        print(f"  检索词：{query}")
        for label, results in (("BM25", bm25_results), ("Hybrid", hybrid_results)):
            print(f"  {label} Top {TOP_K}：")
            for rank, result in enumerate(results, start=1):
                relevant = result["chunk_id"] in expected_ids
                marker = "✅" if relevant else "  "
                print(
                    f"    {marker} {rank}. {result['chunk_id']} | {result['source']}"
                    + (
                        f" | BM25={result.get('bm25_rank')} 向量={result.get('vector_rank')} "
                        f"RRF={result.get('rrf_score', 0):.4f}"
                        if label == "Hybrid"
                        else f" | BM25 score={result.get('bm25_score', 0):.4f}"
                    )
                )

        if not case["answerable"]:
            print("  标注：课件中无答案（不计入 Hit@K / MRR）")
            continue

        for label, results in (("BM25", bm25_results), ("BM25 + 向量 + RRF", hybrid_results)):
            hit, reciprocal_rank, _ = score_case(results, expected_ids)
            metrics[label]["hits"] += int(hit)
            metrics[label]["rrf"] += reciprocal_rank

    total = len(answerable)
    print("\n========== 汇总（只统计有答案案例） ==========")
    print(f"有答案案例数：{total}")
    for label, values in metrics.items():
        hit_rate = values["hits"] / total if total else 0
        mrr = values["rrf"] / total if total else 0
        print(f"{label}：Hit@{TOP_K}={hit_rate:.1%}，MRR={mrr:.3f}")


if __name__ == "__main__":
    main()
