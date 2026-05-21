# 面试展示话术与追问准备

这份文档是给候选人现场展示用的，不是给程序运行用的。目标是把项目讲成“一个清楚、有边界、有工程判断的 AI Scientist 原型”，而不是讲成“我用 AI 写了几个接口”。

## 1. 30 秒开场

可以这样说：

> 我把这个题理解为 AI Scientist 的最小闭环，而不是简单写三个 mock 函数。我的设计分三层：第一层是工具化证据，把 GWAS、表达谱和 PubMed 文献检索封装成标准工具；第二层是 LangGraph Agent 编排，让主 Agent 自主决定工具调用并生成靶点初评报告；第三层是 Reviewer 护栏，对照工具返回的 Evidence Ledger 检查报告是否有幻觉或逻辑矛盾，如果不通过就回流重写。

然后补一句亮点：

> 题目允许 PubMed 工具 mock，但我认为医学 Agent 最危险的问题之一是伪造引用，所以我额外设计了一个文献真实性反查工具，用 PMID/DOI 去真实 API 校验引用是否存在。

## 2. 3 分钟讲法

### 第一段：为什么这样拆

> 这个任务看起来是靶点评估，但我没有把它做成固定顺序脚本。真实科研问题里，不同基因和疾病需要的证据路径不一样，所以我把 GWAS、表达谱、文献检索注册成工具，让 Agent 决定怎么用。LangGraph 只负责状态边界和审查回流，不把工具顺序写死。

### 第二段：系统怎么跑

> 用户输入一个任务，例如“评估 TP53 作为心血管疾病靶点的风险和可行性”。Research Agent 会调用工具取证据，所有工具参数和结果都会进入 Evidence Ledger。Report Writer 基于这些证据写初评报告。Reviewer 再对照 Evidence Ledger 检查报告中的 claim，比如表达水平、P-value、文献结论是否和工具返回一致。

### 第三段：如何防幻觉

> 我没有只靠 prompt 告诉模型不要幻觉，而是做了工程护栏。Reviewer 输出结构化 JSON，指出哪条 claim 有问题、对应哪条 evidence、属于数据不一致还是过度推断。如果 Reviewer 不通过，Graph 会把反馈送回 Report Writer 重写。这个机制就是一个小型红蓝对抗闭环。

### 第四段：为什么文献验证是亮点

> 医学报告里参考文献是高风险点。LLM 很容易编 DOI、PMID 或夸大摘要结论。因此我把文献工具设计成 mock RAG + optional real verification。Demo 可以用 PMID/DOI 调 NCBI、Europe PMC、Crossref 或 Semantic Scholar 做反查，确保引用本身存在，标题、年份、摘要片段能对上。

## 3. 8 分钟讲法

如果面试官让你详细介绍，可以按这个顺序：

1. 先讲题目理解

> 题目考察的不是数据库接入本身，而是 Agent 架构、工具定义、以及应对医学幻觉的工程机制。所以我优先保证链路完整、状态可追踪、Reviewer 可回流。

2. 讲架构

```text
User Task
  -> Research Agent
  -> Tool Calling
  -> Evidence Ledger
  -> Report Writer
  -> Reviewer
  -> Pass / Revise
```

> Research Agent 负责调用工具；Evidence Ledger 负责沉淀证据；Report Writer 负责生成报告；Reviewer 负责审查。每个模块职责单一，后续替换真实数据源不会影响主流程。

3. 讲不写死

> 题目明确要求不能用 if-else 写死工具顺序。所以我不会在代码里写“先查 GWAS，再查表达谱，再查 PubMed”。工具是通过 LangChain/LangGraph 的 tool calling 注册给 Agent，Graph 管的是节点转移，不管具体工具顺序。

4. 讲证据结构

> 所有工具返回都会带 evidence id，例如 `gwas_tp53_cvd_001`、`expr_tp53_heart_001`、`lit_tp53_apoptosis_001`。报告生成时要求引用这些 evidence id，Reviewer 审查时也用这些 id 对照。

5. 讲 Reviewer

> Reviewer 不是自由发挥的第二个模型，而是一个受约束的评估节点。它检查三类问题：数据捏造、证据矛盾、结论过度外推。比如工具返回 TP53 在心脏低表达，但报告写成高表达，就会触发 revision。

6. 讲单点击穿

> 我选择文献真实性作为真实 API 接入点，因为它最能体现医学 Agent 的风险控制。Mock 文献工具可以生成候选摘要，但最终引用要能被 PMID/DOI 反查，避免模型编造不存在的参考文献。

7. 讲工业扩展

