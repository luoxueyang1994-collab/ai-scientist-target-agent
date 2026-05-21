# 项目文件说明

## 根目录

- `README.md`：交付说明，包含运行方式、架构、防幻觉策略。
- `.env.example`：环境变量示例，包含主模型、Reviewer 模型、文献验证 API 配置。
- `requirements.txt`：FastAPI、LangGraph 等依赖。

## app/

- `app/config.py`
  - 读取 `.env` 和环境变量。
  - 定义 planner/writer/reviewer 模型。
  - 定义文献验证 API 配置。

- `app/tool_factory.py`
  - Tool Factory 核心。
  - 包含 `ToolSpec`、`ToolRegistry`、`ToolExecutor`。
  - 用于统一注册、校验、执行工具。

- `app/tools.py`
  - 三个笔试要求的 mock tools：
    - `querygwasdata`
    - `query_expression_atlas`
    - `search_pubmed_literature`

- `app/literature_verify.py`
  - 文献真实性反查工具。
  - 支持 Europe PMC、NCBI PubMed、Crossref。

- `app/llm.py`
  - OpenAI-compatible API 调用。
  - `ModelRouter` 根据角色选择不同模型。

- `app/planner.py`
  - Research Planner。
  - 有 API key 时用模型生成工具计划。
  - 无 API key 时用本地 metadata scoring fallback，保证 demo 可跑。

- `app/report.py`
  - 报告生成节点。
  - 支持远程 writer 模型，也支持本地 fallback。

- `app/reviewer.py`
  - Reviewer 节点。
  - 程序化校验 + GPT-5.5 语义审查。

- `app/graph.py`
  - 工作流编排。
  - LangGraph 可用时使用 `StateGraph`。
  - Reviewer 不通过时回流到报告生成节点。

- `app/cli.py`
  - CLI 入口。
  - 可生成完整运行日志。

- `app/main.py`
  - FastAPI 入口。
  - 提供 `/api/evaluate` 和 `/health`。

- `app/rendering.py`
  - 控制台和 Markdown 日志渲染。

## data/

- `data/mock_bio_knowledge.json`
  - TP53 和 PCSK9 的 mock 生物学证据。
  - 包含 GWAS、表达谱、文献片段。

## static/

- `static/index.html`
- `static/styles.css`
- `static/app.js`

极简 Web Dashboard，用于展示 Agent Timeline、Tool Evidence、Reviewer 和 Final Report。

## docs/

- `PRODUCT_AND_API_RESEARCH.md`
  - 产品方案和 API 调研。

- `INTERVIEW_GUIDE.md`
  - 面试讲法。

- `TOOL_FACTORY_AND_REVIEWER_DESIGN.md`
  - Tool Factory 和多模型 Reviewer 设计。

- `PROJECT_WALKTHROUGH.md`
  - 当前文件结构说明。

