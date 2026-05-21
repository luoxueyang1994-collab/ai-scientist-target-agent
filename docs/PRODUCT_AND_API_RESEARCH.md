# AI Scientist 笔试产品方案与 API 调研

> 目标：用 Python 做出一个符合笔试要求的 Agent 后端 Demo，同时在面试展示中突出两个"证据真实性击穿点"：文献引用反查（Crossref / Europe PMC / NCBI）和 GPT-5.5 成药性推演。

## 1. 题目硬要求复核

笔试题的硬性要求可以拆成四类：

1. Python 后端应用
   - 形式可以是 CLI 或极简 FastAPI。
   - 重点不是前端，而是 AI Scientist 底层链路。

2. 三个模拟生物学工具
   - `querygwasdata(genesymbol)`：返回基因与疾病关联、P-value、表型。
   - `query_expression_atlas(gene_symbol)`：返回组织或单细胞表达谱。
   - `search_pubmed_literature(query)`：返回相关文献摘要。
   - 题目允许 mock JSON，但要求模型知道如何调用。

3. Agent 工作流编排
   - 不能写死 if-else 顺序调用工具。
   - 需要使用 LangGraph 等 Agent 框架。
   - Agent 根据用户任务自主决定工具调用顺序，并生成《靶点初评报告》。

4. Reviewer 护栏机制
   - 初稿必须交给 Reviewer Agent 或评估节点。
   - Reviewer 对照工具真实返回的 mock 数据，检查数据捏造和逻辑矛盾。
   - 如果发现幻觉，需要回流给主 Agent 重写，体现 Graph/状态机循环反馈。

交付物要求：

- `.env.example`
- 核心代码：Tools + Agent 编排逻辑
- `README.md`：运行说明、架构选型、防幻觉策略
- 运行日志或截图：展示 Agent 思考过程、工具调用参数、工具返回结果、Reviewer 审查过程

## 2. 产品定位

产品名：

`AI Scientist Target Evidence Agent`

一句话定位：

> 一个面向创新药 Target Discovery 阶段的 Python Agent Demo：Planner 用 GPT-5.5 自主规划工具调用，Tool Factory 统一执行 GWAS、表达谱、PubMed 文献工具，Druggability 节点用 GPT-5.5 分析蛋白序列自然存在概率和成药性评分，Writer 生成靶点初评报告，Reviewer 对照 Evidence Ledger 双层审查幻觉，不通过则回流重写。

产品不要做成"复杂药物研发全链路平台"，而要做成"全链路流程闭环 + 两个真实 API 击穿点"的面试 Demo。

策略：

- 全链路：用 mock tools 跑通 Target 初评流程（GWAS + 表达谱 + 文献）。
- 击穿点 1：文献真实性反查——Crossref → Europe PMC → NCBI 三级链式校验 PMID/DOI。
- 击穿点 2：GPT-5.5 成药性推演——分析蛋白序列自然存在概率 + 0-100 成药性评分 + 风险列表。

这样既满足题目要求，又能展示工程判断：真实工业系统不应该一上来接一堆不稳定外部服务，而是先把 Agent 状态机、证据结构、Reviewer 闭环做扎实，再在高风险环节接真实数据源。

## 3. 为什么选择文献真实性和成药性作为击穿点

### 文献反查

在医学/药物研发场景中，LLM 最容易出问题的地方之一是"编造引用"：

- 编造不存在的论文标题。
- 编造 DOI 或 PMID。
- 引用真实论文，但摘要内容和结论不匹配。

因此，文献工具设计成两层：

1. `search_pubmed_literature(query)`：题目要求的 mock RAG 工具，返回候选文献摘要。
2. `verify_literature_reference(identifier)`：真实 API 工具，用 PMID/DOI 通过 Crossref → Europe PMC → NCBI 三级链式反查文献元数据。
3. `search_crossref_literature(query)`：真实 API 工具，直接搜索 Crossref Works API 校验引用是否存在。

