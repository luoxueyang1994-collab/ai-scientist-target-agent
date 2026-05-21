# 面试展示话术与追问准备

这份文档是给候选人现场展示用的，不是给程序运行用的。目标是把项目讲成"一个清楚、有边界、有工程判断的 AI Scientist 原型"，而不是讲成"我用 AI 写了几个接口"。

## 1. 30 秒开场

可以这样说：

> 我把这个题理解为 AI Scientist 的最小闭环，而不是简单写三个 mock 函数。我的设计分四层：第一层 Tool Factory，把 GWAS、表达谱、PubMed 文献检索注册成标准工具，外加两个真实 API 校验工具；第二层 LangGraph Agent 编排，让 Planner 自主决定工具调用顺序并生成靶点初评报告；第三层 GPT-5.5 成药性推演，分析蛋白序列的自然存在概率和靶点可成药性；第四层 Reviewer 护栏，对照工具返回的 Evidence Ledger 检查报告是否有幻觉或逻辑矛盾，如果不通过就回流重写。

然后补一句亮点：

> 题目允许 PubMed 工具 mock，但我认为医学 Agent 最危险的问题之一是伪造引用，所以我额外接了 Crossref / Europe PMC / NCBI 三个真实 API，用 PMID/DOI 反查引用是否存在。另外成药性推演环节接了真实的 GPT-5.5，让它评估 AI 生成蛋白序列在自然界中存在的概率。

## 2. 3 分钟讲法

### 第一段：为什么这样拆

> 这个任务看起来是靶点评估，但我没有把它做成固定顺序脚本。真实科研问题里，不同基因和疾病需要的证据路径不一样，所以我把 GWAS、表达谱、文献检索、文献校验注册成工具，通过 Tool Factory 的装饰器机制统一管理。LangGraph 只负责状态边界和审查回流，不把工具顺序写死。

### 第二段：系统怎么跑

> 用户输入任务，"评估 TP53 作为心血管疾病靶点的风险和可行性"。Planner 用 GPT-5.5 读任务和工具说明书，自主决定调用哪些工具、什么顺序。所有工具参数和结果进入 Evidence Ledger。然后 Druggability 节点用 GPT-5.5 分析蛋白序列自然存在概率和成药性评分。Writer 基于 Evidence Ledger 生成初评报告。Reviewer 再对照台账检查报告中每条 claim，是否和工具返回数据一致。

### 第三段：如何防幻觉

> 我没有只靠 prompt 说不要幻觉，而是做了双层护栏。第一层程序化硬规则——检查心脏表达量、P-value、引用是否在台账中、文献是否通过 PMID/DOI 反查。第二层 GPT-5.5 语义审查——输出结构化 JSON，指出哪条 claim 有问题、对应哪条 evidence、属于什么类型的错误。Reviewer 不通过就回流重写，最多 2 轮，超限标记 needs_human_review。这是 fail-closed 设计。

### 第四段：为什么文献验证和成药性是亮点

> 医学报告里参考文献是高风险点，LLM 很容易编 DOI、编标题。所以我注册了 `verify_literature_reference` 工具，通过 Crossref → Europe PMC → NCBI 三级链式校验 PMID/DOI。另外成药性推演不是写死的规则，而是让 GPT-5.5 分析蛋白序列在自然界真实存在的概率，并结合 GWAS 和表达谱证据给出 0-100 的成药性评分和风险列表。这两个是真实的 API 击穿点。

## 3. 8 分钟讲法

如果面试官让你详细介绍，可以按这个顺序：

1. 先讲题目理解

> 题目考察的不是数据库接入本身，而是 Agent 架构、工具定义、以及应对医学幻觉的工程机制。所以我优先保证链路完整、状态可追踪、Reviewer 可回流。

2. 讲架构

```text
User Task
  -> Research Planner (GPT-5.5 自主规划)
  -> Tool Executor (Tool Factory 统一执行)
  -> Evidence Ledger (全量证据入账)
  -> Druggability Inference (GPT-5.5 蛋白序列+成药性分析)
  -> Report Writer (GPT-5.5 基于证据生成报告)
  -> Reviewer (GPT-5.5 程序化检查+语义审查)
  -> Pass / Revise (条件边，不通过回流)
```

