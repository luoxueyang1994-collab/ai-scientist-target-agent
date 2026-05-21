# AI Scientist 笔试产品方案与 API 调研

> 目标：用 Python 做出一个符合笔试要求的 Agent 后端 Demo，同时在面试展示中突出一个“证据真实性击穿点”：文献引用不能只由 LLM 编出来，必须能够通过真实文献 API 反查 PMID/DOI/标题/摘要元数据。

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
   - 需要使用 LangGraph、AutoGen、OpenClaw 等 Agent 框架。
   - Agent 根据用户任务自主决定工具调用顺序，并生成《靶点初评报告》。

4. Reviewer 护栏机制
   - 初稿必须交给 Reviewer Agent 或评估节点。
   - Reviewer 对照工具真实返回的 mock 数据，检查数据捏造和逻辑矛盾。
   - 如果发现幻觉，需要回流给主 Agent 重写，体现 Graph/状态机循环反馈。

交付物要求：

- `.env.example`
- 核心代码：Tools + Agent 编排逻辑
- `README.md`：运行说明、架构选型、防幻觉策略
- 运行日志或截图：展示 Agent 思考过程摘要、工具调用参数、工具返回结果、Reviewer 审查过程

## 2. 产品定位

建议产品名：

`AI Scientist Target Evidence Agent`

一句话定位：

> 一个面向创新药 Target Discovery 阶段的 Python Agent Demo：主 Agent 自主调用 GWAS、表达谱、PubMed 文献工具形成靶点初评报告，Reviewer Agent 对照证据台账审查幻觉，并在发现矛盾时触发重写。

产品不要做成“复杂药物研发全链路平台”，而要做成“全链路流程闭环 + 单点证据击穿”的面试 Demo。

推荐策略：

- 全链路：用 mock tools 跑通 Target 初评流程。
- 单点击穿：在文献检索环节接真实 API，验证引用真实性。

这样既满足题目要求，又能展示工程判断：真实工业系统不应该一上来接一堆不稳定外部服务，而是先把 Agent 状态机、证据结构、Reviewer 闭环做扎实，再在高风险环节接真实数据源。

## 3. 为什么选择文献真实性作为单点击穿

在医学/药物研发场景中，LLM 最容易出问题的地方之一是“编造引用”：

- 编造不存在的论文标题。
- 编造 DOI 或 PMID。
- 引用真实论文，但摘要内容和结论不匹配。
- 把肿瘤领域证据迁移到心血管疾病，造成过度推断。

因此，文献工具可以设计成两层：

1. `search_pubmed_literature(query)`：题目要求的 mock RAG 工具，返回候选文献摘要。
2. `verify_literature_reference(identifier)`：加分项真实 API 工具，用 PMID/DOI/title 反查文献元数据。

注意：第二个工具是增强项，不替代题目要求的三个 mock 工具。面试时可以说：

> 题目要求 PubMed 检索可以 mock，但我认为引用真实性是医学 Agent 的高风险点，所以我额外设计了一个 Literature Verification 层。它不让模型凭空生成参考文献，而是把 PMID/DOI 交给 NCBI、Europe PMC、Crossref 或 Semantic Scholar 反查。

## 4. 推荐架构

```text
User Task
  |
  v
LangGraph State
  |
  v
Research Agent
  |-- tool call: querygwasdata
  |-- tool call: query_expression_atlas
  |-- tool call: search_pubmed_literature
  |-- optional tool call: verify_literature_reference
  v
Evidence Ledger
  |
  v
Report Writer Agent
  |
  v
Reviewer Agent
  |
  +-- pass --> Final Report
  |
  +-- fail --> Revision Feedback --> Report Writer Agent
```

核心设计点：

- Tools 层只负责取证据，不负责最终判断。
- Evidence Ledger 保存所有工具调用参数、返回数据、证据 id。
- Report Writer 只能基于 Evidence Ledger 写报告。
- Reviewer 只对照 Evidence Ledger 审查报告，不重新自由发挥。
- Conditional Edge 控制 Reviewer 通过或回流。

## 5. 文件结构建议

