# AI Scientist Target Evidence Agent

一个面向创新药 Target Discovery 阶段的 Python Agent Demo。

它不是把三个工具按顺序写死，而是把 GWAS、表达谱、PubMed 文献检索注册进 `Tool Factory`，由 Agent 生成研究计划并执行。初稿报告会进入 Reviewer 节点，Reviewer 对照 Evidence Ledger 检查幻觉、数据矛盾和过度推断；如果不通过，Graph 会回流重写。

本项目的展示重点：

- **Tool Factory**：工具易注册、易维护、易替换，mock 数据未来可替换成真实数据库。
- **Evidence Ledger**：所有工具调用参数和返回值都进入证据台账。
- **多模型护栏**：Planner / Writer / Reviewer / Druggability 四个节点全部由 GPT-5.5 驱动，Reviewer 做逻辑和幻觉审查。
- **文献真实性反查**：mock 文献检索之外，额外提供 `verify_literature_reference`，可通过 Europe PMC / NCBI PubMed / Crossref 校验 PMID/DOI。

## 快速运行

建议 Python 3.11+。

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 创建环境变量
cp .env.example .env
# 编辑 .env，填入 API key（GPT-5.5 通过 Evolink API，Crossref 免费无需 key）

# 3. CLI 运行
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性"

# 4. 演示 Reviewer 抓幻觉和回流
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" \
  --inject-hallucination --no-live-literature-verify --show-trace

# 5. 演示 GPT-5.5 评估 AI 生成蛋白序列的自然存在概率
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" \
  --candidate-protein-sequence "MEEPQSDPSVEPPLSQETFSDLWKLLPEN"

# 6. 启动 API / Web
uvicorn app.main:app --reload
# 打开 http://127.0.0.1:8000
```

## Vercel 部署

项目已包含 `api/index.py` 和 `vercel.json`，可以用 Vercel Python Serverless 部署 FastAPI。

部署时在 Vercel 环境变量中配置：

```env
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://direct.evolink.ai/v1
GPT55_API_KEY=your_api_key_here
GPT55_BASE_URL=https://direct.evolink.ai/v1
PLANNER_MODEL=gpt-5.5
WRITER_MODEL=gpt-5.5
REVIEWER_MODEL=gpt-5.5
DRUGGABILITY_MODEL=gpt-5.5
ENABLE_LITERATURE_VERIFICATION=true
CROSSREF_MAILTO=your_email@example.com
```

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
  "enable_literature_verification": true,
  "candidate_protein_sequence": ""
}
```

## 架构选型

### 编排框架：LangGraph

使用 **LangGraph** 的 `StateGraph` 编排 Agent 工作流，理由：

1. **条件边 (Conditional Edges)**：Reviewer 审查后根据结果分流——pass 进 finalize，fail 进 revision → Writer 重写。这是"红蓝对抗/裁判机制"的核心工程表达，if-else 代码无法优雅地表达这种循环回流。
2. **显式状态机**：`TargetState` (TypedDict) 贯穿全流程——task → research_plan → evidence → draft_report → review → final_report，每一步可审计、可回溯。
3. **节点解耦**：research / druggability / write_report / review / finalize 各自独立，新增节点不影响已有逻辑。
4. **离线兼容**：`langgraph` 不可用时自动降级为同构的本地 `while True` 循环状态机。

### 工具定义：Tool Factory

Tool 通过 `ToolSpec` 注册，包含 name / description / input_schema / output_schema / tags / version / risk_level / implementation。

```python
@registry.register(ToolSpec(
    name="querygwasdata",
    description="Query mock GWAS-like evidence...",
    input_schema={...},
    output_schema={...},
    tags=("gwas", "genetics"),
    risk_level="medium",
    implementation="mock",
))
def querygwasdata(genesymbol: str): ...
```

Agent (Planner) 通过 `registry.describe_for_agent()` 拿到所有工具的统一协议描述，不感知底层是 mock JSON 还是真实数据库 API。替换工具只需改 implementation 字段和函数体，Graph / Reviewer / Planner 不用动。

### 多模型路由

`ModelRouter` 按角色分配模型和 endpoint：