### GPT-5.5 成药性推演

成药性推演不是简单的规则打分，而是让 GPT-5.5 结合 Evidence Ledger 做多维度推理：

- 蛋白序列自然存在概率（含氨基酸字母表合法性、长度合理性校验）
- 疾病特异性成药性评分（0-100）
- 关键风险列表（肿瘤安全性、心脏毒性、肝脏毒性等）
- 推荐的下一步验证实验

面试时可以说：

> 题目要求三个 mock 工具，但我认为引用真实性和成药性逻辑是医学 Agent 的两个高风险点。所以我在文献环节接了 Crossref 做引用反查，在成药性环节接了 GPT-5.5 做蛋白序列分析。这两个 API 是真实调用的，不是 mock。

## 4. 当前架构

```text
User Task
  |
  v
Research Planner (GPT-5.5)
  |-- 读任务 + 工具说明书，自主规划 tool_calls
  v
Tool Executor (Tool Factory)
  |-- querygwasdata (mock)
  |-- query_expression_atlas (mock)
  |-- search_pubmed_literature (mock)
  |-- verify_literature_reference (真实 API)
  |-- search_crossref_literature (真实 API)
  v
Evidence Ledger
  |
  v
Druggability Inference (GPT-5.5)
  |-- 蛋白序列自然存在概率
  |-- 成药性评分 (0-100)
  |-- 关键风险分析
  v
Report Writer (GPT-5.5)
  |
  v
Reviewer Agent (GPT-5.5)
  |-- 第一层：程序化硬规则检查
  |-- 第二层：GPT-5.5 语义审查
  +-- pass --> Final Report
  +-- fail --> Revision Feedback --> Report Writer
```

核心设计点：

- Tool Factory 装饰器注册，工具可替换、可扩展。
- Evidence Ledger 保存所有工具调用参数、返回数据、证据 id、耗时。
- Writer 只能基于 Evidence Ledger 写报告。
- Reviewer 双层审查：程序化硬规则 + GPT-5.5 语义审查。
- 条件边控制 Reviewer 通过或回流。
- LangGraph 不可用时有同构 while True 循环 fallback。

## 5. 实际文件结构

```text
ai-scientist-target-agent/
  app/
    main.py                 # FastAPI 入口
    cli.py                  # CLI 入口，用于生成完整运行日志
    graph.py                # LangGraph 节点和条件边
    state.py                # TargetState TypedDict
    config.py               # Settings dataclass + .env 加载
    tools.py                # 三个 mock tools + build_default_registry
    tool_factory.py         # ToolSpec / ToolRegistry / ToolExecutor
    planner.py              # Research Planner (GPT-5.5 + 本地 fallback)
    druggability.py         # GPT-5.5 成药性推演
    report.py               # Report Writer (GPT-5.5 + 本地 fallback)
    reviewer.py             # Reviewer 双层审查
    literature_verify.py    # 真实文献 API 反查工具
    llm.py                  # OpenAI-compatible 客户端 + ModelRouter
    rendering.py            # 控制台和 Markdown 日志渲染
    logging_utils.py        # trace 记录工具
  api/
    index.py                # Vercel serverless 入口
  data/
    mock_bio_knowledge.json # TP53 和 PCSK9 的 mock 数据
  docs/
    PRODUCT_AND_API_RESEARCH.md
    INTERVIEW_GUIDE.md
    PROJECT_WALKTHROUGH.md
    TOOL_FACTORY_AND_REVIEWER_DESIGN.md
  static/
    index.html              # 极简 Web Dashboard
    styles.css
    app.js
  tests/
    test_core.py            # 核心工作流测试
  vercel.json               # Vercel 部署配置
  .env.example
  README.md
  requirements.txt
```

## 6. 外部 API

### 6.1 Crossref REST API（免费，无需 API key）

