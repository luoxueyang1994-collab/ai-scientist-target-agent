# Tool Factory 与多模型 Reviewer 设计

## 1. 设计目标

这个项目的主要亮点不是 UI，也不是接很多 API，而是两件事：

1. 工具可注册、可维护、可替换。
2. Reviewer 使用更强模型做严格审查，降低医学幻觉。

## 2. Tool Factory

核心文件：

- `app/tool_factory.py`
- `app/tools.py`
- `app/literature_verify.py`

### 2.1 ToolSpec

每个工具都必须声明：

- `name`
- `description`
- `input_schema`
- `output_schema`
- `tags`
- `version`
- `risk_level`
- `implementation`

这让工具不只是函数，而是可被 Agent 理解、检索、审计的能力单元。

### 2.2 ToolRegistry

`ToolRegistry` 负责统一注册工具。

示例：

```python
@registry.register(ToolSpec(...))
def querygwasdata(genesymbol: str) -> dict:
    ...
```

后续新增真实数据库工具时，只需要新增一个函数和 `ToolSpec`，不用改主工作流。

### 2.3 ToolExecutor

`ToolExecutor` 负责：

- 参数 schema 校验
- 输出 schema 校验
- 调用耗时记录
- 错误捕获
- 统一返回结构

这样工具调用日志天然可追踪。

## 3. 多模型路由

核心文件：

- `app/llm.py`
- `app/planner.py`
- `app/report.py`
- `app/reviewer.py`

默认模型策略：

```env
PLANNER_MODEL=gpt-4o-mini
WRITER_MODEL=gpt-4o-mini
REVIEWER_MODEL=gpt-5.5
```

设计思想：

- Planner/Writer 负责生成，追求速度和成本。
- Reviewer 负责裁决，追求严谨和逻辑能力。

面试表达：

> 我没有用一个模型从头写到尾，而是按任务风险做 model routing。生成环节用轻量模型，审查环节用 GPT-5.5 这类更强模型，专门做 claim-evidence alignment 和幻觉消除。

## 4. Reviewer 机制

Reviewer 做两层检查：

1. 程序化硬规则
   - 报告说心脏高表达，但表达工具返回低到中等表达。
   - 报告说强遗传证据，但 P-value 和 evidence_strength 不支持。
   - 报告说引用已验证，但 Evidence Ledger 没有成功验证记录。

2. GPT-5.5 语义审查
   - 检查逻辑跳跃。
   - 检查过度推断。
   - 检查报告 claim 是否真的被 evidence 支撑。

Reviewer 输出结构：

```json
{
  "passed": false,
  "decision": "revise",
  "reviewer_model": "gpt-5.5",
  "issues": [
    {
      "type": "data_mismatch",
      "severity": "high",
      "claim": "Report claims high cardiac expression.",
      "evidence_id": "expr_tp53_heart_001",
      "evidence": "Expression atlas returned low_to_moderate.",
      "suggested_fix": "Revise the cardiac expression claim."
    }
  ]
}
```

## 5. 为什么这是可扩展架构

如果以后要接真实数据库：

- 新增 `query_gwas_catalog`
- 新增 `query_opentargets_association`
- 新增 `query_gtex_expression`

它们都可以注册到 Tool Factory。

主流程不需要知道底层数据来自 mock、HTTP API，还是公司内部数据库。

## 6. 面试关键词

- Tool Factory
- Tool Registry
- Tool Executor
- Evidence Ledger
- Model Routing
- Strong Reviewer Model
- Claim-Evidence Alignment
- Fail-closed Workflow
- Mock-to-Production Replaceability

