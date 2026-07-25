# ArchCode RAG

面向建筑设计与规范复核的条文级检索工具：同时支持“按规范号 + 条文号精确查找”和自然语言混合检索，并在证据不足时拒绝生成确定性结论。

[![CI](https://github.com/aayou27/arch-code-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/aayou27/arch-code-rag/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10--3.13-3776AB)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![Docker](https://img.shields.io/badge/Deploy-Docker-2496ED)
[![License: MIT](https://img.shields.io/badge/Code%20License-MIT-yellow.svg)](LICENSE)

> 这是可运行的 AI 产品与 RAG 工程作品，不是建筑合规判定系统。仓库不包含规范 PDF、规范正文、OCR 缓存、数据库或向量索引。

## 30 秒理解项目

建筑规范查询有两个不能混为一谈的任务：

- 用户知道“GB 55037-2022 第 1.0.1 条”时，需要数据库式精确命中；不存在就必须明确说不存在，不能用相似条文补位。
- 用户只知道“住宅项目较大时怎么划分居住街坊”时，需要 BM25 与向量召回，再用建筑领域证据重排。

ArchCode RAG 把 PDF 按条文组织，而不是按固定字符数切段。条文是建筑师引用和复核的天然单位，因此结果能稳定关联规范编号、条文号、页码和来源文件。建筑专业背景在这里转化为产品约束：先确认适用条件和证据，再给答案；找不到比编一个条文号更安全。

## 产品界面

Streamlit 首屏就是检索工作台，包含规范范围、自然语言/条文号双入口、Top-K、引用式回答、检索方式、排序分数、页码和来源。无 Key 时自动使用“不生成新结论”的抽取式检索摘要。

![ArchCode RAG 建筑规范检索工作台](docs/assets/archcode-rag-ui.png)

截图来自本地真实运行界面；演示采用无需 API Key 的检索摘要模式。

## 核心能力

- 多规范 PDF 摄入，直接文本不足时自动 OCR，并按 PDF 隔离页面缓存。
- 识别正文边界，排除目录、前言、条文说明和常见噪声，输出摄入质量报告。
- SQLite 处理精确条文查询，Chroma 与 BM25 处理语义和关键词检索。
- 规范过滤、排名融合和建筑领域规则重排。
- 不存在条文、跨规范同号歧义、无结果和低置信度回答保护。
- DeepSeek 引用式回答；无 API Key 时提供可核对的检索摘要。
- Streamlit Web、FastAPI、CLI、Docker Compose、pytest 和 GitHub Actions。

## 产品与技术流程

```mermaid
flowchart LR
    A[合法取得的本地规范 PDF] --> B[文本提取 / OCR]
    B --> C[条文解析与质量报告]
    C --> D[(SQLite)]
    C --> E[(Chroma)]
    C --> F[BM25]
    Q[用户查询] --> R{精确还是语义?}
    R -->|规范号 + 条文号| D
    R -->|自然语言| E
    R -->|自然语言| F
    D --> G{回答保护}
    E --> H[融合与重排]
    F --> H
    H --> G
    G -->|证据不足| X[拒答并提示补充条件]
    G -->|证据充分| Y[检索摘要或模型回答]
    Y --> Z[规范号 + 条文号 + 页码 + 来源]
```

详细设计见 [架构文档](docs/ARCHITECTURE.md)。

## 防幻觉设计

1. **精确查询不降级**：明确条文号未命中时直接拒答，不把语义相似条文当作原文。
2. **同号条文先消歧**：多部规范都存在同一条文号时，要求用户补充规范编号。
3. **hybrid 不等于高置信**：关键词或向量信号仍需通过阈值；阈值是工程启发式，不是概率。
4. **回答只使用检索上下文**：系统提示禁止引用未出现的条文，并将温度设为 0。
5. **引用可回查**：每条证据包含规范编号、条文号、起止页和来源文件；回答附风险提示。

这些机制降低风险，但不能消除 OCR、解析、检索或模型错误。设计、审图和施工结论必须回到合法规范全文并结合项目条件复核。

## 评测结果：只作为小型回归

2026-07-24 的隔离回归使用当前 6 部 active 规范、764 条本地解析条文、`hash-char-ngram-blake2b-v1`、Top-3、Python 3.11.15 和 **10 条**人工用例，不调用 LLM。6 个检索题的 Top-1/Top-3 均为 100%，MRR 1.0；10 个路由与保护决策均通过，4 个应拒答用例全部拦截；最新一次平均检索 256.17 ms，包含首次初始化且重复运行波动明显。

这组结果有明确限制：样本极小、问题接近已知条文，只能作为固定回归门禁，**不代表真实业务准确率或泛化能力**。CI 另跑 5 条合成脱敏 smoke 用例，只证明代码链路没有退化，不衡量建筑规范效果。完整口径见 [评测文档](docs/EVALUATION.md)和[脱敏结果摘要](docs/EVALUATION_RESULTS.md)。

本地开发快照的 SQLite 曾包含 7 部规范、789 条条文，而当前配置声明 6 部 active 规范。系统会在 UI 和 `/standards` 暴露这种漂移；正式验证前应从当前配置重建 SQLite、Chroma 和 BM25。

## Docker 快速启动

前提：已安装 Docker Desktop。首次构建需要访问 Python 包源。

```powershell
git clone https://github.com/aayou27/arch-code-rag.git
Set-Location arch-code-rag
docker compose up --build
```

- Web：<http://localhost:8501>
- API 文档：<http://localhost:8000/docs>
- 存活检查：<http://localhost:8000/health>
- 检索就绪检查：<http://localhost:8000/ready>

Compose 会挂载本地 `standards/`、`data/`、`storage/` 和 `reports/`，不会把它们打进镜像。仓库不提供受版权保护的演示语料；没有本地索引时页面可启动，但检索会提示先摄入数据。

## Windows PowerShell 本地启动

要求 Python 3.10 至 3.13。推荐创建新环境，不要复用从其他机器复制的 `venv`。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

默认 `EMBEDDING_BACKEND=hash`，无需模型下载或 API Key。若要使用本地句向量模型：

```powershell
python -m pip install -r requirements-embedding.txt
$env:EMBEDDING_BACKEND = "sentence-transformers"
```

`.env.example` 默认 `LLM_ENABLED=false`，即使机器上存在 Key 也只运行检索摘要。确认需要模型生成后，设置 `LLM_ENABLED=true` 并配置 `DEEPSEEK_API_KEY`。

将合法取得的 PDF 放入 `standards/`，并在 `config/standards.yaml` 登记。然后运行：

```powershell
python scripts\01_extract_pdf.py --list
python scripts\01_extract_pdf.py
python scripts\02_parse_articles.py
python scripts\03_build_index.py
python scripts\07_ingestion_report.py
```

启动 Web 与 API：

```powershell
streamlit run webui\app.py
uvicorn api.main:app --reload
```

检索 CLI 不需要 DeepSeek Key：

```powershell
python scripts\04_query_cli.py --retrieve-only --standard "GB 55037-2022" "既有建筑改造需要满足哪些防火要求"
python scripts\04_query_cli.py --retrieve-only --standard "GB 55037-2022" "1.0.1"
```

## API 示例

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:8000/query `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"query":"住宅项目较大时如何形成居住街坊","standard_code":"GB 55038-2025","top_k":3}'
```

主要接口：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/health` | 进程存活，不代表索引可用 |
| GET | `/ready` | 初始化检索栈并检查索引 |
| GET | `/standards` | 配置与实际索引规范清单 |
| POST | `/query` | 检索结果、路由和保护状态 |
| POST | `/answer` | 模型回答或无模型检索摘要 |

## 测试与评测

```powershell
python -m compileall -q api config eval scripts src tests webui
python -m pytest
python scripts\06_run_eval.py --top-k 3
python eval\run_ci_eval.py
docker compose config
```

完整评测使用本地私有索引；CI 只使用不含规范正文的合成数据。

## 项目结构

```text
api/                    FastAPI 路由、健康检查与依赖缓存
config/                 环境配置、提示词、规范登记
docs/                   PRD、竞品、架构、评测、路线图和审计
eval/                   本地回归集、评测器、脱敏 CI smoke
scripts/                摄入、解析、索引、查询和报告入口
src/ingestion/          PDF、OCR、条文解析
src/indexing/           SQLite、Chroma、BM25、嵌入
src/retrieval/          查询路由、精确/混合检索、重排
src/rag/                上下文、引用、回答保护和模型链
tests/                  核心单元与 API 测试
webui/                  Streamlit 检索工作台
```

## 产品文档

- [产品需求](docs/PRODUCT_REQUIREMENTS.md)
- [方案对比](docs/COMPETITIVE_ANALYSIS.md)
- [系统架构](docs/ARCHITECTURE.md)
- [评测设计](docs/EVALUATION.md)
- [脱敏评测摘要](docs/EVALUATION_RESULTS.md)
- [路线图](docs/ROADMAP.md)
- [项目审计](docs/PROJECT_AUDIT.md)

## 已知限制

- 当前回归集只有 10 条，无法衡量真实问题分布和大规模泛化。
- hash 嵌入适合离线可复现演示，不等于最优中文语义检索。
- 表格、公式、图示、跨条文推理和规范版本冲突处理仍有限。
- SQLite、Chroma 和 BM25 是独立存储，历史数据可能漂移；正式环境需要版本清单和原子重建。
- Streamlit 适合作品演示和内部工具，不是高并发企业前端。
- 没有 DeepSeek Key 时不会生成归纳结论，只展示检索摘要。

## 数据、版权与安全

- 只处理使用者合法取得并有权使用的规范文件。
- `*.pdf`、`*.zip`、`.env`、数据库、Chroma、OCR 页面、解析产物和报告均被 Git/Docker 忽略。
- MIT License 只覆盖仓库代码和原创文档，不覆盖建筑规范、规范正文或第三方模型。
- API Key 只通过环境变量注入，不写入镜像、配置示例或日志。

## Roadmap

下一步优先解决索引版本一致性、扩大专家复核评测、表格/附录解析和规范版本关系，而不是先做模型微调。详见 [ROADMAP](docs/ROADMAP.md)。

## License

代码采用 [MIT License](LICENSE)。建筑规范 PDF 和规范文本不属于本仓库许可证授权范围。
