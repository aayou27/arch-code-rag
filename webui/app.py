from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from src.catalog import get_standard_catalog
from src.rag.answer_guard import should_skip_llm
from src.rag.rag_chain import ArchCodeRAGChain
from src.retrieval.query_router import route_query

st.set_page_config(
    page_title="ArchCode | 建筑规范检索",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root { --ink: #182127; --muted: #52616a; --line: #d7dde0; --accent: #176b5b; }
    .stApp { background: #f7f8f8; color: var(--ink); }
    [data-testid="stHeader"] { background: rgba(247, 248, 248, 0.94); }
    [data-testid="stSidebar"] { background: #eef1f1; border-right: 1px solid var(--line); }
    .block-container { max-width: 1180px; padding-top: 2rem; padding-bottom: 4rem; }
    h1, h2, h3 { color: var(--ink); letter-spacing: 0; }
    h1 { font-size: 1.75rem !important; font-weight: 650 !important; }
    h2 { font-size: 1.25rem !important; }
    p, label, [data-testid="stCaptionContainer"] { color: var(--muted); }
    .product-mark { color: var(--accent); font-weight: 700; }
    .status-line { padding: .7rem .85rem; background: #e7f0ed; border: 1px solid #bfd2cc; border-radius: 6px; }
    div[data-testid="stExpander"] { background: #ffffff; border-color: var(--line); border-radius: 6px; }
    div[data-testid="stForm"] { background: transparent; border: 0; padding: 0; }
    .stButton > button, .stFormSubmitButton > button { border-radius: 5px; min-height: 2.5rem; }
    .stFormSubmitButton > button[kind="primary"] { background: var(--accent); border-color: var(--accent); }
    code { overflow-wrap: anywhere; }
    @media (max-width: 700px) {
      .block-container { padding: 1rem .85rem 3rem; }
      h1 { font-size: 1.45rem !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def load_chain() -> ArchCodeRAGChain:
    chain = ArchCodeRAGChain()
    _ = chain.retriever
    return chain


catalog = get_standard_catalog()
indexed_standards = [item for item in catalog if item["indexed"]]
configured_count = sum(1 for item in catalog if item["configured"])
article_count = sum(int(item["article_count"]) for item in catalog)

with st.sidebar:
    st.markdown("### 检索范围")
    standard_options = ["全部已索引规范"] + [item["standard_code"] for item in indexed_standards]
    selected_standard = st.selectbox(
        "规范",
        standard_options,
        help="仅显示本地索引中实际可查询的规范。",
    )
    top_k = st.slider("返回条数 Top-K", min_value=1, max_value=10, value=3)
    answer_mode = st.radio(
        "输出",
        ["引用式回答", "仅检索条文"],
        horizontal=False,
        help="未配置模型时，引用式回答自动使用不生成新结论的检索摘要。",
    )

    st.divider()
    st.caption(f"已索引 {len(indexed_standards)} 部 / {article_count} 条")
    st.caption(f"配置文件登记 {configured_count} 部 active 规范")
    if configured_count != len(indexed_standards):
        st.warning("配置与本地索引不一致，建议重建索引后再用于正式验证。")
    if settings.llm_available():
        st.success("回答模式：DeepSeek 引用式生成")
    else:
        st.info("回答模式：无模型检索摘要")

st.markdown('<div class="product-mark">ARCHCODE</div>', unsafe_allow_html=True)
st.title("建筑规范条文检索")
st.caption("面向建筑设计、规范核对与方案研究的条文级检索工具。结论使用前请复核规范原文与适用条件。")

query_type = st.radio(
    "查询类型",
    ["自然语言查询", "条文号精确查询"],
    horizontal=True,
    label_visibility="collapsed",
)

with st.form("query-form"):
    if query_type == "自然语言查询":
        query = st.text_area(
            "问题",
            placeholder="例如：住宅项目较大时，应如何划分居住街坊？",
            height=110,
        )
    else:
        exact_columns = st.columns([1.45, 1])
        with exact_columns[0]:
            exact_standard = st.selectbox(
                "规范编号",
                [item["standard_code"] for item in indexed_standards] or ["无可用规范"],
            )
        with exact_columns[1]:
            article_no = st.text_input("条文号", placeholder="例如 1.0.1")
        query = f"{exact_standard} 第{article_no.strip()}条是什么" if article_no.strip() else ""

    submitted = st.form_submit_button("检索", type="primary", use_container_width=True)

if submitted:
    if not query.strip():
        st.warning("请输入问题或条文号后再检索。")
        st.stop()
    if not indexed_standards:
        st.error("本地没有可用索引。请先完成 PDF 摄入并运行索引构建脚本。")
        st.stop()

    standard_code = None
    if query_type == "条文号精确查询":
        standard_code = exact_standard
    elif selected_standard != "全部已索引规范":
        standard_code = selected_standard

    try:
        with st.spinner("正在检索条文..."):
            chain = load_chain()
            results = chain.retrieve(query, top_k=top_k, standard_code=standard_code)
    except Exception as exc:
        st.error("检索索引加载失败。请检查 `storage/` 挂载、索引版本与依赖配置。")
        st.code(str(exc), language=None)
        st.stop()

    guard_triggered, guard_reason = should_skip_llm(query, results)
    route = route_query(query)
    route_label = "条文号精确路由" if route == "exact" else "BM25 + 向量混合路由"

    if not results:
        message = "未找到该条文，系统不会用相似条文替代。" if route == "exact" else "未检索到可直接支撑结论的条文。"
        st.warning(message)
        st.stop()

    if guard_triggered:
        reason_text = {
            "low_confidence": "当前命中置信度不足，系统已停止生成确定性回答。",
            "exact_not_found": "指定条文未精确命中，系统已拒绝相似替代。",
            "no_results": "没有足够证据生成回答。",
        }.get(guard_reason, "当前结果触发回答保护。")
        st.warning(reason_text)
    else:
        st.markdown(
            f'<div class="status-line">检索完成 · {route_label} · 返回 {len(results)} 条证据</div>',
            unsafe_allow_html=True,
        )

    if answer_mode == "引用式回答":
        st.subheader("引用式回答")
        try:
            answer = chain.answer(query, top_k=top_k, standard_code=standard_code)
            if not settings.llm_available() and not guard_triggered:
                st.info("当前未配置模型，以下为检索摘要，不包含模型归纳。")
            st.markdown(answer)
        except Exception as exc:
            st.error("回答服务不可用，检索结果仍可继续核对。")
            st.code(str(exc), language=None)

    st.subheader("引用条文")
    source_labels = {
        "exact": "精确条文",
        "hybrid": "混合命中",
        "keyword": "BM25",
        "vector": "向量",
    }
    for rank, result in enumerate(results, start=1):
        meta = result.metadata
        std_code = str(meta.get("standard_code", "未知规范"))
        std_name = str(meta.get("standard_name", ""))
        art_no = str(meta.get("article_no", "-"))
        page_start = meta.get("page_start", "-")
        page_end = meta.get("page_end", "-")
        page_text = str(page_start) if page_start == page_end else f"{page_start}-{page_end}"
        source_file = Path(str(meta.get("source_file", "-"))).name
        retrieval_label = source_labels.get(result.source_type, result.source_type)

        with st.expander(f"{rank}. {std_code} 第 {art_no} 条", expanded=rank <= 3):
            if std_name:
                st.caption(std_name)
            st.write(result.content)
            detail_columns = st.columns(3)
            detail_columns[0].metric("页码", page_text)
            detail_columns[1].metric("检索方式", retrieval_label)
            detail_columns[2].metric("排序分数", f"{result.score:.3f}")
            st.caption(f"来源文件：{source_file}")
