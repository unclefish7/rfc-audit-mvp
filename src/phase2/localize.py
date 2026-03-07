"""
Phase 2 Localization 模块。

实现对单条 RFC property 的自上而下递归定位。
"""

import json
import os
from pathlib import Path
from typing import Any

import yaml

from .config import load_localization_config, LocalizationConfig
from .schema import AuditRecord, ContextItem, HistoryStep

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv
    # 加载项目根目录的 .env 文件
    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    # 如果没有安装 python-dotenv，跳过
    pass


class Localizer:
    """Localization 执行器。

    负责从 index tree root 开始递归定位相关代码，更新 AuditRecord。
    """

    def __init__(self, config_path: str = "config.yaml"):
        """初始化 Localizer。

        Args:
            config_path: 配置文件路径
        """
        # 加载配置
        self.config = load_localization_config(config_path)
        self.llm_config = self._load_llm_config(config_path)

        # 加载 index tree
        self.index_tree = self._load_index_tree()

        # 加载 function map
        self.function_map = self._load_function_map()

        # 计数器
        self.step_count = 0

    def _load_llm_config(self, config_path: str) -> dict[str, Any]:
        """加载 LLM 配置。

        Args:
            config_path: 配置文件路径

        Returns:
            LLM 配置字典
        """
        config_file = Path(config_path)
        if not config_file.exists():
            # 返回默认配置
            return {
                "provider": "deepseek",
                "model": "deepseek-chat",  # 使用 chat 模型以获得直接响应
                "base_url": "https://api.deepseek.com",
                "temperature": 0.0,
                "max_tokens": 1024,
                "timeout_sec": 60,
            }

        with open(config_file, "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f) or {}

        return config_data.get("llm", {})

    def _load_index_tree(self) -> dict[str, Any]:
        """加载语义索引树。

        Returns:
            索引树根节点
        """
        index_path = Path(self.config.index_json)
        if not index_path.exists():
            raise FileNotFoundError(f"Index file not found: {self.config.index_json}")

        with open(index_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_function_map(self) -> dict[tuple[str, str], dict[str, Any]]:
        """加载函数源码映射。

        Returns:
            (file_path, function_name) -> function_item 的映射
        """
        functions_path = Path(self.config.extracted_functions_json)
        if not functions_path.exists():
            print(
                f"Warning: extracted_functions.json not found: {self.config.extracted_functions_json}"
            )
            return {}

        with open(functions_path, "r", encoding="utf-8") as f:
            functions_data = json.load(f)

        # 建立 (file, name) -> item 映射
        function_map = {}
        for item in functions_data:
            file_path = item.get("file", "")
            name = item.get("name", "")
            if file_path and name:
                function_map[(file_path, name)] = item

        return function_map

    def _call_localize_llm(
        self, rfc_section: str, entries: list[dict[str, Any]], top_k: int
    ) -> list[str]:
        """调用 LLM 进行 localization。

        Args:
            rfc_section: RFC 要求文本
            entries: 当前层的 entry 列表
            top_k: 最多选择多少个

        Returns:
            选中的 entry 名称列表
        """
        # 构造 prompt
        entries_text = ""
        for i, entry in enumerate(entries, 1):
            entries_text += f"{i}. Name: {entry['name']}\n"
            entries_text += f"   Path: {entry['path']}\n"
            entries_text += f"   Type: {entry['type']}\n"
            entries_text += f"   Summary: {entry['summary']}\n\n"

        prompt = f"""You are analyzing a codebase to locate code related to an RFC requirement.

RFC Requirement:
{rfc_section}

Available Entries (maximum select {top_k}):
{entries_text}

Task: Select the most relevant entries (up to {top_k}) that are likely related to implementing or violating the RFC requirement.

Return your answer as a JSON object with a "selected" field containing a list of entry names:
{{"selected": ["name1", "name2"]}}

Only return the JSON object, no additional text."""

        # 调用 LLM (使用 requests 直接调用，类似 indexing_agent.py)
        try:
            import requests
        except ImportError:
            print("[ERROR] 缺少 requests，请先执行: pip install requests")
            return []

        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not api_key:
            print("Warning: DEEPSEEK_API_KEY not set in .env file, returning empty selection")
            return []

        # 优先使用环境变量中的 base_url，其次使用配置文件中的
        base_url = os.getenv("DEEPSEEK_BASE_URL") or self.llm_config.get(
            "base_url", "https://api.deepseek.com"
        )

        # 构建 API endpoint
        endpoint = base_url.rstrip("/") + "/chat/completions"
        
        # 构建请求 payload
        model = self.llm_config.get("model", "deepseek-chat")
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a code analysis assistant. Always return valid JSON in the requested format.",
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
            timeout_sec = self.llm_config.get("timeout_sec", 60)
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout_sec)
            resp.raise_for_status()
            data = resp.json()
            
            # 提取响应内容
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            content = (content or "").strip()
            
            if not content:
                print("Warning: LLM returned empty response")
                return []
            
            # 尝试解析 JSON
            try:
                # 提取 JSON（可能被包裹在其他文本中）
                json_start = content.find("{")
                json_end = content.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    result = json.loads(json_str)
                    selected = result.get("selected", [])
                    return selected if isinstance(selected, list) else []
                else:
                    print(f"Warning: No JSON found in LLM response.")
                    print(f"Model: {model}")
                    print(f"Response content: {content[:300]}")
                    return []
            except json.JSONDecodeError as e:
                print(f"Warning: Failed to parse LLM response as JSON: {e}")
                print(f"Model: {model}")
                print(f"Response: {content[:300]}")
                return []

        except requests.exceptions.RequestException as e:
            print(f"Warning: LLM API call failed: {e}")
            return []
        except Exception as e:
            print(f"Warning: Unexpected error during LLM call: {e}")
            return []

    def _build_entries(self, node: dict[str, Any]) -> list[dict[str, Any]]:
        """构建当前节点的 entries 列表。

        Args:
            node: 当前节点

        Returns:
            entries 列表，每项包含 identifier/type/summary
            identifier 是用于匹配的唯一标识符（对于 file/directory/repo 是 path，对于 function 是 name）
        """
        children = node.get("children", [])
        entries = []

        for child in children:
            child_type = child.get("type", "")
            # 根据类型决定使用 path 还是 name 作为标识符
            if child_type in ["repo", "directory", "file"]:
                identifier = child.get("path", "")
            elif child_type == "function":
                identifier = child.get("name", "")
            else:
                identifier = ""

            entry = {
                "name": identifier,  # 保持字段名为 name，但内容是 identifier
                "path": child.get("path", ""),  # 保留 path 字段（如果有）
                "type": child_type,
                "summary": child.get("summary", ""),
            }
            entries.append(entry)

        return entries

    def _append_localization_history(
        self,
        record: AuditRecord,
        rfc_section: str,
        entries: list[dict[str, Any]],
        selected: list[str],
    ) -> None:
        """追加一条 LOCALIZATION history。

        Args:
            record: 审计记录
            rfc_section: RFC 要求文本
            entries: 当前层 entries
            selected: 选中的名称列表
        """
        history_step = HistoryStep(
            stage="LOCALIZATION",
            input={"rfc_section": rfc_section, "entries": entries},
            output={"selected": selected},
        )
        record.add_history_step(history_step)

    def _add_function_context(
        self, record: AuditRecord, file_path: str, function_name: str
    ) -> None:
        """添加函数到 context_pool。

        Args:
            record: 审计记录
            file_path: 文件路径
            function_name: 函数名
        """
        # 查找函数源码
        key = (file_path, function_name)
        function_item = self.function_map.get(key)

        if not function_item:
            print(
                f"Warning: Function source not found: {function_name} in {file_path}"
            )
            return

        # 获取源码
        code = function_item.get("code", "")
        if not code:
            print(
                f"Warning: Function code is empty: {function_name} in {file_path}"
            )
            return

        # 创建 ContextItem
        context_item = ContextItem(
            kind="function", path=file_path, name=function_name, content=code
        )

        # 添加到 context_pool
        record.add_context(context_item)

    def _walk(self, node: dict[str, Any], record: AuditRecord, current_file_path: str = "") -> None:
        """递归遍历节点执行 localization。

        Args:
            node: 当前节点
            record: 审计记录
            current_file_path: 当前文件路径（用于追踪到函数时的文件位置）
        """
        # 检查是否超过 max_steps
        if self.step_count >= self.config.max_steps:
            print(f"Warning: Reached max_steps ({self.config.max_steps}), stopping")
            return

        # 检查是否有 children
        children = node.get("children", [])
        if not children:
            return

        # 构建 entries
        entries = self._build_entries(node)
        if not entries:
            return

        # 调用 LLM
        rfc_section = record.property.text
        selected = self._call_localize_llm(rfc_section, entries, self.config.top_k)

        # 记录 history
        self._append_localization_history(record, rfc_section, entries, selected)
        self.step_count += 1

        # 如果 selected 为空，停止递归
        if not selected:
            return

        # 处理每个 selected
        for identifier in selected:
            # 在 children 中查找匹配的 entry
            # 需要根据类型使用不同的字段进行匹配
            matched_child = None
            for child in children:
                child_type = child.get("type", "")
                if child_type in ["repo", "directory", "file"]:
                    # 使用 path 匹配
                    if child.get("path", "") == identifier:
                        matched_child = child
                        break
                elif child_type == "function":
                    # 使用 name 匹配
                    if child.get("name", "") == identifier:
                        matched_child = child
                        break

            if not matched_child:
                print(f"Warning: Selected entry not found in children: {identifier}")
                continue

            # 根据类型处理
            child_type = matched_child.get("type", "")

            if child_type in ["repo", "directory"]:
                # 递归进入目录或 repo
                self._walk(matched_child, record, current_file_path)
            elif child_type == "file":
                # 更新当前文件路径，然后递归进入文件
                file_path = matched_child.get("path", "")
                self._walk(matched_child, record, file_path)
            elif child_type == "function":
                # 添加到 context_pool
                function_name = matched_child.get("name", "")
                # 使用从父节点传递下来的 file_path
                if current_file_path:
                    self._add_function_context(record, current_file_path, function_name)
                else:
                    print(f"Warning: Function {function_name} has no file path context")

    def run(self, record: AuditRecord) -> AuditRecord:
        """执行 localization，更新 AuditRecord。

        Args:
            record: 已创建的审计记录

        Returns:
            更新后的审计记录
        """
        # 重置计数器
        self.step_count = 0

        # 从 root 开始递归
        # index_tree 的结构是 {generated_at, repo_hash, repo_summary, root}
        # 我们需要传入 root 节点
        root_node = self.index_tree.get("root", self.index_tree)
        self._walk(root_node, record)

        return record