```text
ai-scientist-target-agent/
  app/
    main.py                 # FastAPI 入口
    cli.py                  # CLI 入口，用于生成完整运行日志
    graph.py                # LangGraph 节点和状态流转
    state.py                # Pydantic 状态结构：任务、证据、草稿、审查结果
    tools.py                # 三个题目要求的 mock tools
    literature_verify.py    # 加分项：真实文献 API 反查
    reviewer.py             # Reviewer Agent 与程序化校验
    report.py               # 报告生成与修订 prompt
    llm.py                  # OpenAI-compatible 模型配置
    logging_utils.py        # 工具调用和 Reviewer 日志
  data/
    mock_bio_knowledge.json # TP53 等 mock 数据
  docs/
    PRODUCT_AND_API_RESEARCH.md
    INTERVIEW_GUIDE.md
    PROJECT_WALKTHROUGH.md
    AI_CODING_WORKFLOW.md
  logs/
    sample_run_tp53.md
  static/
    index.html              # 可选：极简展示页面
    styles.css
    app.js
  tests/
    test_tools.py
    test_literature_verify.py
    test_reviewer.py
  .env.example
  README.md
  requirements.txt
```

## 6. 推荐外部 API 调研

### 6.1 NCBI E-utilities / PubMed

适用场景：

- PubMed 文献搜索。
- PMID 反查标题、摘要、期刊、作者。
- DOI 与 PMID 互相验证时的核心数据源之一。

推荐用途：

- `esearch.fcgi?db=pubmed&term=...`：检索 PubMed ID。
- `efetch.fcgi?db=pubmed&id=...&retmode=xml`：拉取文献详情和摘要。
- `esummary.fcgi?db=pubmed&id=...&retmode=json`：拉取文献摘要元数据。

优点：

- 官方、权威，和 PubMed 直接相关。
- 非常适合面试中讲“我对医学引用做了源头反查”。

注意点：

- 无 API key 默认请求频率较低。
- NCBI 推荐带 `tool` 和 `email` 参数。
- PubMed 摘要可能有版权约束，Demo 中应只存储短摘要或摘要片段。

推荐 `.env.example`：

```env
NCBI_API_KEY=
NCBI_TOOL=ai_scientist_target_agent
NCBI_EMAIL=your_email@example.com
```

官方资料：

- NCBI E-utilities 是 Entrez 系统的公共 API，可访问 PubMed、PMC、Gene 等数据库。
- NCBI 文档说明无 API key 时不要超过每秒 3 次请求；带 API key 默认可到每秒 10 次。

### 6.2 Europe PMC REST API

适用场景：

- 用 PMID/DOI 搜索文献。
- 获取 title、abstractText、journalTitle、pubYear、doi、pmid、pmcid。
- 可作为 PubMed 之外的交叉验证来源。

推荐用途：

- 根据 DOI 反查 PMID。
- 根据 PMID 反查 DOI 和摘要。
- 搜索 `TP53 cardiovascular disease` 相关文献。

优点：

- 生物医学文献友好。
- JSON 返回比较适合 Python 直接处理。
- 适合做“第二来源验证”。

注意点：

- 个别字段缺失是正常情况。
- 全文不一定开放。

推荐 `.env.example`：

```env
EUROPE_PMC_BASE_URL=https://www.ebi.ac.uk/europepmc/webservices/rest
```

### 6.3 Crossref REST API

适用场景：

- DOI 元数据反查。
- 期刊、标题、作者、发布日期、引用关系元数据。

推荐用途：

- 当报告中出现 DOI 时，通过 Crossref 检查 DOI 是否存在。
- 与 PubMed/Europe PMC 的标题、期刊、年份做一致性比对。

优点：

- 开放、无需注册即可访问。
- DOI 覆盖面广，适合校验“引用是否存在”。

局限：

- Crossref 是通用学术元数据，不是生物医学专用数据库。
- 不一定有 PubMed PMID。

推荐 `.env.example`：

```env
CROSSREF_MAILTO=your_email@example.com
```

官方资料：

- Crossref REST API 暴露成员和可信来源提供的学术元数据，支持 DOI 检索，返回 JSON。

### 6.4 Semantic Scholar Academic Graph API

适用场景：

- 论文搜索。
- 论文详情查询。
- 引用次数、参考文献、相关论文、开放 PDF 元数据。

推荐用途：

- 做文献 ranking 或 citationCount 补充。
- 用 DOI/Corpus ID 查 abstract、citationCount、referenceCount。

优点：

- 返回字段丰富。
- 对引用网络和相关论文比较友好。

局限：

- 免费 API 有频率限制。
- 医学权威性不如 PubMed，适合作补充，不适合作唯一真相源。

推荐 `.env.example`：

