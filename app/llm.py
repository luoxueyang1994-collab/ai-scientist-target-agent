from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from app.config import Settings


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class LLMResponse:
    role: str
    model: str
    text: str
    used_remote_model: bool


class OpenAICompatibleClient:
    def chat(
        self,
        *,
        api_key: str | None,
        api_key_name: str,
        base_url: str,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        if not api_key:
            raise LLMUnavailable(f"{api_key_name} is not configured.")

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{base_url.rstrip('/')}/chat/completions",
            data=data,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "ai-scientist-target-agent/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LLMUnavailable(f"LLM HTTP error {exc.code}: {detail[:500]}") from exc
        except Exception as exc:  # noqa: BLE001
            raise LLMUnavailable(f"LLM request failed: {exc}") from exc

        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable(f"Unexpected LLM response shape: {body}") from exc


class ModelRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = OpenAICompatibleClient()

    def chat(self, role: str, messages: list[dict[str, str]], temperature: float = 0.2) -> LLMResponse:
        model = self.model_for_role(role)
        api_key, base_url = self.endpoint_for_role(role)
        text = self.client.chat(
            api_key=api_key,
            api_key_name="GPT55_API_KEY" if role in {"reviewer", "druggability"} else "OPENAI_API_KEY",
            base_url=base_url,
            model=model,
            messages=messages,
            temperature=temperature,
        )
        return LLMResponse(role=role, model=model, text=text, used_remote_model=True)

    def model_for_role(self, role: str) -> str:
        if role == "reviewer":
            return self.settings.reviewer_model
        if role == "druggability":
            return self.settings.druggability_model
        if role == "planner":
            return self.settings.planner_model
        if role == "writer":
            return self.settings.writer_model
        return self.settings.writer_model

    def endpoint_for_role(self, role: str) -> tuple[str | None, str]:
        if role in {"reviewer", "druggability"}:
            return self.settings.gpt55_api_key, self.settings.gpt55_base_url
        return self.settings.openai_api_key, self.settings.openai_base_url


def parse_json_object(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return json.loads(fenced.group(1))

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("No JSON object found in LLM output.")


def parse_json_array(text: str) -> list[dict[str, Any]]:
    try:
        value = json.loads(text)
        if isinstance(value, list):
            return value
        if isinstance(value, dict) and isinstance(value.get("tool_calls"), list):
            return value["tool_calls"]
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\[.*?\]|\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        value = json.loads(fenced.group(1))
        if isinstance(value, list):
            return value
        if isinstance(value, dict) and isinstance(value.get("tool_calls"), list):
            return value["tool_calls"]

    raise ValueError("No JSON array found in LLM output.")
