from __future__ import annotations

import argparse

from src.rag.rag_chain import ArchCodeRAGChain


def print_retrieval(
    chain: ArchCodeRAGChain,
    query: str,
    top_k: int,
    standard_code: str | None = None,
) -> None:
    results = chain.retrieve(query, top_k=top_k, standard_code=standard_code)
    if not results:
        print("未检索到可直接支撑结论的条文。")
        return
    for result in results:
        metadata = result.metadata
        standard_code = metadata.get("standard_code") or metadata.get("code_no") or "未知规范"
        article_no = metadata.get("article_no") or metadata.get("clause_no") or "-"
        page_start = metadata.get("page_start", "-")
        page_end = metadata.get("page_end", "-")
        doc = result.content.replace("\n", "")
        print(f"[{standard_code} {article_no}] page={page_start}-{page_end} score={result.score:.4f}")
        print(doc[:300])
        print("-" * 40)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="建筑规范 RAG 问答 — 支持跨规范检索和按规范过滤"
    )
    parser.add_argument("query", nargs="*", help="要查询的问题。不传则进入交互模式。")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--retrieve-only", action="store_true")
    parser.add_argument(
        "--standard",
        type=str,
        default=None,
        help="按规范编号过滤，如 'GB 55037-2022'。不传则搜索所有规范。",
    )
    parser.add_argument(
        "--list-standards",
        action="store_true",
        help="列出所有可用规范后退出。",
    )
    args = parser.parse_args()

    # 列出可用规范
    if args.list_standards:
        from config.standards_loader import get_all_active
        active = get_all_active()
        print(f"可用规范（共 {len(active)} 本）:")
        for cfg in active:
            print(f"  [{cfg.standard_code}] {cfg.standard_name}")
        return

    chain = ArchCodeRAGChain()
    query = " ".join(args.query).strip()

    if query:
        if args.retrieve_only:
            print_retrieval(chain, query, args.top_k, standard_code=args.standard)
        else:
            print(chain.answer(query, top_k=args.top_k, standard_code=args.standard))
        return

    # 交互模式
    filter_info = f"（当前过滤: {args.standard}）" if args.standard else "（跨规范检索）"
    print(f"建筑规范 RAG 问答 {filter_info}")
    while True:
        question = input("\n请输入问题(输入 q 退出):").strip()
        if question.lower() == "q":
            break
        if args.retrieve_only:
            print_retrieval(chain, question, args.top_k, standard_code=args.standard)
        else:
            print("\n" + chain.answer(question, top_k=args.top_k, standard_code=args.standard))


if __name__ == "__main__":
    main()
