# Tool Factory 与多模型 Reviewer 设计

## 1. 设计目标

这个项目的主要亮点不是 UI，也不是接很多 API，而是三件事：

1. 工具可注册、可维护、可替换（Tool Factory）。
2. Reviewer 使用 GPT-5.5 做双层严格审查，降低医学幻觉。
3. 全链路所有节点均由 GPT-5.5 驱动，体现"强模型护栏"的设计思想。

## 2. Tool Factory

核心文件：

- `app/tool_factory.py`
- `app/tools.py`
- `app/literature_verify.py`

### 2.1 ToolSpec

每个工具都必须声明：

```python
@dataclass(frozen=True)
class ToolSpec:
    name: str                # "querygwasdata"
    description: str         # 工具用途描述（Planner 理解的关键）
    input_schema: JsonDict   # JSON Schema 入参定义
    output_schema: JsonDict  # JSON Schema 出参定义
    tags: tuple[str, ...]    # ("gwas", "genetics", "required_mock_tool")
    version: str             # "1.0.0"
    risk_level: str          # "low" / "medium" / "high"
    implementation: str      # "mock" / "real_api" / "real_api_with_fallback"
    owner: str               # "ai-scientist"
```

这让工具不只是函数，而是可被 Agent 理解、检索、审计的能力单元。tags 可用于后续按类型筛选工具，risk_level 可用于差异化权限控制，implementation 标记数据来源。

### 2.2 装饰器注册机制

```python
registry = ToolRegistry()

@registry.register(ToolSpec(
    name="querygwasdata",
    description="Query mock GWAS-like evidence for a gene symbol...",
    input_schema={...},
    output_schema={...},
    tags=("gwas", "genetics"),
    risk_level="medium",
    implementation="mock",
))
def querygwasdata(genesymbol: str) -> dict[str, Any]:
    record = _gene_record(genesymbol)
    return {"gene_symbol": genesymbol.upper(), "associations": record.get("gwas", [])}
```

`@registry.register(...)` 装饰器做了什么：

1. 把 `ToolSpec` 和函数打包成 `RegisteredTool` 对象
2. 存入 `ToolRegistry._tools` 字典，key 为工具名
3. 原样返回函数，不修改函数本身

**注册新工具只需一行装饰器。** 后续新增真实数据库工具时，Graph 和 Reviewer 不需要任何改动——它们只通过 ToolFactory 协议与工具交互。

### 2.3 ToolRegistry

```python
class ToolRegistry:
    def register(self, spec: ToolSpec):
        ...     # 装饰器：注册工具

    def get(self, name: str):
        ...     # 按名称获取工具

    def list_specs(self, *, include_internal=True):
        ...     # 列出所有工具的 ToolSpec

    def describe_for_agent(self):
        ...     # 生成 Planner 可见的工具协议列表（name/description/schema/tags...）
```

`describe_for_agent()` 返回的列表直接喂给 Planner 的 GPT-5.5 prompt，Agent 据此自主决定调用哪些工具。

### 2.4 ToolExecutor

```python
class ToolExecutor:
    def execute(self, tool_name: str, arguments: dict) -> ToolExecution:
        tool = self.registry.get(tool_name)             # 查注册表
        self._validate_arguments(tool.spec.input_schema, arguments)  # 校验入参
        result = tool.func(**arguments)                 # 执行函数
        self._validate_output(tool.spec.output_schema, result)       # 校验出参
        return ToolExecution(...)                       # 统一返回结构
```

ToolExecutor 保证：

- 参数 schema 校验——必填字段缺失立即报错
- 输出 schema 校验——工具返回值必须包含规定的 required 字段
- 调用耗时记录（latency_ms）
- 错误捕获——工具异常不泄漏到主流程
- 统一返回结构 `ToolExecution`（call_id / tool_name / arguments / ok / result / error / latency_ms）

这样工具调用日志天然可追踪，所有调用进入 Evidence Ledger。

### 2.5 当前注册的 5 个工具

| 工具名 | implementation | risk_level | 类型 |
|--------|---------------|------------|------|
| `querygwasdata` | mock | medium | 题目要求 |
| `query_expression_atlas` | mock | medium | 题目要求 |
| `search_pubmed_literature` | mock | high | 题目要求 |
| `verify_literature_reference` | real_api_with_fallback | high | 加分 guardrail |
| `search_crossref_literature` | real_api | medium | 加分 guardrail |

## 3. 多模型路由

核心文件：

- `app/llm.py`
- `app/planner.py`
- `app/report.py`
- `app/reviewer.py`
- `app/druggability.py`

当前模型策略（全部使用 GPT-5.5）：