- DOI 元数据反查，验证引用是否存在
- `https://api.crossref.org/works/{doi}`
- 可选 mailto 参数遵循 polite pool

### 6.2 Europe PMC REST API（免费）

- PMID/DOI 搜索，获取标题、摘要、期刊、年份
- `https://www.ebi.ac.uk/europepmc/webservices/rest`
- 作为 Crossref 之后的第二级验证

### 6.3 NCBI E-utilities / PubMed（免费，可选 API key）

- PMID 反查标题、摘要、期刊
- `esearch.fcgi` / `efetch.fcgi`
- 作为第三级验证

### 6.4 Evolink GPT-5.5 API

- OpenAI 兼容格式，`https://direct.evolink.ai/v1/chat/completions`
- 全部 4 个节点均使用 GPT-5.5（planner / writer / reviewer / druggability）

### 6.5 后续可扩展的 API

- GWAS Catalog REST API — 替换 mock GWAS
- Open Targets Platform GraphQL — 靶点-疾病关联
- GTEx / HPA — 替换 mock 表达谱
- Semantic Scholar — 补充引用验证

## 7. 第一版实现取舍

已实现：

- Python CLI + FastAPI API
- LangGraph 工作流 + 本地状态机 fallback
- 三个 mock tools + 两个真实 API 工具
- Tool Factory（装饰器注册 + 自动校验）
- Evidence Ledger（全量证据入账）
- GPT-5.5 成药性推演（蛋白序列分析 + 成药性评分）
- Reviewer 双层护栏 + 回流重写
- Vercel 部署配置
- 完整运行日志

暂未实现：

- 真实 GWAS / 表达谱数据库接入
- 完整专利检索
- 复杂前端框架

原因：这些功能会扩展产品边界，但不直接服务笔试题核心。面试中更应该展示会控制范围，先把 Agent 架构和证据闭环做稳定。

## 8. .env.example 实际内容

```env
# General LLM endpoint for planner/writer
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://api.openai.com/v1

# GPT-5.5 endpoint for high-risk reasoning nodes
GPT55_API_KEY=your_gpt55_key_here
GPT55_BASE_URL=https://direct.evolink.ai/v1

# Use gpt-5.5 for all four nodes
PLANNER_MODEL=gpt-5.5
WRITER_MODEL=gpt-5.5
REVIEWER_MODEL=gpt-5.5
DRUGGABILITY_MODEL=gpt-5.5

# App behavior
APP_ENV=development
LOG_LEVEL=INFO
MAX_REVIEW_LOOPS=2
ENABLE_HALLUCINATION_DEMO=false

# Real literature reference verification
ENABLE_LITERATURE_VERIFICATION=true
LITERATURE_VERIFY_TIMEOUT_SECONDS=8
NCBI_API_KEY=
NCBI_TOOL=ai_scientist_target_agent
NCBI_EMAIL=your_email@example.com
EUROPE_PMC_BASE_URL=https://www.ebi.ac.uk/europepmc/webservices/rest
CROSSREF_MAILTO=your_email@example.com
SEMANTIC_SCHOLAR_API_KEY=

# Optional future extension
RESEND_API_KEY=
```

## 9. 验收标准

一条命令能跑通：

```bash
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" --show-trace
```

日志必须清晰展示：

- Planner 自主规划的工具调用列表（GPT-5.5 remote_plan）
- 所有 tool call 参数和返回 JSON
- 文献验证 API 的查询和结果（如启用）
- GPT-5.5 成药性推演（used_remote_model=True）
- Writer 生成的初稿报告（GPT-5.5 remote_report）
- Reviewer 结构化审查 JSON（GPT-5.5 remote_check）
- 如发现幻觉，回流重写
- 最终报告

Web/API 验收：

```bash
uvicorn app.main:app --reload
```

提供接口：

- `POST /api/evaluate`
- `GET /api/runs/{run_id}`
- `GET /health`