```env
SEMANTIC_SCHOLAR_API_KEY=
```

官方资料：

- Academic Graph API 可返回 paper、author、citation、reference 详情。
- Paper details endpoint 支持按 paper id 查询，并用 `fields` 参数选择返回 title、year、abstract、citationCount 等。

### 6.5 GWAS Catalog REST API

适用场景：

- 真实替换 `querygwasdata`。
- 查询 SNP、trait、p-value、mapped gene、study。

推荐用途：

- 未来从 mock GWAS 数据升级到真实 GWAS Catalog。

优点：

- NHGRI-EBI 官方 GWAS Catalog。
- 和题目中“GWAS 数据库”高度贴合。

局限：

- 真实 GWAS 查询涉及 trait ontology、variant/gene mapping、study interpretation，短期 Demo 不建议完全展开。

官方资料：

- GWAS Catalog REST API 文档说明它可用于科学 pipeline、脚本、Web 应用等。

### 6.6 Open Targets Platform GraphQL API

适用场景：

- 靶点-疾病关联。
- target、disease、drug、association 查询。
- 成药性和转化医学证据聚合。

推荐用途：

- 未来替换部分 GWAS 和 druggability 逻辑。
- 做真实 Target Discovery 工业升级方向。

优点：

- 专门服务靶点发现和优先级排序。
- GraphQL 可以按需取字段，适合 Agent tool schema。

局限：

- 需要理解 EFO disease id、Ensembl target id 等实体映射。
- 比 PubMed 反查更复杂，不适合作第一期单点击穿。

官方资料：

- Open Targets Platform GraphQL API 支持 target、disease/phenotype、drug 和 target-disease association 查询。

### 6.7 GTEx / Expression 数据

适用场景：

- 真实替换 `query_expression_atlas`。
- 查询正常组织表达量，辅助安全性风险判断。

推荐用途：

- 后续升级表达谱工具。
- 用于判断心脏、肝脏等关键组织的 on-target toxicity 风险。

注意点：

- GTEx 真实数据格式和下载量较大。
- 短期 Demo 建议 mock 表达谱，文档里说明未来接 GTEx/Expression Atlas/TCGA。

## 7. 第一版实现取舍

第一版不要追求把所有 API 都接完。推荐实现优先级：

必须实现：

- Python CLI
- FastAPI 极简接口
- LangGraph Agent 工作流
- 三个 mock tools
- Evidence Ledger
- Reviewer Agent
- Reviewer fail 后回流重写
- 完整运行日志

建议实现的单点击穿：

- `verify_literature_reference`
- 优先接 NCBI E-utilities 或 Europe PMC
- 支持 PMID/DOI/title 三种输入中的至少一种
- 返回结构化元数据：

```json
{
  "verified": true,
  "source": "NCBI PubMed",
  "pmid": "12345678",
  "doi": "10.xxxx/xxxxx",
  "title": "paper title",
  "journal": "journal name",
  "year": 2024,
  "abstract_snippet": "short snippet",
  "match_confidence": 0.92
}
```

暂不建议第一版实现：

- Resend 邮件发送报告
- 完整专利检索
- 完整临床试验数据库
- 真实 TCGA/GTEx 大规模下载
- 复杂前端框架

原因：

这些功能会扩展产品边界，但不直接服务笔试题核心。面试中更应该展示你会控制范围，先把 Agent 架构和证据闭环做稳定。

## 8. .env.example 建议

```env
# LLM: any OpenAI-compatible endpoint
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini

# App
APP_ENV=development
LOG_LEVEL=INFO
MAX_REVIEW_LOOPS=2
ENABLE_HALLUCINATION_DEMO=false

# Literature verification
NCBI_API_KEY=
NCBI_TOOL=ai_scientist_target_agent
NCBI_EMAIL=your_email@example.com
EUROPE_PMC_BASE_URL=https://www.ebi.ac.uk/europepmc/webservices/rest
CROSSREF_MAILTO=your_email@example.com
SEMANTIC_SCHOLAR_API_KEY=

# Optional future extension, not required for the demo
RESEND_API_KEY=
```

说明：

- `OPENAI_BASE_URL` 用来支持中转站或国产 OpenAI-compatible 模型服务。
- 文献 API key 不是全部必需。第一版可以只要求 LLM key，文献验证 API 做无 key 限速调用或 graceful fallback。
- `RESEND_API_KEY` 只作为未来“报告投递”扩展，不放进核心链路。

