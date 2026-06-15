from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.standards_loader import get_all_active
from src.rag.rag_chain import ArchCodeRAGChain

st.set_page_config(page_title="ArchCode-RAG", layout="wide")
st.title("ArchCode-RAG")
st.caption("建筑规范条文级 RAG 系统")

# ---- 侧边栏：规范选择 ----
with st.sidebar:
    st.header("检索设置")
    active_standards = get_all_active()
    standard_options = ["全部规范"] + [cfg.standard_code for cfg in active_standards]
    code_to_name = {cfg.standard_code: cfg.standard_name for cfg in active_standards}

    selected = st.selectbox(
        "选择规范",
        options=standard_options,
        help="选择「全部规范」跨规范检索，或指定某一本规范。",
    )

    top_k = st.slider("检索条数", min_value=1, max_value=10, value=3)
    mode = st.radio("模式", options=["检索条文", "生成回答"], horizontal=True)

    st.divider()
    st.caption(f"已加载 {len(active_standards)} 本规范")
    if selected != "全部规范" and selected in code_to_name:
        st.caption(code_to_name[selected])

# ---- 主区域：问题输入 ----
question = st.text_area("输入问题", value="建筑防火通用规范是为了什么制定的")

standard_code = None if selected == "全部规范" else selected

if st.button("运行"):
    chain = ArchCodeRAGChain()
    if mode == "生成回答":
        try:
            st.markdown(chain.answer(question, top_k=top_k, standard_code=standard_code))
        except RuntimeError as exc:
            st.error(str(exc))

    results = chain.retrieve(question, top_k=top_k, standard_code=standard_code)
    st.subheader("引用条文")
    if not results:
        st.warning("未检索到可直接支撑结论的条文。")
    for result in results:
        meta = result.metadata
        std_code = meta.get("standard_code", "未知")
        art_no = meta.get("article_no", "-")
        chapter = meta.get("chapter") or "-"
        page_start = meta.get("page_start", "-")
        page_end = meta.get("page_end", "-")
        with st.expander(f"{std_code} 第{art_no}条", expanded=True):
            st.write(result.content)
            st.caption(
                f"章节: {chapter} | 页码: {page_start}-{page_end} | "
                f"score={result.score:.4f} | source={result.source_type}"
            )