> Planner 负责决定调用哪些工具；Tool Factory 负责统一注册和校验执行；Evidence Ledger 负责沉淀证据；Druggability 负责成药性评分和蛋白分析；Writer 负责生成报告；Reviewer 负责审查。每个节点职责单一，后续替换真实数据源不会影响主流程。

3. 讲不写死

> 题目明确要求不能用 if-else 写死工具顺序。我的做法是：工具通过装饰器注册到 Tool Factory，Planner 调用 GPT-5.5 读工具说明书后自主决定调用计划。从运行日志可以看到，Planner 可能调用 3 个工具也可能调用 5 个，可能先查 GWAS 也可能先查表达谱——每次都是 LLM 自主推理的结果。Graph 管的是节点转移，不管具体工具顺序。

4. 讲 Tool Factory

> ToolSpec 包含 name、description、input_schema、output_schema、tags、version、risk_level、implementation。用 `@registry.register(ToolSpec(...))` 一行装饰器注册。Planner 通过 `describe_for_agent()` 看到统一协议。ToolExecutor 自动校验输入输出，记录耗时。新增工具只需加一个装饰器函数，Graph 不用改。

5. 讲证据结构

> 每条工具返回都带 evidence_id，例如 `gwas_tp53_cvd_001`、`expr_tp53_heart_001`。所有调用参数和返回值进入 Evidence Ledger，带 call_id、latency_ms 和时间戳。报告生成必须引用 evidence_id，Reviewer 对照台账逐条审查。

6. 讲 Reviewer

> Reviewer 不是自由发挥的第二个模型，而是双层约束的评估节点。第一层程序化硬规则——心脏表达 mismatch、P-value 过度夸大、引用不在台账、文献未通过验证。第二层 GPT-5.5 语义审查——输出结构化 JSON，字段包括 type、severity、claim、evidence_id、evidence、suggested_fix。severity 为 high 或 medium 时阻塞通过。

7. 讲单点击穿

> 我选择两个点做真实 API 接入。第一个是文献真实性反查，用 Crossref → Europe PMC → NCBI 三级链式校验 PMID/DOI，因为医学报告引用不可追溯是最危险的幻觉。第二个是 GPT-5.5 成药性推演，让强模型分析 AI 生成蛋白序列的自然存在概率和成药性评分。

8. 讲工业扩展

> mock 工具可替换为 GWAS Catalog、Open Targets、GTEx、TCGA、DepMap。Reviewer 可拆成多个专家角色——数据一致性、生物学合理性、安全性、临床转化。GPT-5.5 现在统一跑全部节点，工业化可把 Planner/Writer 降级到便宜模型，Reviewer/Druggability 保留强模型做护栏。

## 4. 你要强调的"成熟工程思维"

### 4.1 控制范围

不要说"我准备把所有数据库都接上"。更成熟的说法是：

> 真实数据库接入不是难点本身，难点是实体映射、证据冲突和结论约束。我先把 Agent 状态机和 Reviewer 闭环搭好，再选文献引用和成药性两个高风险点做真实 API 击穿。

### 4.2 可替换工具

> mock tools 的输入输出 shape 贴近真实 API，替换数据源时只改 `implementation` 字段和函数体，不需要改 LangGraph 主流程和 Reviewer。

### 4.3 可观测性

> 我保留完整运行日志，包括 Planner 决策、工具调用参数、返回 JSON、每条证据的 call_id 和 latency_ms、Druggability 评分、Writer 生成报告、Reviewer 结构化审查结果和修订过程。科学家可以追踪模型为什么得出某个结论。

### 4.4 Fail-closed

> 在医学场景中，不确定比错误更安全。所以 Reviewer 不通过时，系统不会直接输出最终报告，而是回流修订。达到 MAX_REVIEW_LOOPS（默认 2）后标记为 needs_human_review，不强推不确定的报告。

## 5. 面试官追问准备

### Q：你这个是不是还是 mock？

答：

> 三个生物学工具按题目要求是 mock，但我刻意把 schema 设计得贴近真实数据结构。另外我额外接了两个真实 API：Crossref/Europe PMC/NCBI 文献反查，和 GPT-5.5 成药性推演。这样既满足 Demo 边界，又展示了如何从 mock 过渡到 production。

### Q：为什么不直接用 PubMed 做真实搜索？

答：

> PubMed 搜索是下一步扩展方向。但 Demo 的核心是 Agent 编排和 Reviewer 护栏。第一期我把真实 API 用在引用验证和成药性推演上，因为这是报告可信度最直接的两个风险点。搜索结果召回和排序可以后续接入真实 RAG。