## 9. 面试展示主线

可以这样讲：

> 我没有把题目理解成写三个 mock 函数让模型总结，而是抽象成 AI Scientist 的最小工程闭环：工具取证、Agent 编排、证据台账、报告生成、Reviewer 审查、失败回流。题目允许工具返回 mock 数据，但医学 Agent 最大风险是引用和结论幻觉，所以我额外把 PubMed 文献真实性做了单点击穿：报告里出现的 PMID/DOI 可以被真实 API 反查，Reviewer 可以据此检查引用是否存在、标题是否匹配、摘要是否支持结论。

再展开三层：

1. 架构层
   - LangGraph 负责状态机和循环。
   - 工具层和 Agent 层解耦。
   - 证据统一进入 Evidence Ledger。

2. 护栏层
   - Reviewer 不靠主观感觉评价。
   - 它对照 Evidence Ledger 查 claim-evidence mismatch。
   - 如果报告说“TP53 心脏高表达”，但工具返回低表达，则触发重写。

3. 工业化层
   - Mock tools 可以替换为 GWAS Catalog、Open Targets、GTEx、TCGA、PubMed RAG。
   - Agent Graph 和 Reviewer 逻辑不需要推倒重来。
   - 高风险引用环节已经预留真实 API 校验。

## 10. 面试官可能追问

### Q1：为什么不全都接真实 API？

答：

> 这个题的时间预期是 3-5 小时，核心考察 Agent 架构、工具定义和防幻觉机制。如果一开始就接满真实数据库，会把复杂度消耗在数据清洗和实体映射上，反而不利于展示底层链路。我选择 mock 打通全流程，再对文献真实性这个最高风险点做真实 API 击穿，兼顾完整性和深度。

### Q2：为什么选文献验证作为击穿点？

答：

> 因为医学推理中最危险的幻觉之一是伪造引用。靶点评估报告最后会被科学家阅读，参考文献必须可追溯。相比表达谱或 GWAS 的真实接入，PMID/DOI 反查的工程边界更清晰，也更能体现“引用不能由模型自由生成”的原则。

### Q3：Reviewer 如何避免自己幻觉？

答：

> Reviewer 的任务不是重新写一篇报告，而是做 claim-evidence alignment。它的输入包括工具返回和 Evidence Ledger，输出是结构化 JSON，必须指出 claim、对应 evidence、矛盾类型和修正建议。后续还可以增加程序化规则，比如 P-value 阈值、表达量高低阈值、PMID 存在性校验。

### Q4：怎么证明不是写死流程？

答：

> 工具是注册给 Agent 的，Graph 约束的是状态转移，不规定“先查 A 再查 B”。Agent 根据任务决定工具调用，日志里会记录每次 tool call 的参数和返回。Graph 只规定研究完成后进入报告节点，报告完成后必须进入 Reviewer，Reviewer 不通过时回流。

### Q5：后续怎么扩展到真实工业系统？

答：

> 第一层替换工具数据源：GWAS Catalog、Open Targets、GTEx、TCGA、DepMap、PubMed/PMC RAG。第二层加强 Evidence Schema，让每个结论必须引用 evidence id。第三层把 Reviewer 拆成多个专家：数据一致性 Reviewer、生物学合理性 Reviewer、安全性 Reviewer、临床转化 Reviewer。第四层加入 human-in-the-loop，让关键 go/no-go 结论由人审确认。

## 11. 开发原则

这个项目可以对外说遵循了这些原则：

- Schema-first：先定义工具输入输出，再让 Agent 调用。
- Evidence-grounded：结论必须基于工具证据。
- Observable by default：工具参数、返回、审稿过程全部记录。
- Fail-closed：Reviewer 不通过时不输出最终报告。
- Mock-to-production：mock 工具遵循真实 API 形状，后续可替换。
- Separation of concerns：Tools、Graph、Reviewer、API、CLI 分层。
- Human-in-the-loop ready：未来可加入专家确认节点。

## 12. 推荐第一期验收标准

一条命令能跑通：

```bash
python -m app.cli "评估一下 TP53 作为一个心血管疾病靶点的潜在风险和可行性" --show-trace
```

日志必须清晰展示：

- 用户任务
- Agent tool call 参数
- 三个 mock tools 返回 JSON
- 文献验证 API 的查询和结果
- 初稿报告
- Reviewer 审查 JSON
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

Web 页面只做展示面板，不抢主线。

