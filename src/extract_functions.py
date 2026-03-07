#!/usr/bin/env python3
"""
基于 Tree-sitter 的 C 函数定义抽取器。

输出格式与历史脚本保持一致：
- name
- start_line (1-based)
- end_line (1-based)
- code
- file (在主流程中补充)
"""

import json
from pathlib import Path
from typing import Any

import yaml

try:
    from tree_sitter import Language, Parser
    import tree_sitter_c as ts_c
except ImportError as exc:
    raise ImportError(
        "tree-sitter 相关依赖未安装。请运行: pip install tree-sitter tree-sitter-c"
    ) from exc


def load_config(repo_root: Path) -> dict[str, Any]:
    """从 config.yaml 加载配置。"""
    config_path = repo_root / "config.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"config.yaml not found at {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config


class CFunctionExtractor:
    """使用 Tree-sitter 抽取 C 函数定义。"""

    def __init__(self) -> None:
        self.parser = Parser()
        try:
            language = Language(ts_c.language())
            self.parser.language = language
        except Exception as e:
            raise RuntimeError(f"初始化 tree-sitter C 解析器失败: {e}")

    def extract_functions(self, source: bytes, max_code_chars: int) -> list[dict[str, Any]]:
        """从源码中抽取函数定义。"""
        tree = self.parser.parse(source)
        functions: list[dict[str, Any]] = []
        self._walk(tree.root_node, source, max_code_chars, functions)
        return functions

    def _walk(
        self,
        node: Any,
        source: bytes,
        max_code_chars: int,
        functions: list[dict[str, Any]],
    ) -> None:
        if node.type == "function_definition":
            func = self._build_function_item(node, source, max_code_chars)
            if func is not None:
                functions.append(func)

        for child in node.children:
            self._walk(child, source, max_code_chars, functions)

    def _build_function_item(
        self, node: Any, source: bytes, max_code_chars: int
    ) -> dict[str, Any] | None:
        name = self._extract_function_name(node, source)
        if not name:
            return None

        code = source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
        if len(code) > max_code_chars:
            code = code[:max_code_chars] + "\n...<truncated>"

        return {
            "name": name,
            "start_line": node.start_point[0] + 1,
            "end_line": node.end_point[0] + 1,
            "code": code,
        }

    def _extract_function_name(self, func_node: Any, source: bytes) -> str | None:
        """从 function_definition 节点中提取函数名。"""
        declarator = func_node.child_by_field_name("declarator")
        if declarator is None:
            return None

        identifier = self._find_identifier_in_declarator(declarator)
        if identifier is None:
            return None

        return source[identifier.start_byte : identifier.end_byte].decode(
            "utf-8", errors="replace"
        )

    def _find_identifier_in_declarator(self, node: Any) -> Any | None:
        """在声明器子树中查找函数名标识符。"""
        if node.type == "identifier":
            return node

        # 函数名通常在 declarator 链上，优先走 named_children 保持稳定。
        for child in node.named_children:
            found = self._find_identifier_in_declarator(child)
            if found is not None:
                return found

        for child in node.children:
            found = self._find_identifier_in_declarator(child)
            if found is not None:
                return found

        return None


def extract_functions(file_path: Path, max_code_chars: int) -> list[dict[str, Any]]:
    """从单个 C 文件中抽取函数定义。"""
    try:
        with open(file_path, "rb") as f:
            content = f.read()
    except Exception as e:
        print(f"    [ERROR] Failed to read {file_path}: {e}")
        return []

    try:
        extractor = CFunctionExtractor()
        functions = extractor.extract_functions(content, max_code_chars)
        return functions
    except Exception as e:
        print(f"    [ERROR] Failed to analyze {file_path}: {e}")
        return []


def collect_files_to_process(
    lwip_root: Path, scope_files: list[str], include_headers: bool
) -> list[tuple[str, Path]]:
    """
    根据配置项收集待处理文件。
    支持两种 scope_files 条目：
    1) 文件路径: src/core/ipv4/igmp.c
    2) 目录路径: src/core/ipv4/  -> 自动展开该目录下所有 .c（以及可选 .h）
    """
    suffixes = {".c"}
    if include_headers:
        suffixes.add(".h")

    collected: dict[str, Path] = {}

    for entry in scope_files:
        rel_entry = entry.strip().replace("\\", "/")
        if not rel_entry:
            continue

        target_path = (lwip_root / rel_entry).resolve()

        if target_path.is_dir():
            # 目录模式：递归展开目录及所有子目录下的文件
            for child in sorted(target_path.rglob("*"), key=lambda p: p.as_posix()):
                if child.is_file() and child.suffix in suffixes:
                    rel_path = child.relative_to(lwip_root).as_posix()
                    collected[rel_path] = child
            continue

        if target_path.is_file():
            if target_path.suffix in suffixes:
                rel_path = target_path.relative_to(lwip_root).as_posix()
                collected[rel_path] = target_path
            continue

        print(f"[WARN] Path not found: {lwip_root / rel_entry}")

    return [(rel_path, collected[rel_path]) for rel_path in sorted(collected.keys())]


def main() -> None:
    """主函数。"""
    repo_root = Path(__file__).resolve().parents[1]

    print("RFC Audit - C Function Extractor (Tree-sitter)")
    print(f"Repository root: {repo_root}")
    print()

    # 加载配置
    try:
        config = load_config(repo_root)
    except FileNotFoundError as e:
        print(f"[ERROR] {e}")
        return

    # 解析配置
    lwip_root = repo_root / config["paths"]["lwip_root"]
    outputs_dir = repo_root / config["paths"]["outputs_dir"]
    scope_files = config["extract_functions"]["scope_files"]
    out_json_name = config["extract_functions"]["out_json"]
    max_code_chars = config["extract_functions"]["max_code_chars"]
    include_headers = config["extract_functions"].get("include_headers", False)

    # 创建输出目录
    outputs_dir.mkdir(parents=True, exist_ok=True)

    print(f"lwIP root: {lwip_root}")
    print(f"Output directory: {outputs_dir}")
    print(f"Include headers: {include_headers}")
    print()

    # 收集所需处理的文件（支持 scope_files 中配置目录）
    files_to_process = collect_files_to_process(lwip_root, scope_files, include_headers)

    print(f"Processing {len(files_to_process)} file(s):")
    print()

    all_functions: list[dict[str, Any]] = []

    for rel_path, full_path in files_to_process:
        print(f"  Processing: {rel_path}")
        functions = extract_functions(full_path, max_code_chars)

        # 添加 file 字段
        for func in functions:
            func["file"] = rel_path.replace("\\", "/")

        all_functions.extend(functions)
        print(f"    -> Extracted {len(functions)} function(s)")

    print()
    print(f"Total functions extracted: {len(all_functions)}")
    print()

    # 输出到 JSON
    output_file = outputs_dir / out_json_name
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_functions, f, indent=2, ensure_ascii=False)

    print(f"Output saved to: {output_file}")


if __name__ == "__main__":
    main()
