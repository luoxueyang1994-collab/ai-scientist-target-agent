# 项目文件说明

## 根目录

- `README.md`：交付说明，包含运行方式、架构选型、防幻觉策略。
- `.env.example`：环境变量示例，包含 Planner/Writer/Reviewer/Druggability 模型配置，文献验证 API 配置。
- `requirements.txt`：fastapi、uvicorn、langgraph、langchain-core、pydantic。
- `vercel.json`：Vercel serverless 部署配置。

## app/

- `app/config.py`
  - 读取 `.env` 和环境变量。
  - 定义 `Settings` dataclass，包含所有模型 endpoint、API key、文献验证配置。
  - `_load_dotenv()` 手动解析 .env 文件，`_bool_env()` 处理布尔型环境变量。

- `app/tool_factory.py`
  - Tool Factory 核心。
  - `ToolSpec`：工具说明书（name / description / input_schema / output_schema / tags / version / risk_level / implementation）。
  - `ToolRegistry`：工具注册表，装饰器模式注册，`describe_for_agent()` 生成 Planner 可见的工具协议列表。
  - `ToolExecutor`：执行器，自动校验输入参数和输出结构，记录耗时和错误。
  - `ToolExecution`：统一返回结构（call_id / tool_name / arguments / ok / result / error / latency_ms）。

- `app/tools.py`
  - 三个笔试要求的 mock tools，通过 `@registry.register(ToolSpec(...))` 注册：
    - `querygwasdata(genesymbol)`
    - `query_expression_atlas(gene_symbol)`
    - `search_pubmed_literature(query)`
  - `build_default_registry()` 返回注册好工具的 ToolRegistry 实例。

- `app/literature_verify.py`
  - 两个真实 API 文献工具：
    - `verify_literature_reference(identifier, expected_title)`
    - `search_crossref_literature(query, rows)`
  - `verify_literature_reference` 采用三级链式校验：
    1. Crossref — DOI 元数据反查
    2. Europe PMC — PMID/DOI 搜索
    3. NCBI PubMed E-utilities — PMID 反查
  - 任一验证器返回 verified=True 即成功。

- `app/llm.py`
  - `OpenAICompatibleClient`：纯 urllib 实现的 OpenAI 兼容 HTTP 客户端。
  - `ModelRouter`：按角色（planner / writer / reviewer / druggability）路由到不同模型和 endpoint。
  - `parse_json_object()` / `parse_json_array()`：从 LLM 文本回复中提取 JSON。

- `app/planner.py`
  - `ResearchPlanner`：读取任务和工具列表，生成研究计划。
  - 远程路径：GPT-5.5 自主决定调用哪些工具、什么顺序。
  - 本地 fallback：基于关键词元数据评分排序，保证无 API key 时 demo 可跑。
  - `extract_gene_symbol()` / `extract_disease_area()`：从中文或英文任务中提取基因和疾病。

- `app/druggability.py`
  - `infer_druggability_and_natural_existence()`：GPT-5.5 成药性推演。
  - 远程路径：GPT-5.5 分析蛋白序列自然存在概率 + 成药性评分 + 风险列表。
  - 本地 fallback：基于 evidence ledger 的规则推断 + 氨基酸字母表合法性检查。

- `app/report.py`
  - `write_report()`：基于 Evidence Ledger 和 Druggability 评估生成靶点初评报告。
  - 远程路径：GPT-5.5 写中文分诊报告。
  - 本地 fallback：拼接 Evidence Ledger 生成结构化的 Markdown 报告。
  - 幻觉注入逻辑：`--inject-hallucination` 时第一轮 draft 故意写高心脏表达。

- `app/reviewer.py`
  - `review_report()`：双层审查。
  - 第一层 `_programmatic_checks()`：硬规则（表达 mismatch / P-value 夸大 / 引用不在台账 / 文献未验证）。
  - 第二层 `_remote_reviewer_check()`：GPT-5.5 语义审查，输出结构化 JSON。
  - `_dedupe_issues()`：去重。

- `app/graph.py`
  - `TargetEvaluationWorkflow`：LangGraph 8 节点工作流。
  - 节点：research → druggability_inference → write_report → review → prepare_revision / finalize。
  - 条件边：review 根据 passed 分流到 finalize 或 prepare_revision。
  - `_run_without_langgraph()`：LangGraph 不可用时的同构 while True 循环 fallback。
  - `_verify_literature_from_evidence()`：文献真实性反查策略。

- `app/state.py`
  - `TargetState` TypedDict：run_id / task / status / research_plan / tool_calls / evidence / draft_report / final_report / review / druggability_assessment / trace 等。

- `app/cli.py`
  - CLI 入口，argparse 参数解析。
  - 支持 --show-trace / --inject-hallucination / --no-live-literature-verify / --save-log / --candidate-protein-sequence。

- `app/main.py`
  - FastAPI 入口。
  - `POST /api/evaluate`、`GET /api/runs/{run_id}`、`GET /health`。
  - 根路径重定向到 `/static/index.html`。

- `app/rendering.py`
  - `render_console_summary()`：控制台输出。
  - `render_run_markdown()`：Markdown 日志渲染。

- `app/logging_utils.py`
  - `append_trace()`：结构化 trace 事件记录，带时间戳。

## api/

- `api/index.py`：Vercel serverless 入口，`from app.main import app`。

## data/

- `data/mock_bio_knowledge.json`
  - TP53 和 PCSK9 的 mock 生物学证据。
  - 每个基因包含 gwas（关联证据）、expression（表达谱）、literature（文献片段）。

## static/

- `static/index.html`：极简 Web Dashboard，五个展示面板。
- `static/styles.css`：样式。
- `static/app.js`：前端 JS，调用 `/api/evaluate` 并渲染各面板。

## docs/

- `PRODUCT_AND_API_RESEARCH.md`：产品方案和 API 调研。
- `INTERVIEW_GUIDE.md`：面试展示话术与追问准备。
- `TOOL_FACTORY_AND_REVIEWER_DESIGN.md`：Tool Factory 和多模型 Reviewer 设计深度解析。
- `PROJECT_WALKTHROUGH.md`：当前文件（本文件）。

## logs/

- `logs/sample_run_tp53_demo.md`：幻觉注入演示的完整运行日志（1131 行），包含 Planner 决策、工具调用、GPT-5.5 成药性推演、Reviewer 抓幻觉并回流的全过程。

## tests/

- `tests/test_core.py`：2 个单元测试——工具注册完整性验证、Reviewer 抓幻觉回流验证。
