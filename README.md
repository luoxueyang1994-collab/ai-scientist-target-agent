# AI Scientist Target Evidence Agent

一个面向创新药 Target Discovery 阶段的 Python Agent Demo。

它不是把三个工具按顺序写死，而是把 GWAS、表达谱、PubMed 文献检索注册进 `Tool Factory`，由 Agent 生成研究计划并执行。初稿报告会进入 Reviewer 节点，Reviewer 对照 Evidence Ledger 检查幻觉、数据矛盾和过度推断；如果不通过，Graph 会回流重写。

本项目的展示重点：

- **Tool Factory**：工具易注册、易维护、易替换，mock 数据未来可替换成真实数据库。
- **Evidence Ledger**：所有工具调用参数和返回值都进入证据台账。
- **多模型护栏**：Planner/Writer 用轻量模型，Reviewer 默认使用 `gpt-5.5` 做逻辑和幻觉审查。
- **文献真实性反查**：mock 文献检索之外，额外提供 `verify_literature_reference`，可通过 Europe PMC / NCBI PubMed / Crossref 校验 PMID/DOI。

## 快速运行

建议 Python 3.11+。

```bash
pip install -r requirements.txt
copy .env.example .env
```

如果暂时没有模型 API key，也可以跑离线 fallback：

```bash
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" --no-live-literature-verify --show-trace
```

演示 Reviewer 抓幻觉和回流：

```bash
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" --inject-hallucination --no-live-literature-verify --show-trace --save-log logs/sample_run_tp53.md
```

如果要让 GPT-5.5 评估一个 AI 生成蛋白序列在自然界真实存在的概率：

```bash
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" --candidate-protein-sequence "MEEPQSDPSVEPPLSQETFSDLWKLLPEN"
```

启动 API / Web：

```bash
uvicorn app.main:app --reload
```

打开：

```text
http://127.0.0.1:8000
```

## Vercel 部署

项目已包含 `api/index.py` 和 `vercel.json`，可以用 Vercel Python Serverless 部署 FastAPI。

部署时在 Vercel 环境变量中配置：

```env
GPT55_API_KEY=your_gpt55_key_here
GPT55_BASE_URL=https://direct.evolink.ai/v1
REVIEWER_MODEL=gpt-5.5
DRUGGABILITY_MODEL=gpt-5.5
ENABLE_LITERATURE_VERIFICATION=true
CROSSREF_MAILTO=your_email@example.com
```

Crossref 不需要 API key。`CROSSREF_MAILTO` 不是强制项，但建议填写，方便遵循 Crossref polite pool 使用习惯。

## API

```text
GET  /health
POST /api/evaluate
GET  /api/runs/{run_id}
```

请求示例：

```json
{
  "task": "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性",
  "inject_hallucination": true,
  "enable_literature_verification": true
}
```

## 架构

```text
User Task
  -> Research Planner
  -> Tool Factory / Tool Executor
  -> Evidence Ledger
  -> Report Writer
  -> Reviewer Agent (gpt-5.5)
  -> pass: Final Report
  -> fail: Revision Feedback -> Report Writer
```

`LangGraph` 可用时，工作流使用条件边表达 Reviewer pass/fail 后的状态流转。为了方便离线演示，代码也提供了同构的本地状态机 fallback。

## 工具体系

三个题目要求的 mock tools：

- `querygwasdata(genesymbol)`
- `query_expression_atlas(gene_symbol)`
- `search_pubmed_literature(query)`

加分 guardrail tool：

- `verify_literature_reference(identifier, expected_title="")`
- `search_crossref_literature(query, rows=3)`

工具都通过 `ToolSpec` 注册，包含：

- name
- description
- input schema
- output schema
- tags
- version
- risk_level
- implementation

Agent 看到的是统一工具协议，不关心底层是 mock JSON、真实 HTTP API，还是未来内部数据库。

## 防幻觉策略

这个 Demo 不只靠 prompt 说“不要幻觉”，而是做了工程护栏：

- **Evidence-grounded generation**：报告必须基于 Evidence Ledger。
- **Structured review**：Reviewer 输出结构化 JSON，包括 claim、evidence_id、severity、suggested_fix。
- **Programmatic checks**：表达量高低、P-value 过度夸大、引用验证状态等硬规则先程序化检查。
- **Strong reviewer model**：Reviewer 默认路由到 `gpt-5.5`，主 Agent/Writer 可用更便宜模型。
- **Fail-closed**：Reviewer 不通过时不会直接 finalize，而是回流重写；达到最大轮次后标记为 `needs_human_review`。

## 工业化扩展

当前 mock tools 可以替换为：

- GWAS：GWAS Catalog、Open Targets Genetics
- 表达谱：GTEx、TCGA、Human Protein Atlas、单细胞内部库
- 文献：PubMed / PMC RAG、Europe PMC、Semantic Scholar
- 成药性：Open Targets Platform、ChEMBL、DrugBank、DepMap

替换时主要改工具内部实现，不需要重写 Graph 和 Reviewer。

## 文档

- `docs/PRODUCT_AND_API_RESEARCH.md`：产品方案和 API 调研。
- `docs/INTERVIEW_GUIDE.md`：面试展示话术。
- `docs/PROJECT_WALKTHROUGH.md`：文件结构说明。
- `docs/TOOL_FACTORY_AND_REVIEWER_DESIGN.md`：Tool Factory 和多模型 Reviewer 设计。