> 第一版 mock 工具可以换成 GWAS Catalog、Open Targets、GTEx、TCGA、DepMap 和 PubMed RAG。Reviewer 也可以拆成多个专家角色，例如数据一致性、生物学合理性、安全性、临床转化。

## 4. 你要强调的“成熟工程思维”

### 4.1 控制范围

不要说“我准备把所有数据库都接上”。更成熟的说法是：

> 真实数据库接入不是难点本身，难点是实体映射、证据冲突和结论约束。我先把 Agent 状态机和 Reviewer 闭环搭好，再选文献引用这个高风险点做真实 API 击穿。

### 4.2 可替换工具

> mock tools 的输入输出按真实 API 形状设计，后续替换数据源时，只需要改工具内部实现，不需要改 LangGraph 主流程。

### 4.3 可观测性

> 我保留完整运行日志，包括工具调用参数、返回 JSON、初稿、Reviewer 审查结果和最终修订报告。这样科学家可以追踪模型为什么得出某个结论。

### 4.4 Fail-closed

> 在医学场景中，不确定比错误更安全。所以 Reviewer 不通过时，系统不会直接输出最终报告，而是回流修订，并在达到最大审查次数后标记为需要人工审查。

## 5. 面试官追问准备

### Q：你这个是不是还是 mock？

答：

> 三个生物学工具按题目要求是 mock，但我刻意把 schema 设计得接近真实数据结构。并且我额外做了文献真实性反查作为真实 API 击穿点。这样既满足 3-5 小时 Demo 的边界，又展示了如何从 mock 过渡到 production。

### Q：为什么不直接用 PubMed 做真实搜索？

答：

> 可以，PubMed 搜索是下一步自然扩展。但 Demo 的核心是 Agent 编排和 Reviewer。第一期我把真实 API 用在引用验证上，因为这是报告可信度最直接的风险点。搜索结果召回和排序可以后续接入真实 RAG。

### Q：如果 Reviewer 也判断错怎么办？

答：

> 所以 Reviewer 不能只靠自然语言判断。我会结合三层机制：结构化 evidence ledger、程序化规则、LLM Reviewer。比如 P-value、表达量高低、PMID 是否存在这些可以程序化判断；复杂的生物学合理性再交给 LLM Reviewer，最后高风险结论可以 human-in-the-loop。

### Q：如何证明 Agent 不是按固定顺序调用？

答：

> 从代码上看，工具是作为 callable tools 注册给 Agent，不是在业务函数里顺序调用。从日志上看，每次运行都会记录 Agent 选择的 tool name、arguments 和 tool result。Graph 的职责是控制研究、写作、审查这些阶段，不控制工具调用顺序。

### Q：真实接入 Open Targets 或 GWAS Catalog 最大难点是什么？

答：

> 最大难点不是 HTTP 请求，而是实体标准化和证据解释。比如 gene symbol 要映射到 Ensembl ID，疾病名要映射到 EFO/MeSH，GWAS 里的 variant-gene mapping 不等于因果靶点。因此生产系统需要 entity normalization、ontology mapping 和 evidence weighting。

### Q：为什么用 LangGraph？

答：

> 因为这个任务天然是状态机：研究、写报告、审查、回流修订。LangGraph 比普通 chain 更适合表达循环、条件边和多 Agent 节点，也更容易把每一步的状态记录下来。

## 6. 你可以说的行业共识

这些表达比较稳：

- Biomedical Agent 不能只依赖生成能力，必须 evidence-grounded。
- 引用和数据结论要可追溯，最好做到 claim-evidence alignment。
- Mock Demo 的价值在于验证架构，不是伪装成生产数据库。
- 生产系统需要实体标准化：Gene Symbol、Ensembl ID、MeSH、EFO、DOI、PMID。
- RAG 不是简单向量检索，还需要来源可信度、时间过滤、去重和 citation verification。
- Reviewer 应该多层化：程序化校验负责硬规则，LLM Reviewer 负责语义一致性，专家负责最终高风险判断。
- Agent 自主性需要边界，不能把工具权限和最终决策都无约束交给模型。

## 7. 现场演示顺序

建议顺序：

1. 展示 README 架构图。
2. 运行 CLI 示例。
3. 指给面试官看工具调用日志。
4. 展示 Evidence Ledger。
5. 展示初稿报告。
6. 展示 Reviewer 抓出的错误。
7. 展示回流后的最终报告。
8. 最后讲文献验证 API 和未来扩展。

不要一开始就展示 Web 页面。先证明后端链路，再用 Web 页面作为可视化补充。

## 8. 一句话总结

> 这个 Demo 的核心不是让 LLM 写报告，而是把 LLM 放进一个可审计、可回流、可替换工具的数据证据系统里。