| 角色 | 模型 | Endpoint |
|------|------|----------|
| Planner | GPT-5.5 | Evolink |
| Writer | GPT-5.5 | Evolink |
| Reviewer | GPT-5.5 | Evolink |
| Druggability | GPT-5.5 | Evolink |

当前 Demo 中四个节点统一使用 GPT-5.5。在真实工业化管线中，Planner/Writer 可切换到更便宜的模型（如 gpt-4o-mini），Reviewer/Druggability 保留强模型做护栏。

### 架构图

```text
User Task
  -> Research Planner (GPT-5.5 自主规划工具调用)
  -> Tool Factory / Tool Executor (统一工具协议)
  -> Evidence Ledger (工具参数+返回值全量入账)
  -> Druggability Inference (GPT-5.5 蛋白序列自然存在概率 + 成药性评分)
  -> Report Writer (GPT-5.5 基于 Evidence Ledger 生成报告)
  -> Reviewer Agent (GPT-5.5 双层审查)
     -> pass: Final Report
     -> fail: Revision Feedback -> Report Writer (回流重写)
```

## 防幻觉策略思考

### 本 Demo 中的实现

**双层护栏，不只是 prompt 说"不要幻觉"：**

**第一层 — 程序化硬规则检查**（[reviewer.py](app/reviewer.py) `_programmatic_checks`）：
- 心脏表达 mismatch：工具返回 `low_to_moderate`，报告却写 `high` → 直接标记为 `data_mismatch`，severity=high
- P-value 过度夸大：GWAS 数据是 moderate 但报告声称 strong causal → 标记为 `overstatement`
- 引用不在台账中：报告引用的 evidence_id 在 Evidence Ledger 中不存在 → 标记为 `citation_not_in_ledger`
- 文献未通过 PMID/DOI 反查：调用 Crossref / Europe PMC / NCBI 校验参考文献真实性 → 未通过标记为 `unverified_reference`

**第二层 — GPT-5.5 语义审查**（`_remote_reviewer_check`）：
- 输入：任务 + 草稿报告 + Evidence Ledger + 成药性评估
- 输出：结构化 JSON `{passed, issues: [{type, severity, claim, evidence_id, evidence, suggested_fix}]}`
- 审查维度：claim-evidence alignment，不允许引入外部知识

**Fail-closed 回流机制**：
- Reviewer 不通过 → Graph 条件边路由到 `prepare_revision` → `write_report` 重写
- 最多回流 2 次（`MAX_REVIEW_LOOPS`），达到上限后标记 `needs_human_review`，不强推不确定的报告

### 真实工业化管线中的优化方向

1. **真实数据源替换**：GWAS → GWAS Catalog / Open Targets Genetics；表达谱 → GTEx / HPA / 单细胞内部库；文献 → PubMed RAG + Semantic Scholar；成药性 → ChEMBL / DrugBank / Open Targets Platform
2. **证据权重打分**：不同来源的证据赋予不同可信度权重（临床试验 > 高质量遗传学 > 文献综述 > 预印本），Reviewer 审查时参考权重判断
3. **多 Reviewer 仲裁**：引入 2-3 个独立 Reviewer（不同模型或不同 prompt 策略），多数投票决定 pass/fail
4. **证据溯源链**：每条 claim 不仅标注 evidence_id，还要追溯原始数据源、查询时间、数据版本，支持合规审计
5. **领域知识图谱约束**：将已知的生物学关系（基因-疾病-通路）作为硬约束注入 Reviewer，防止 LLM 编造看起来合理但实际错误的关系
6. **人机协同接口**：`needs_human_review` 状态下生成结构化的待审核问题清单，领域专家可以直接在对应 claim 上标注 accept/reject/edit

## 工具体系

三个题目要求的 mock tools：

- `querygwasdata(genesymbol)`
- `query_expression_atlas(gene_symbol)`
- `search_pubmed_literature(query)`

加分 guardrail tools：

- `verify_literature_reference(identifier, expected_title="")` — 真实 API，通过 Europe PMC / NCBI PubMed / Crossref 三级链式校验
- `search_crossref_literature(query, rows=3)` — 真实 API，Crossref Works API 文献检索

工具都通过 `ToolSpec` 注册，包含 name / description / input_schema / output_schema / tags / version / risk_level / implementation。Agent 看到的是统一工具协议。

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
