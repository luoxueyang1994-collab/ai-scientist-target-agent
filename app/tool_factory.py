from __future__ import annotations

import inspect
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


JsonDict = dict[str, Any]
ToolCallable = Callable[..., JsonDict]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: JsonDict
    output_schema: JsonDict
    tags: tuple[str, ...] = ()
    version: str = "0.1.0"
    risk_level: str = "low"
    implementation: str = "mock"
    owner: str = "ai-scientist"


@dataclass
class RegisteredTool:
    spec: ToolSpec
    func: ToolCallable
    signature: inspect.Signature = field(init=False)

    def __post_init__(self) -> None:
        self.signature = inspect.signature(self.func)


@dataclass
class ToolExecution:
    call_id: str
    tool_name: str
    arguments: JsonDict
    ok: bool
    result: JsonDict | None
    error: str | None
    latency_ms: int

    def to_dict(self) -> JsonDict:
        return {
            "call_id": self.call_id,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "ok": self.ok,
            "result": self.result,
            "error": self.error,
            "latency_ms": self.latency_ms,
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, spec: ToolSpec) -> Callable[[ToolCallable], ToolCallable]:
        def decorator(func: ToolCallable) -> ToolCallable:
            if spec.name in self._tools:
                raise ValueError(f"Tool already registered: {spec.name}")
            self._tools[spec.name] = RegisteredTool(spec=spec, func=func)
            return func

        return decorator

    def get(self, name: str) -> RegisteredTool:
        try:
            return self._tools[name]
        except KeyError as exc:
            known = ", ".join(sorted(self._tools))
            raise KeyError(f"Unknown tool '{name}'. Known tools: {known}") from exc

    def list_specs(self, *, include_internal: bool = True) -> list[ToolSpec]:
        specs = [tool.spec for tool in self._tools.values()]
        if include_internal:
            return specs
        return [spec for spec in specs if "internal" not in spec.tags]

    def describe_for_agent(self) -> list[JsonDict]:
        return [
            {
                "name": spec.name,
                "description": spec.description,
                "input_schema": spec.input_schema,
                "output_schema": spec.output_schema,
                "tags": list(spec.tags),
                "version": spec.version,
                "risk_level": spec.risk_level,
                "implementation": spec.implementation,
            }
            for spec in self.list_specs()
        ]


class ToolExecutor:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def execute(self, tool_name: str, arguments: JsonDict) -> ToolExecution:
        call_id = f"tool_{uuid.uuid4().hex[:10]}"
        start = time.perf_counter()
        try:
            tool = self.registry.get(tool_name)
            self._validate_arguments(tool.spec.input_schema, arguments)
            result = tool.func(**arguments)
            self._validate_output(tool.spec.output_schema, result)
            return ToolExecution(
                call_id=call_id,
                tool_name=tool_name,
                arguments=arguments,
                ok=True,
                result=result,
                error=None,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        except Exception as exc:  # noqa: BLE001 - tool errors must be captured, not leaked.
            return ToolExecution(
                call_id=call_id,
                tool_name=tool_name,
                arguments=arguments,
                ok=False,
                result=None,
                error=str(exc),
                latency_ms=int((time.perf_counter() - start) * 1000),
            )

    @staticmethod
    def _validate_arguments(schema: JsonDict, arguments: JsonDict) -> None:
        required = schema.get("required", [])
        properties = schema.get("properties", {})
        for field_name in required:
            if field_name not in arguments:
                raise ValueError(f"Missing required argument: {field_name}")
        for field_name, value in arguments.items():
            expected = properties.get(field_name, {}).get("type")
            if expected:
                _validate_type(field_name, value, expected)

    @staticmethod
    def _validate_output(schema: JsonDict, output: JsonDict) -> None:
        if not isinstance(output, dict):
            raise ValueError("Tool output must be a JSON object")
        required = schema.get("required", [])
        for field_name in required:
            if field_name not in output:
                raise ValueError(f"Tool output missing required field: {field_name}")


def _validate_type(field_name: str, value: Any, expected: str) -> None:
    type_map = {
        "string": str,
        "number": (int, float),
        "integer": int,
        "boolean": bool,
        "object": dict,
        "array": list,
    }
    python_type = type_map.get(expected)
    if python_type and not isinstance(value, python_type):
        raise TypeError(f"Field '{field_name}' expected {expected}, got {type(value).__name__}")

