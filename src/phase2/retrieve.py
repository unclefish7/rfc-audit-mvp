"""
Phase 2 Retrieve 模块。

实现对已有 AuditRecord 执行一次 retrieval，获取更多上下文。
"""

import json
import os
from pathlib import Path
from typing import Any

import yaml

from .config import RetrieveConfig, load_retrieve_config
from .retrieval_index import RetrievalIndex
from .schema import AuditRecord, ContextItem, HistoryStep

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv

    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass


class Retriever:
    """Retrieval 执行器。"""

    def __init__(self, config_path: str = "config.yaml") -> None:
        """初始化 Retriever。

        Args:
            config_path: 配置文件路径
        """
        self.config: RetrieveConfig = load_retrieve_config(config_path)
        self.llm_config = self._load_llm_config(config_path)
        self.retrieval_index = RetrievalIndex(config_path)
        
        # 构建索引
        print("正在构建 retrieval 索引...")
        self.retrieval_index.build()
        print("索引构建完成")

    def _load_llm_config(self, config_path: str) -> dict[str, Any]:
        """加载 LLM 通用配置。

        Args:
            config_path: 配置文件路径

        Returns:
            LLM 配置字典
        """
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

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config_data: dict[str, Any] = yaml.safe_load(f) or {}
        except Exception:
            return {
                "provider": "deepseek",
                "model": "deepseek-chat",
                "base_url": "https://api.deepseek.com",
                "temperature": 0.0,
                "max_tokens": 1024,
                "timeout_sec": 60,
            }

        llm_config = config_data.get("llm", {})
        if not isinstance(llm_config, dict):
            llm_config = {}

        return {
            "provider": llm_config.get("provider", "deepseek"),
            "model": llm_config.get("model", "deepseek-chat"),
            "base_url": llm_config.get("base_url", "https://api.deepseek.com"),
            "temperature": llm_config.get("temperature", 0.0),
            "max_tokens": llm_config.get("max_tokens", 1024),
            "timeout_sec": llm_config.get("timeout_sec", 60),
        }

    def run(self, record: AuditRecord) -> AuditRecord:
        """执行一次 retrieval 操作。

        Args:
            record: 已有的审计记录

        Returns:
            更新后的审计记录
        """
        # 1. 构造 history 文本（保留最新的 history）
        history_text = self._build_history_text(record)
        
        # 2. 调用 LLM 生成 queries
        queries = self._call_retrieve_llm(
            property_text=record.property.text,
            history_text=history_text,
        )
        
        # 3. 执行 queries
        retrieved_items = self._execute_queries(queries)
        
        # 4. 追加到 context_pool
        record.add_contexts(retrieved_items)
        
        # 5. 追加 RETRIEVAL history
        self._append_retrieval_history(record, queries, retrieved_items)
        
        return record

    def _build_history_text(self, record: AuditRecord) -> str:
        """构造 history 文本，保留最新的 history。

        Args:
            record: 审计记录

        Returns:
            history 文本
        """
        if not record.history:
            return ""
        
        # 按时间顺序遍历 history，从最新的开始
        history_parts: list[str] = []
        total_chars = 0
        
        # 从后往前遍历（最新的先加入）
        for step in reversed(record.history):
            step_dict = {
                "stage": step.stage,
                "output": step.output,
            }
            step_text = json.dumps(step_dict, ensure_ascii=False, indent=2)
            step_len = len(step_text)
            
            # 检查是否超过限制
            if total_chars + step_len > self.config.max_history_chars:
                break
            
            history_parts.insert(0, step_text)
            total_chars += step_len
        
        return "\n\n".join(history_parts)

    def _call_retrieve_llm(
        self, property_text: str, history_text: str
    ) -> list[dict[str, str]]:
        """调用 LLM 生成 retrieval queries。

        Args:
            property_text: RFC 属性文本
            history_text: history 文本

        Returns:
            queries 列表
        """
        try:
            import requests
        except ImportError:
            print("警告: 缺少 requests 依赖，无法调用 LLM API")
            return []

        api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not api_key:
            print("警告: DEEPSEEK_API_KEY 未设置")
            return []

        prompt = self._build_prompt(property_text, history_text)

        base_url = os.getenv("DEEPSEEK_BASE_URL") or self.llm_config.get(
            "base_url", "https://api.deepseek.com"
        )
        endpoint = base_url.rstrip("/") + "/chat/completions"

        payload = {
            "model": self.llm_config.get("model", "deepseek-chat"),
            "messages": [
                {
                    "role": "system",
                    "content": "You are a code retrieval assistant. Always output valid JSON.",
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
            return self._parse_retrieve_response(str(content))
        except requests.exceptions.RequestException as e:
            print(f"警告: LLM API 调用失败: {e}")
            return []

    def _build_prompt(self, property_text: str, history_text: str) -> str:
        """构造 retrieval prompt。

        Args:
            property_text: RFC 属性文本
            history_text: history 文本

        Returns:
            prompt 文本
        """
        if self.config.prompt_language == "zh":
            return self._build_prompt_zh(property_text, history_text)
        else:
            return self._build_prompt_en(property_text, history_text)

    def _build_prompt_zh(self, property_text: str, history_text: str) -> str:
        """构造中文 retrieval prompt。"""
        max_queries = self.config.max_queries
        
        prompt = f"""你是一个代码审计助手。基于之前的推理链，你需要决定接下来需要检索哪些额外的上下文。

RFC 属性：
{property_text}

之前的推理历史：
{history_text}

可用工具：
1. Query(name) - 查询符号定义（函数/宏/类型）
2. Query_Callee(fun) - 查询某函数调用了哪些函数
3. Query_Caller(fun) - 查询哪些函数调用了某函数

请分析历史记录，决定接下来需要检索什么。最多生成 {max_queries} 个查询。

输出格式（必须是有效的 JSON）：
{{
  "queries": [
    {{"tool": "Query", "arg": "SYMBOL_NAME"}},
    {{"tool": "Query_Callee", "arg": "function_name"}},
    {{"tool": "Query_Caller", "arg": "function_name"}}
  ]
}}

注意：
- queries 可以为空 []
- tool 只能是 Query / Query_Callee / Query_Caller
- arg 是要查询的符号名或函数名
"""
        return prompt

    def _build_prompt_en(self, property_text: str, history_text: str) -> str:
        """构造英文 retrieval prompt。"""
        max_queries = self.config.max_queries
        
        prompt = f"""You are a code audit assistant. Based on the previous reasoning chain, you need to decide what additional context to retrieve next.

RFC Property:
{property_text}

Previous Reasoning History:
{history_text}

Available Tools:
1. Query(name) - Query symbol definition (function/macro/type)
2. Query_Callee(fun) - Query functions called by a function
3. Query_Caller(fun) - Query functions that call a function

Analyze the history and decide what to retrieve next. Generate at most {max_queries} queries.

Output Format (must be valid JSON):
{{
  "queries": [
    {{"tool": "Query", "arg": "SYMBOL_NAME"}},
    {{"tool": "Query_Callee", "arg": "function_name"}},
    {{"tool": "Query_Caller", "arg": "function_name"}}
  ]
}}

Note:
- queries can be empty []
- tool must be Query / Query_Callee / Query_Caller
- arg is the symbol or function name to query
"""
        return prompt

    def _parse_retrieve_response(self, content: str) -> list[dict[str, str]]:
        """解析 LLM 返回的 retrieval 结果。

        Args:
            content: LLM 返回的文本

        Returns:
            queries 列表
        """
        # 尝试直接解析 JSON
        try:
            data = json.loads(content)
            if isinstance(data, dict) and "queries" in data:
                queries = data["queries"]
                if isinstance(queries, list):
                    return self._validate_queries(queries)
        except json.JSONDecodeError:
            pass
        
        # 尝试提取 JSON 片段
        import re
        json_match = re.search(r'\{.*"queries".*\}', content, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group(0))
                if isinstance(data, dict) and "queries" in data:
                    queries = data["queries"]
                    if isinstance(queries, list):
                        return self._validate_queries(queries)
            except json.JSONDecodeError:
                pass
        
        return []

    def _validate_queries(self, queries: list[Any]) -> list[dict[str, str]]:
        """验证并过滤 queries。

        Args:
            queries: 未验证的 queries 列表

        Returns:
            验证后的 queries 列表
        """
        valid_queries: list[dict[str, str]] = []
        valid_tools = {"Query", "Query_Callee", "Query_Caller"}
        
        for query in queries:
            if not isinstance(query, dict):
                continue
            
            tool = query.get("tool", "")
            arg = query.get("arg", "")
            
            if tool in valid_tools and isinstance(arg, str) and arg.strip():
                valid_queries.append({
                    "tool": tool,
                    "arg": arg.strip(),
                })
                
                # 限制最大数量
                if len(valid_queries) >= self.config.max_queries:
                    break
        
        return valid_queries

    def _execute_queries(self, queries: list[dict[str, str]]) -> list[ContextItem]:
        """执行查询操作。

        Args:
            queries: 查询列表

        Returns:
            查询到的 ContextItem 列表
        """
        all_items: list[ContextItem] = []
        
        for query in queries:
            tool = query["tool"]
            arg = query["arg"]
            
            try:
                if tool == "Query":
                    items = self.retrieval_index.query_symbol(arg)
                elif tool == "Query_Callee":
                    items = self.retrieval_index.query_callees(arg)
                elif tool == "Query_Caller":
                    items = self.retrieval_index.query_callers(arg)
                else:
                    items = []
                
                all_items.extend(items)
            except Exception as e:
                print(f"警告: 执行查询 {tool}({arg}) 失败: {e}")
        
        return all_items

    def _append_retrieval_history(
        self,
        record: AuditRecord,
        queries: list[dict[str, str]],
        retrieved_items: list[ContextItem],
    ) -> None:
        """追加 RETRIEVAL history。

        Args:
            record: 审计记录
            queries: 查询列表
            retrieved_items: 查询到的项
        """
        # 构造 retrieved 简要信息（不包含 content）
        retrieved_brief = [
            {
                "kind": item.kind,
                "path": item.path,
                "name": item.name,
            }
            for item in retrieved_items
        ]
        
        history_step = HistoryStep(
            stage="RETRIEVAL",
            input={},  # RETRIEVAL 不保存 input
            output={
                "queries": queries,
                "retrieved": retrieved_brief,
            },
        )
        
        record.add_history_step(history_step)