```env
PLANNER_MODEL=gpt-5.5
WRITER_MODEL=gpt-5.5
REVIEWER_MODEL=gpt-5.5
DRUGGABILITY_MODEL=gpt-5.5
```

`ModelRouter` 按角色路由：

```python
class ModelRouter:
    def chat(self, role, messages, temperature=0.2):
        model = self.model_for_role(role)     # planner → gpt-5.5
        api_key, base_url = self.endpoint_for_role(role)
        return self.client.chat(...)
```

设计思想：

> 当前 Demo 中四个节点统一使用 GPT-5.5 展示全链路 AI 驱动。在真实工业化管线中，Planner/Writer 可以切换到更便宜的模型，Reviewer/Druggability 保留强模型做护栏——这只是改两行环境变量的工作，不需要动代码。

## 4. Reviewer 双层审查机制

核心文件：`app/reviewer.py`

### 第一层：程序化硬规则检查

```python
def _programmatic_checks(state):
    issues = []
    
    # 1. 心脏表达 mismatch
    if report_claims_high_heart_expr and actual_heart_expr != "high":
        issues.append({"type": "data_mismatch", "severity": "high", ...})
    
    # 2. P-value 过度夸大
    if report_claims_strong_genetic and (p_value > 5e-8 or strength != "strong"):
        issues.append({"type": "overstatement", "severity": "medium", ...})
    
    # 3. 引用不在 Evidence Ledger 中
    cited_ids = extract_ids_from_report(report)
    known_ids = extract_ids_from_evidence(evidence)
    if cited_ids - known_ids:
        issues.append({"type": "citation_not_in_ledger", "severity": "high", ...})
    
    # 4. 文献未通过 PMID/DOI 反查
    if enable_literature_verification:
        for article in articles:
            if not verified(article):
                issues.append({"type": "unverified_reference", "severity": "medium", ...})
    
    return issues
```

支持中英文关键词匹配（如 "strong causal" / "强因果" / "strong genetic validation" / "强遗传验证"）。

### 第二层：GPT-5.5 语义审查

```python
def _remote_reviewer_check(state):
    response = router.chat("reviewer", messages, temperature=1.0)
    parsed = parse_json_object(response.text)
    # parsed = {
    #   "passed": false,
    #   "issues": [
    #     {"type": "...", "severity": "high", "claim": "...",
    #      "evidence_id": "...", "evidence": "...", "suggested_fix": "..."}
    #   ],
    #   "summary": "..."
    # }
```

GPT-5.5 审查的 prompt 约束：
- 只对照 Evidence Ledger 和 Druggability 评估
- 不允许引入外部知识
- 必须输出结构化 JSON
- 每条 issue 必须包含 type / severity / claim / evidence_id / evidence / suggested_fix

### Reviewer 裁决逻辑

```python
def review_report(state):
    issues = _programmatic_checks(state)        # 第一层
    llm_review = _remote_reviewer_check(state)  # 第二层
    if llm_review:
        issues.extend(llm_review["issues"])
    
    blocking = [i for i in issues if i["severity"] in {"high", "medium"}]
    passed = not blocking
    
    return {"passed": passed, "issues": issues, ...}
```

Fail-closed 回流：

```
Reviewer 不通过 → prepare_revision → Writer 重写 → Reviewer 再审查
循环最多 MAX_REVIEW_LOOPS（默认 2）次
超过上限 → 标记 needs_human_review
```

## 5. 为什么这是可扩展架构

如果把 mock 工具替换为真实数据库：

```python
# 之前：mock
@registry.register(ToolSpec(..., implementation="mock"))
def querygwasdata(genesymbol):
    return _gene_record(genesymbol)["gwas"]

# 之后：真实 GWAS Catalog
@registry.register(ToolSpec(..., implementation="real_api"))
def querygwasdata(genesymbol):
    response = requests.get(
        "https://www.ebi.ac.uk/gwas/api/v1/...",
        params={"gene": genesymbol}
    )
    return normalize_gwas_response(response.json())
```

Graph 和 Reviewer **零改动**。因为它们只通过 ToolFactory 统一协议与工具交互，不感知底层实现。

## 6. 面试关键词

- Tool Factory
- ToolSpec / ToolRegistry / ToolExecutor
- Decorator-based Registration
- Evidence Ledger
- Model Routing
- Strong Reviewer Model
- Dual-layer Review（程序化硬规则 + GPT-5.5 语义审查）
- Claim-Evidence Alignment
- Fail-closed Workflow
- Conditional Edge (LangGraph)
- Mock-to-Production Replaceability
- PMID/DOI Verification Chain (Crossref → Europe PMC → NCBI)