### Q：如果 Reviewer 也判断错怎么办？

答：

> 所以 Reviewer 不能只靠自然语言判断。当前是双层机制：程序化硬规则（P-value 阈值、表达量阈值、PMID 存在性）+ GPT-5.5 语义审查。后续可加入多 Reviewer 仲裁——2-3 个独立 Reviewer 投票决定 pass/fail。也可以引入领域知识图谱作为硬约束，把已知的基因-疾病-通路关系注入 Reviewer，防止 LLM 编造看起来合理但实际错误的关系。

### Q：如何证明 Agent 不是按固定顺序调用？

答：

> 从代码上看，工具通过装饰器注册给 Tool Factory，不在业务函数里顺序调用。Planner 调 GPT-5.5 读工具说明书后自主生成调用计划。从日志上看，每次运行的 tool_calls 可能不一样——有时 3 个，有时 5 个；有时先查 GWAS，有时先查表达谱。Graph 的职责是控制 research→druggability→write→review 这些阶段，不控制工具调用顺序。

### Q：真实接入 Open Targets 或 GWAS Catalog 最大难点是什么？

答：

> 最大难点不是 HTTP 请求，而是实体标准化和证据解释。比如 gene symbol 要映射到 Ensembl ID，疾病名要映射到 EFO/MeSH，GWAS 里的 variant-gene mapping 不等于因果靶点。生产系统需要 entity normalization、ontology mapping 和 evidence weighting。

### Q：为什么用 LangGraph？

答：

> 因为这个任务天然是状态机：研究→成药性分析→写报告→审查→回流修订。LangGraph 比普通 chain 更适合表达循环、条件边和多节点串联，也更容易把每一步的状态记录下来。而且 LangGraph 不可用时代码有同构的本地 while True 循环状态机 fallback，保证 demo 在任何环境都能跑。

### Q：Tool Factory 装饰器是什么原理？

答：

> `@registry.register(ToolSpec(...))` 会把函数和它的说明书一起存入 ToolRegistry 字典。Planner 调用 `describe_for_agent()` 拿到所有工具的 name、description、input_schema、output_schema 等统一协议，不感知底层是 mock JSON 还是真实数据库。ToolExecutor 执行时自动校验输入参数和输出结构。新增一个工具只需一行装饰器，Graph 和 Reviewer 零改动。

## 6. 你可以说的行业共识

这些表达比较稳：

- Biomedical Agent 不能只依赖生成能力，必须 evidence-grounded。
- 引用和数据结论要可追溯，最好做到 claim-evidence alignment。
- Mock Demo 的价值在于验证架构，不是伪装成生产数据库。
- 生产系统需要实体标准化：Gene Symbol、Ensembl ID、MeSH、EFO、DOI、PMID。
- RAG 不是简单向量检索，还需要来源可信度、时间过滤、去重和 citation verification。
- Reviewer 应该多层化：程序化校验负责硬规则，GPT-5.5 负责语义一致性，专家负责最终高风险判断。
- Agent 自主性需要边界，不能把工具权限和最终决策都无约束交给模型。
- Tool Factory 让工具可注册、可替换、可观测，新增工具不碰主流程。

## 7. 现场演示顺序

建议顺序：

1. 展示 README 架构图，说明 LangGraph 8 个节点。
2. 运行 CLI 示例，展示 Planner 自主规划的工具调用列表。
3. 指给面试官看运行时日志，证明每次工具调用顺序由 LLM 决定。
4. 展示 Evidence Ledger 中的 evidence_id 和完整的 tool_calls 记录。
5. 展示 Druggability 评估结果，说明 GPT-5.5 真实调用了。
6. 展示初稿报告。
7. 展示 Reviewer 抓出的错误（用 --inject-hallucination 触发）。
8. 展示回流后的最终报告，对比初稿和终稿的差异。
9. 最后讲文献验证 API 和未来扩展。

不要一开始就展示 Web 页面。先证明后端链路，再用 Web 页面作为可视化补充。

## 8. 一句话总结

> 这个 Demo 的核心不是让 LLM 写报告，而是把 LLM 放进一个可审计、可回流、可替换工具的 Tool Factory + Evidence Ledger + Reviewer 闭环系统里。
