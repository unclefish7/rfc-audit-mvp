"""
Phase 2 Detection 模块。

实现对已经过 localization 的 AuditRecord 执行一次最小检测判断。
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .schema import AuditRecord, HistoryStep

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv

    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass


@dataclass
class DetectionConfig:
    """Detection 配置。"""

    max_code_chars: int
    prompt_language: str
    empty_context_label: str


def load_detection_config(config_path: str = "config.yaml") -> DetectionConfig:
    """从 config.yaml 读取 phase2_detection 配置。"""
    default_max_code_chars = 20000
    default_prompt_language = "zh"
    default_empty_context_label = "UNKNOWN"

    config_file = Path(config_path)
    if not config_file.exists():
        return DetectionConfig(
            max_code_chars=default_max_code_chars,
            prompt_language=default_prompt_language,
            empty_context_label=default_empty_context_label,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return DetectionConfig(
            max_code_chars=default_max_code_chars,
            prompt_language=default_prompt_language,
            empty_context_label=default_empty_context_label,
        )

    detection_data = config_data.get("phase2_detection", {})
    if not isinstance(detection_data, dict):
        detection_data = {}

    max_code_chars = detection_data.get("max_code_chars", default_max_code_chars)
    prompt_language = detection_data.get("prompt_language", default_prompt_language)
    empty_context_label = detection_data.get(
        "empty_context_label", default_empty_context_label
    )

    label = str(empty_context_label).strip().upper() or "UNKNOWN"
    if label not in {"YES", "NO", "UNKNOWN"}:
        label = "UNKNOWN"

    language = str(prompt_language).strip().lower() or "zh"
    if language not in {"zh", "en"}:
        language = "zh"

    return DetectionConfig(
        max_code_chars=max(1, int(max_code_chars)),
        prompt_language=language,
        empty_context_label=label,
    )


class Detector:
    """Detection 执行器。"""

    def __init__(self, config_path: str = "config.yaml"):
        self.config = load_detection_config(config_path)
        self.llm_config = self._load_llm_config(config_path)

    def _load_llm_config(self, config_path: str) -> dict[str, Any]:
        """加载 LLM 通用配置。"""
        config_file = Path(config_path)
        if not config_file.exists():
            return {
                "provider": "deepseek",
                "model": "deepseek-chat",
                "base_url": "https://api.deepseek.com",
                "temperature": 0.0,
                "max_tokens": 1024,
                "timeout_sec": 60,
            }

        with open(config_file, "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f) or {}

        llm_data = config_data.get("llm", {})
        return llm_data if isinstance(llm_data, dict) else {}

    def _build_code_context(self, record: AuditRecord) -> str:
        """从 context_pool 顺序拼接最小代码上下文。"""
        supported_kinds = {"function", "macro", "type"}
        chunks: list[str] = []

        for item in record.context_pool:
            kind = (item.kind or "").strip().lower()
            if kind not in supported_kinds:
                continue

            kind_tag = kind.upper()
            path = item.path or "<unknown>"
            name = item.name or "<unknown>"
            content = item.content or ""
            chunk = f"[{kind_tag}] {path}::{name}\n{content}\n"
            chunks.append(chunk)

        code = "\n".join(chunks).strip()
        if len(code) > self.config.max_code_chars:
            return code[: self.config.max_code_chars]
        return code

    def _build_history_code_refs(self, record: AuditRecord) -> str:
        """构建写入 history 的精简代码引用（path::name）。"""
        supported_kinds = {"function", "macro", "type"}
        refs: list[str] = []

        for item in record.context_pool:
            kind = (item.kind or "").strip().lower()
            if kind not in supported_kinds:
                continue

            kind_tag = kind.upper()
            path = item.path or "<unknown>"
            name = item.name or "<unknown>"
            refs.append(f"[{kind_tag}] {path}::{name}")

        return "\n".join(refs)

    def _build_prompt(self, rfc_section: str, code: str) -> str:
        """构造 detection prompt。"""
        if self.config.prompt_language == "en":
            return f"""Given a document section and the source code, determine whether the code satisfies the described behavior.

Document Section:
{rfc_section}

Source Code:
{code}

Return a JSON object in this exact shape:
{{
  \"label\": \"YES\" | \"NO\" | \"UNKNOWN\",
  \"reason\": \"brief reason\"
}}

