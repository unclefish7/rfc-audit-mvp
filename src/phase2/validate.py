"""
Phase 2 Validation 模块。

实现对已有 AuditRecord 执行一次"复核潜在 bug 是否为真实 violation"的操作。
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import yaml

from .config import ValidateConfig, load_validate_config
from .schema import AuditRecord, HistoryStep

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv

    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass


class Validator:
    """Validation 执行器。"""

    def __init__(self, config_path: str = "config.yaml"):
        """初始化 Validator。

        Args:
            config_path: 配置文件路径
        """
        self.config = load_validate_config(config_path)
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
        """从 context_pool 顺序拼接代码上下文。

        只拼接 kind 为 function/macro/type 的内容。

        Args:
            record: 审计记录

        Returns:
            拼接后的代码上下文字符串
        """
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

    def _build_history_text(self, record: AuditRecord) -> str:
        """构造精简的历史文本。

        只取每条 step 的 stage 和 output。

        Args:
            record: 审计记录

        Returns:
            精简的历史文本
        """
        history_items: list[dict[str, Any]] = []

        for step in record.history:
            history_items.append(
                {
                    "stage": step.stage,
                    "output": step.output,
                }
            )

        history_text = json.dumps(history_items, ensure_ascii=False, indent=2)
        if len(history_text) > self.config.max_history_chars:
            return history_text[: self.config.max_history_chars]
        return history_text

    def _extract_bug_from_history(self, record: AuditRecord) -> str:
        """从 history 提取最近的待复核 bug。

        策略：
        1. 从后往前遍历 record.history
        2. 找到最近的一条 stage == "DETECTION"
        3. 如果 label == "NO"，把 reason 作为 bug
        4. 否则兜底返回默认文本

        Args:
            record: 审计记录

        Returns:
            待复核的 bug 描述
        """
        for step in reversed(record.history):
            if step.stage == "DETECTION":
                output = step.output if isinstance(step.output, dict) else {}
                label = str(output.get("label", "")).strip().upper()
                reason = str(output.get("reason", "")).strip()

                if label == "NO" and reason:
                    return reason

        # 兜底：没有找到合适的 bug claim
        return "No explicit bug claim found in history."

    def _build_prompt(
        self, property_text: str, code: str, bug: str, history_text: str
    ) -> str:
        """构造 validation prompt。

        Args:
            property_text: RFC requirement
            code: 代码上下文
            bug: 待复核的 bug 描述
            history_text: 历史文本（可选补充）

        Returns:
            完整的 validation prompt
        """
        if self.config.prompt_language == "en":
            return f"""Review the functional bug and confirm whether it is a true violation of the specification or a false positive.

Document Section:
{property_text}

Code:
{code}

Functional Bug:
{bug}

Return a JSON object in this exact shape:
{{
  "label": "CONFIRMED" | "REJECTED",
  "reason": "brief reason"
}}

Rules:
- Use CONFIRMED if the bug is a true violation.
- Use REJECTED if it is a false positive or lacks sufficient evidence.
- Output JSON only.
"""

        # 中文 prompt
        return f"""复核以下功能性 bug，确认它是否为真实的规范违规，还是误报。

文档要求:
{property_text}

代码:
{code}

功能性 Bug:
{bug}

请仅返回一个 JSON 对象，格式必须是:
{{
  "label": "CONFIRMED" | "REJECTED",
  "reason": "brief reason"
}}

