"""
Phase 2 Retrieval 静态索引查询层。

提供基于 Tree-sitter 的静态索引构建和查询功能，支持：
- 函数定义查询
- 函数调用关系查询（callee/caller）
- 宏定义查询
- 类型定义查询

依赖：
- tree-sitter (pip install tree-sitter)
- tree-sitter-c (pip install tree-sitter-c)

使用示例：
    index = RetrievalIndex()
    index.build()
    
    # 查询符号定义（函数/宏/类型）
    results = index.query_symbol("dns_send")
    results = index.query_symbol("IGMP_MINLEN")
    results = index.query_symbol("ip_addr_t")
    
    # 查询某函数调用了哪些函数
    callees = index.query_callees("dns_send")
    
    # 查询哪些函数调用了某函数
    callers = index.query_callers("udp_sendto")
"""

from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from tree_sitter import Language, Parser
    import tree_sitter_c as ts_c
except ImportError:
    raise ImportError(
        "tree-sitter 相关依赖未安装。"
        "请运行: pip install tree-sitter tree-sitter-c"
    )

from .config import RetrievalConfig, load_retrieval_config
from .schema import ContextItem


class RetrievalIndex:
    """静态索引查询类。

    提供函数定义和调用关系的索引构建与查询功能。
    """

    def __init__(self, config_path: str = "config.yaml") -> None:
        """初始化索引。

        Args:
            config_path: 配置文件路径
        """
        self.config: RetrievalConfig = load_retrieval_config(config_path)
        self.parser: Parser = Parser()
        
        # 初始化 tree-sitter C 语言解析器
        # 新版 tree-sitter API: 直接使用 Language 对象
        try:
            language = Language(ts_c.language())
            self.parser.language = language
        except Exception as e:
            raise RuntimeError(f"初始化 tree-sitter C 解析器失败: {e}")

        # 索引数据结构
        # function_def_index: {函数名: [ContextItem, ...]}
        self.function_def_index: dict[str, list[ContextItem]] = {}
        
        # macro_def_index: {宏名: [ContextItem, ...]}
        self.macro_def_index: dict[str, list[ContextItem]] = {}
        
        # type_def_index: {类型名: [ContextItem, ...]}
        self.type_def_index: dict[str, list[ContextItem]] = {}
        
        # callee_index: {函数名: [被调用的函数名, ...]}
        self.callee_index: dict[str, list[str]] = {}
        
        # caller_index: {函数名: [调用它的函数名, ...]}
        self.caller_index: dict[str, list[str]] = {}

    def build(self) -> None:
        """构建索引。

        扫描源码目录，建立函数、宏、类型定义索引和调用关系索引。
        """
        # 1. 扫描源码文件
        source_files = self._scan_source_files()
        
        # 2. 解析每个文件，构建索引
        for source_file in source_files:
            self._parse_file(source_file)
        
        # 3. 从 callee_index 生成 caller_index
        self._build_caller_index()

    def query_symbol(self, name: str) -> list[ContextItem]:
        """查询符号定义（函数/宏/类型）。

        按顺序查找：function -> macro -> type

        Args:
            name: 符号名

        Returns:
            匹配的定义列表
        """
        result: list[ContextItem] = []
        
        # 1. 查找函数定义
        result.extend(self.function_def_index.get(name, []))
        
        # 2. 查找宏定义
        result.extend(self.macro_def_index.get(name, []))
        
        # 3. 查找类型定义
        result.extend(self.type_def_index.get(name, []))
        
        return result

    def query_callees(self, function_name: str) -> list[ContextItem]:
        """查询某函数调用了哪些函数。

        Args:
            function_name: 函数名

        Returns:
            被调用函数的定义列表
        """
        callee_names = self.callee_index.get(function_name, [])
        result: list[ContextItem] = []
        
        for callee_name in callee_names:
            result.extend(self.function_def_index.get(callee_name, []))
        
        return result

    def query_callers(self, function_name: str) -> list[ContextItem]:
        """查询哪些函数调用了某函数。

        Args:
            function_name: 函数名

        Returns:
            调用者函数的定义列表
        """
        caller_names = self.caller_index.get(function_name, [])
        result: list[ContextItem] = []
        
        for caller_name in caller_names:
            result.extend(self.function_def_index.get(caller_name, []))
        
        return result

    def _scan_source_files(self) -> list[Path]:
        """扫描源码目录，返回所有需要处理的源文件。

        Returns:
            源文件路径列表
        """
        source_root = Path(self.config.source_root)
        
        if not source_root.exists():
            raise FileNotFoundError(f"源码根目录不存在: {source_root}")
        
        # 扫描 .c 文件
        c_files = list(source_root.rglob("*.c"))
        
        # 如果配置要求包含头文件，也扫描 .h 文件
        if self.config.include_headers:
            h_files = list(source_root.rglob("*.h"))
            c_files.extend(h_files)
        
        return c_files

    def _parse_file(self, file_path: Path) -> None:
        """解析单个源文件，提取函数定义、宏定义、类型定义和调用关系。

        Args:
            file_path: 源文件路径
        """
        try:
            with open(file_path, "rb") as f:
                source_code = f.read()
        except Exception as e:
            print(f"警告: 读取文件 {file_path} 失败: {e}")
            return
        
        # 解析源码
        tree = self.parser.parse(source_code)
        root_node = tree.root_node
        
        # 遍历查找各类定义
        self._extract_definitions_from_node(root_node, file_path, source_code)

    def _extract_definitions_from_node(
        self, node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """从 AST 节点递归提取各类定义。

        Args:
            node: tree-sitter 节点
            file_path: 当前文件路径
            source_code: 源码字节流
        """
        # 查找函数定义节点
        if node.type == "function_definition":
            self._process_function_definition(node, file_path, source_code)
        
        # 查找宏定义节点
        elif self.config.enable_macro_index:
            if node.type in ("preproc_def", "preproc_function_def"):
                self._process_macro_definition(node, file_path, source_code)
        
        # 查找类型定义节点
        if self.config.enable_type_index:
            if node.type == "type_definition":
                self._process_type_definition(node, file_path, source_code)
            elif node.type == "struct_specifier" and self._has_struct_tag(node):
                self._process_struct_definition(node, file_path, source_code)
            elif node.type == "enum_specifier" and self._has_enum_tag(node):
                self._process_enum_definition(node, file_path, source_code)
        
        # 递归处理子节点
        for child in node.children:
            self._extract_definitions_from_node(child, file_path, source_code)

    def _process_function_definition(
        self, func_node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """处理函数定义节点。

        Args:
            func_node: 函数定义节点
            file_path: 文件路径
            source_code: 源码字节流
        """
        # 提取函数名
        function_name = self._extract_function_name(func_node)
        if not function_name:
            return
        
        # 提取函数内容（直接从 tree-sitter 解析结果）
        start_byte = func_node.start_byte
        end_byte = func_node.end_byte
        function_code = source_code[start_byte:end_byte].decode("utf-8", errors="ignore")
        
        # 相对路径
        rel_path = self._get_relative_path(file_path)
        
        # 创建 ContextItem
        context_item = ContextItem(
            kind="function",
            path=str(rel_path),
            name=function_name,
            content=function_code,
        )
        
        # 添加到 function_def_index
        if function_name not in self.function_def_index:
            self.function_def_index[function_name] = []
        self.function_def_index[function_name].append(context_item)
        
        # 提取调用关系
        callees = self._extract_function_calls(func_node, source_code)
        if callees:
            self.callee_index[function_name] = list(set(callees))  # 去重

    def _extract_function_name(self, func_node: Any) -> str | None:
        """从函数定义节点提取函数名。

        Args:
            func_node: 函数定义节点

        Returns:
            函数名，如果提取失败返回 None
        """
        # 函数定义的结构通常是：
        # function_definition
        #   ├── type
        #   ├── function_declarator
        #   │   ├── identifier (函数名)
        #   │   └── parameter_list
        #   └── compound_statement
        
        for child in func_node.children:
            if child.type == "function_declarator":
                for declarator_child in child.children:
                    if declarator_child.type == "identifier":
                        return declarator_child.text.decode("utf-8", errors="ignore")
                    # 处理指针函数
                    elif declarator_child.type == "pointer_declarator":
                        return self._extract_identifier_from_pointer(declarator_child)
        
        return None

    def _extract_identifier_from_pointer(self, pointer_node: Any) -> str | None:
        """从指针声明中提取标识符。

        Args:
            pointer_node: pointer_declarator 节点

        Returns:
            标识符名称
        """
        for child in pointer_node.children:
            if child.type == "identifier":
                return child.text.decode("utf-8", errors="ignore")
            elif child.type == "pointer_declarator":
                return self._extract_identifier_from_pointer(child)
        return None

    def _extract_function_calls(self, func_node: Any, source_code: bytes) -> list[str]:
        """从函数体中提取所有函数调用。

        Args:
            func_node: 函数定义节点
            source_code: 源码字节流

        Returns:
            被调用的函数名列表
        """
        callees: list[str] = []
        self._find_call_expressions(func_node, source_code, callees)
        return callees

    def _find_call_expressions(
        self, node: Any, source_code: bytes, callees: list[str]
    ) -> None:
        """递归查找 call_expression 节点。

        Args:
            node: 当前节点
            source_code: 源码字节流
            callees: 收集的被调用函数名列表
        """
        if node.type == "call_expression":
            # call_expression 的第一个子节点通常是被调用的函数
            function_node = node.child(0)
            if function_node and function_node.type == "identifier":
                callee_name = function_node.text.decode("utf-8", errors="ignore")
                callees.append(callee_name)
        
        # 递归处理子节点
        for child in node.children:
            self._find_call_expressions(child, source_code, callees)

    def _process_macro_definition(
        self, macro_node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """处理宏定义节点。

        Args:
            macro_node: 宏定义节点
            file_path: 文件路径
            source_code: 源码字节流
        """
        # 提取宏名
        macro_name = None
        for child in macro_node.children:
            if child.type == "identifier":
                macro_name = child.text.decode("utf-8", errors="ignore")
                break
        
        if not macro_name:
            return
        
        # 提取宏内容
        start_byte = macro_node.start_byte
        end_byte = macro_node.end_byte
        macro_code = source_code[start_byte:end_byte].decode("utf-8", errors="ignore")
        
        # 相对路径
        rel_path = self._get_relative_path(file_path)
        
        # 创建 ContextItem
        context_item = ContextItem(
            kind="macro",
            path=str(rel_path),
            name=macro_name,
            content=macro_code,
        )
        
        # 添加到 macro_def_index
        if macro_name not in self.macro_def_index:
            self.macro_def_index[macro_name] = []
        self.macro_def_index[macro_name].append(context_item)

    def _process_type_definition(
        self, type_node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """处理 typedef 节点。

        Args:
            type_node: typedef 节点
            file_path: 文件路径
            source_code: 源码字节流
        """
        # 提取类型名（通常是最后一个 type_identifier）
        type_name = None
        for child in type_node.children:
            if child.type == "type_identifier":
                type_name = child.text.decode("utf-8", errors="ignore")
        
        if not type_name:
            return
        
        # 提取类型定义内容
        start_byte = type_node.start_byte
        end_byte = type_node.end_byte
        type_code = source_code[start_byte:end_byte].decode("utf-8", errors="ignore")
        
        # 相对路径
        rel_path = self._get_relative_path(file_path)
        
        # 创建 ContextItem
        context_item = ContextItem(
            kind="type",
            path=str(rel_path),
            name=type_name,
            content=type_code,
        )
        
        # 添加到 type_def_index
        if type_name not in self.type_def_index:
            self.type_def_index[type_name] = []
        self.type_def_index[type_name].append(context_item)

    def _process_struct_definition(
        self, struct_node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """处理 struct 定义节点。

        Args:
            struct_node: struct 节点
            file_path: 文件路径
            source_code: 源码字节流
        """
        # 提取 struct tag name
        struct_name = None
        for child in struct_node.children:
            if child.type == "type_identifier":
                struct_name = child.text.decode("utf-8", errors="ignore")
                break
        
        if not struct_name:
            return
        
        # 提取 struct 定义内容
        start_byte = struct_node.start_byte
        end_byte = struct_node.end_byte
        struct_code = source_code[start_byte:end_byte].decode("utf-8", errors="ignore")
        
        # 相对路径
        rel_path = self._get_relative_path(file_path)
        
        # 创建 ContextItem（使用 "struct xxx" 作为键名）
        full_name = f"struct {struct_name}"
        context_item = ContextItem(
            kind="type",
            path=str(rel_path),
            name=full_name,
            content=struct_code,
        )
        
        # 添加到 type_def_index
        if full_name not in self.type_def_index:
            self.type_def_index[full_name] = []
        self.type_def_index[full_name].append(context_item)

    def _process_enum_definition(
        self, enum_node: Any, file_path: Path, source_code: bytes
    ) -> None:
        """处理 enum 定义节点。

        Args:
            enum_node: enum 节点
            file_path: 文件路径
            source_code: 源码字节流
        """
        # 提取 enum tag name
        enum_name = None
        for child in enum_node.children:
            if child.type == "type_identifier":
                enum_name = child.text.decode("utf-8", errors="ignore")
                break
        
        if not enum_name:
            return
        
        # 提取 enum 定义内容
        start_byte = enum_node.start_byte
        end_byte = enum_node.end_byte
        enum_code = source_code[start_byte:end_byte].decode("utf-8", errors="ignore")
        
        # 相对路径
        rel_path = self._get_relative_path(file_path)
        
        # 创建 ContextItem（使用 "enum xxx" 作为键名）
        full_name = f"enum {enum_name}"
        context_item = ContextItem(
            kind="type",
            path=str(rel_path),
            name=full_name,
            content=enum_code,
        )
        
        # 添加到 type_def_index
        if full_name not in self.type_def_index:
            self.type_def_index[full_name] = []
        self.type_def_index[full_name].append(context_item)

    def _has_struct_tag(self, node: Any) -> bool:
        """检查 struct 节点是否有 tag name。

        Args:
            node: struct_specifier 节点

        Returns:
            是否有 tag name
        """
        for child in node.children:
            if child.type == "type_identifier":
                return True
        return False

    def _has_enum_tag(self, node: Any) -> bool:
        """检查 enum 节点是否有 tag name。

        Args:
            node: enum_specifier 节点

        Returns:
            是否有 tag name
        """
        for child in node.children:
            if child.type == "type_identifier":
                return True
        return False

    def _get_relative_path(self, file_path: Path) -> Path:
        """获取相对于 source_root 的路径。

        Args:
            file_path: 文件绝对路径

        Returns:
            相对路径
        """
        try:
            return file_path.relative_to(self.config.source_root)
        except ValueError:
            return file_path

    def _build_caller_index(self) -> None:
        """从 callee_index 反向构建 caller_index。"""
        caller_dict: dict[str, set[str]] = defaultdict(set)
        
        for caller, callees in self.callee_index.items():
            for callee in callees:
                caller_dict[callee].add(caller)
        
        # 转换为列表并排序
        self.caller_index = {
            callee: sorted(list(callers))
            for callee, callers in caller_dict.items()
        }

    def get_stats(self) -> dict[str, int]:
        """获取索引统计信息。

        Returns:
            统计信息字典
        """
        return {
            "total_functions": len(self.function_def_index),
            "total_macros": len(self.macro_def_index),
            "total_types": len(self.type_def_index),
            "total_callers": len(self.callee_index),
            "total_callees": len(self.caller_index),
        }