Rules:
- Use YES if code matches the requirement.
- Use NO if code does not match, and provide a brief reason.
- Use UNKNOWN if extra context is needed.
- Output JSON only.
"""

        return f"""给定一个文档要求和源码，判断代码是否满足该行为要求。

文档要求:
{rfc_section}

源码:
{code}

请仅返回一个 JSON 对象，格式必须是:
{{
  \"label\": \"YES\" | \"NO\" | \"UNKNOWN\",
  \"reason\": \"brief reason\"
}}

规则:
- YES: 当前代码满足要求。
- NO: 当前代码不满足要求，并给出简短原因。
- UNKNOWN: 当前上下文不足，需要更多上下文。
- 只输出 JSON，不要输出其他文本。
"""

    def _normalize_label(self, label: str) -> str:
        value = (label or "").strip().upper()
        if value in {"YES", "NO", "UNKNOWN"}:
            return value
        return "UNKNOWN"

    def _trim_reason(self, reason: str, fallback: str) -> str:
        text = (reason or "").strip()
        if not text:
            return fallback
        text = re.sub(r"\s+", " ", text)
        if len(text) > 240:
            return text[:240]
        return text

    def _extract_json_object(self, text: str) -> dict[str, Any] | None:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None

        candidate = text[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return None
        return None

    def _parse_detection_response(self, text: str) -> tuple[str, str]:
        """容错解析 label/reason。"""
        content = (text or "").strip()
        if not content:
            return "UNKNOWN", "Empty model response."

        json_obj = self._extract_json_object(content)
        if json_obj is not None:
            label = self._normalize_label(str(json_obj.get("label", "")))
            reason = self._trim_reason(
                str(json_obj.get("reason", "")),
                fallback="Model returned JSON without reason.",
            )
            return label, reason

        match = re.search(r"\b(YES|NO|UNKNOWN)\b", content, flags=re.IGNORECASE)
        if match:
            label = self._normalize_label(match.group(1))
            reason = self._trim_reason(content, fallback="Parsed from non-JSON output.")
            return label, reason

        return "UNKNOWN", "Failed to parse model output."

    def _call_detection_llm(self, rfc_section: str, code: str) -> tuple[str, str]:
        """调用 LLM 执行一次 detection。"""
        try:
            import requests
        except ImportError:
            return "UNKNOWN", "Missing dependency: requests."

        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not api_key:
            return "UNKNOWN", "DEEPSEEK_API_KEY is not set."

        prompt = self._build_prompt(rfc_section, code)

        base_url = os.getenv("DEEPSEEK_BASE_URL") or self.llm_config.get(
            "base_url", "https://api.deepseek.com"
        )
        endpoint = base_url.rstrip("/") + "/chat/completions"

        payload = {
            "model": self.llm_config.get("model", "deepseek-chat"),
            "messages": [
                {
                    "role": "system",
                    "content": "You are a code audit assistant. Always output valid JSON in the requested format.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": self.llm_config.get("temperature", 0.0),
            "max_tokens": self.llm_config.get("max_tokens", 1024),
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            timeout_sec = int(self.llm_config.get("timeout_sec", 60))
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout_sec)
            resp.raise_for_status()
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            return self._parse_detection_response(str(content))
        except requests.exceptions.RequestException as e:
            return "UNKNOWN", f"LLM API call failed: {e}"
        except Exception as e:
            return "UNKNOWN", f"Unexpected detection error: {e}"

    def _append_detection_history(
        self,
        record: AuditRecord,
        rfc_section: str,
        code: str,
        label: str,
        reason: str,
    ) -> None:
        """按固定格式追加 DETECTION history。"""
        step = HistoryStep(
            stage="DETECTION",
            input={"rfc_section": rfc_section, "code": code},
            output={
                "label": self._normalize_label(label),
                "reason": self._trim_reason(reason, fallback="No reason."),
            },
        )
        record.add_history_step(step)

    def run(self, record: AuditRecord) -> AuditRecord:
        """执行一次最小 detection。"""
        rfc_section = record.property.text
        code = self._build_code_context(record)
        history_code = self._build_history_code_refs(record)

        if not code:
            self._append_detection_history(
                record,
                rfc_section,
                history_code,
                self.config.empty_context_label,
                "No code context is available.",
            )
            return record

        label, reason = self._call_detection_llm(rfc_section, code)
        self._append_detection_history(record, rfc_section, history_code, label, reason)
        return record