规则:
- CONFIRMED: 这个 bug 是真实的规范违规。
- REJECTED: 这是误报或证据不足。
- 只输出 JSON，不要输出其他文本。
"""

    def _parse_validate_response(self, text: str) -> tuple[str, str]:
        """容错解析 validation 响应。

        Args:
            text: LLM 响应文本

        Returns:
            (label, reason) 元组，label 为 CONFIRMED 或 REJECTED
        """
        content = (text or "").strip()
        if not content:
            return "REJECTED", "Empty model response."

        # 尝试解析 JSON
        json_obj = self._extract_json_object(content)
        if json_obj is not None:
            label = self._normalize_validate_label(str(json_obj.get("label", "")))
            reason = self._trim_reason(
                str(json_obj.get("reason", "")),
                fallback="Model returned JSON without reason.",
            )
            return label, reason

        # 尝试从文本中提取 CONFIRMED/REJECTED
        match = re.search(r"\b(CONFIRMED|REJECTED)\b", content, flags=re.IGNORECASE)
        if match:
            label = self._normalize_validate_label(match.group(1))
            reason = self._trim_reason(content, fallback="Parsed from non-JSON output.")
            return label, reason

        # 完全失败，兜底
        return "REJECTED", "Unable to confidently validate the reported bug."

    def _extract_json_object(self, text: str) -> dict[str, Any] | None:
        """从文本中提取 JSON 对象。"""
        # 尝试直接解析
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

        # 尝试提取 { ... } 片段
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

    def _normalize_validate_label(self, label: str) -> str:
        """归一化 validation label。"""
        value = (label or "").strip().upper()
        if value in {"CONFIRMED", "REJECTED"}:
            return value
        return "REJECTED"

    def _trim_reason(self, reason: str, fallback: str) -> str:
        """修剪 reason 字符串。"""
        text = (reason or "").strip()
        if not text:
            return fallback
        text = re.sub(r"\s+", " ", text)
        if len(text) > 240:
            return text[:240]
        return text

    def _call_validate_llm(
        self, property_text: str, code: str, bug: str, history_text: str
    ) -> tuple[str, str]:
        """调用 LLM 执行一次 validation。

        Args:
            property_text: RFC requirement
            code: 代码上下文
            bug: 待复核的 bug
            history_text: 历史文本

        Returns:
            (label, reason) 元组
        """
        try:
            import requests
        except ImportError:
            return "REJECTED", "Missing dependency: requests."

        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not api_key:
            return "REJECTED", "DEEPSEEK_API_KEY is not set."

        prompt = self._build_prompt(property_text, code, bug, history_text)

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
            resp = requests.post(
                endpoint, headers=headers, json=payload, timeout=timeout_sec
            )
            resp.raise_for_status()
            data = resp.json()
            content = (
                data.get("choices", [{}])[0].get("message", {}).get("content", "")
            )
            return self._parse_validate_response(str(content))
        except requests.exceptions.RequestException as e:
            return "REJECTED", f"LLM API call failed: {e}"
        except Exception as e:
            return "REJECTED", f"Unexpected validation error: {e}"

    def _append_validation_history(
        self, record: AuditRecord, bug: str, label: str, reason: str
    ) -> None:
        """按固定格式追加 VALIDATION history。

        格式：
        {
          "stage": "VALIDATION",
          "output": {
            "bug": "detected bug text",
            "label": "CONFIRMED | REJECTED",
            "reason": "brief reason"
          }
        }

        Args:
            record: 审计记录
            bug: 待复核的 bug
            label: CONFIRMED 或 REJECTED
            reason: 原因
        """
        step = HistoryStep(
            stage="VALIDATION",
            input={},  # VALIDATION history 不保存 input
            output={
                "bug": self._trim_reason(bug, fallback="No bug description."),
                "label": self._normalize_validate_label(label),
                "reason": self._trim_reason(reason, fallback="No reason."),
            },
        )
        record.add_history_step(step)

    def run(self, record: AuditRecord) -> AuditRecord:
        """执行一次最小 validation。

        Args:
            record: 审计记录

        Returns:
            更新后的审计记录
        """
        property_text = record.property.text
        code = self._build_code_context(record)
        history_text = self._build_history_text(record)
        bug = self._extract_bug_from_history(record)

        # 调用 LLM 执行 validation
        label, reason = self._call_validate_llm(property_text, code, bug, history_text)

        # 追加 VALIDATION history
        self._append_validation_history(record, bug, label, reason)

        return record
