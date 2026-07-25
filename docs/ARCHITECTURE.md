# 系统架构

## 完整数据流

```mermaid
flowchart LR
    PDF[本地合法 PDF] --> EXT[页面文本提取]
    EXT -->|文本不足| OCR[OCR 回退与页面缓存]
    EXT --> PARSE[条文解析器]
    OCR --> PARSE
    PARSE --> QA[摄入质量报告]
    PARSE --> JSONL[分规范 articles.jsonl]
    JSONL --> SQL[(SQLite 精确索引)]
    JSONL --> BM25[BM25 内存索引]
    JSONL --> CHROMA[(Chroma 向量索引)]
    QUERY[用户查询] --> ROUTER{查询路由}
    ROUTER -->|规范号 + 条文号| SQL
    ROUTER -->|自然语言| BM25
    ROUTER -->|自然语言| CHROMA
    BM25 --> FUSE[RRF 风格融合 + 领域重排]
    CHROMA --> FUSE
    SQL --> GUARD{回答保护}
    FUSE --> GUARD
    GUARD -->|证据不足/歧义| REFUSE[拒答与补充信息]
    GUARD -->|有证据，无 Key| EXTRACT[抽取式检索摘要]
    GUARD -->|有证据，有 Key| LLM[受约束模型回答]
    EXTRACT --> CITE[引用、页码、来源、风险提示]
    LLM --> CITE
    CITE --> UI[Streamlit / FastAPI / CLI]
```

## 摄入设计

1. `pdfplumber` 按页提取并插入 `[[PAGE:n]]` 标记。
2. 有效字符不足时用 `pypdfium2` 渲染、RapidOCR 识别，缓存目录由文件路径、大小和修改时间生成，避免多规范串页。
3. 解析器寻找正文起点，排除目录、前言、条文说明、废止条文清单和噪声文本。
4. `Article` 使用 `标准化规范号__条文号` 作为全局 ID，并保存页码、章节、来源和提取方式。
5. 每部规范输出解析候选、接受、拒绝、重复和警告统计。

## 查询路由

```mermaid
flowchart TD
    Q[查询] --> N{识别到条文号?}
    N -->|否| H[混合检索]
    N -->|是| I{具有精确查条意图或规范号?}
    I -->|否| H
    I -->|是| E[SQLite 精确查询]
    E --> M{精确结果}
    M -->|无| X[exact_not_found 拒答]
    M -->|多规范同号| A[ambiguous_exact 拒答]
    M -->|唯一| R[返回精确条文]
    H --> V[向量候选]
    H --> B[BM25 候选]
    V --> F[按排名融合]
    B --> F
    F --> D[领域词重排]
    D --> C{置信阈值}
    C -->|低| L[low_confidence 拒答]
    C -->|通过| R
```

## 回答保护

- 精确查条不回退到相似条文。
- 同号条文来自多部规范且用户未给规范编号时，要求补充条件。
- hybrid 不是天然高置信；仍需关键词分数或向量相似度达到阈值。
- 没有 DeepSeek Key 时返回条文原文组合的检索摘要，不生成新的规范结论。
- 模型回答使用温度 0、仅允许引用上下文，并在缺少引用块或风险提示时由后处理补齐。

阈值是工程启发式参数，不是概率置信度，必须通过更大验证集校准。

## 核心技术取舍

| 选择 | 原因 | 代价 |
| --- | --- | --- |
| 条文级切分 | 对齐规范引用和复核单元 | 依赖解析规则质量，表格和附录更难处理 |
| SQLite + Chroma | 精确查询与向量检索职责清晰，适合本地演示 | 两套存储可能漂移，需要 readiness 和重建流程 |
| 版本化 Hash 字符 n-gram 默认嵌入 | 无模型下载、无 API Key、可离线复现 | 语义能力弱于训练型中文嵌入模型；算法版本变化需重建索引 |
| BM25 + 向量 | 兼顾专业术语和语义表达 | 融合与阈值需要评测校准 |
| 规则重排 | 对少量高价值建筑意图可解释 | 规则覆盖有限，不能代表通用领域理解 |
| Streamlit + FastAPI | 快速展示产品和提供可集成接口 | UI 定制和高并发能力有限 |

## 运行时与数据隔离

- 代码和配置可提交；`standards/` PDF、`data/`、`storage/`、`reports/`、`.env` 和压缩包必须留在本地。
- Docker 镜像不复制这些目录，Compose 通过 bind mount 注入。
- `/health` 只表示进程存活；`/ready` 会初始化检索栈，索引不可用时返回 503。
