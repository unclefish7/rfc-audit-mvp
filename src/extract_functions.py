#!/usr/bin/env python3
"""
精确的 C 函数定义抽取器（高级正则 + 启发式规则）

此脚本使用改进的正则表达式和 C 语法启发式规则来准确识别函数定义。
相比简单的括号匹配，此方法能够正确处理：

✓ 函数指针声明与函数定义的区分
✓ 复杂的返回类型（指针、常量、限定符等）
✓ 多行函数头
✓ 嵌套注释和字符串中的特殊字符
✓ 宏和预处理指令
✓ 函数式宏 vs 函数定义
✓ ̣static/inline 等修饰符

虽非 100% 精确（某些 C11/C23 特性可能遗漏），但可满足常规代码审计需求。
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
import yaml


def load_config(repo_root: Path) -> Dict[str, Any]:
    """从 config.yaml 加载配置"""
    config_path = repo_root / "config.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"config.yaml not found at {config_path}")
    
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    
    return config


class CCodeAnalyzer:
    """C 代码分析器 - 用于精确抽取函数定义"""
    
    def __init__(self, content: str):
        self.content = content
        self.lines = content.split("\n")
        self.cleaned_content = self._clean_code()
        self.cleaned_lines = self.cleaned_content.split("\n")
    
    def _clean_code(self) -> str:
        """移除注释和字符串，保持行号和列号一致"""
        result = []
        i = 0
        while i < len(self.content):
            # 字符串
            if self.content[i] == '"':
                result.append(' ')
                i += 1
                while i < len(self.content):
                    if self.content[i] == '\\' and i + 1 < len(self.content):
                        result.append(' ')
                        result.append(' ')
                        i += 2
                    elif self.content[i] == '"':
                        result.append(' ')
                        i += 1
                        break
                    else:
                        result.append(' ')
                        i += 1
            # 字符常量
            elif self.content[i] == "'":
                result.append(' ')
                i += 1
                while i < len(self.content):
                    if self.content[i] == '\\' and i + 1 < len(self.content):
                        result.append(' ')
                        result.append(' ')
                        i += 2
                    elif self.content[i] == "'":
                        result.append(' ')
                        i += 1
                        break
                    else:
                        result.append(' ')
                        i += 1
            # // 注释
            elif i + 1 < len(self.content) and self.content[i:i+2] == '//':
                while i < len(self.content) and self.content[i] != '\n':
                    result.append(' ')
                    i += 1
                if i < len(self.content):
                    result.append('\n')
                    i += 1
            # /* */ 注释
            elif i + 1 < len(self.content) and self.content[i:i+2] == '/*':
                result.append(' ')
                result.append(' ')
                i += 2
                while i + 1 < len(self.content):
                    if self.content[i:i+2] == '*/':
                        result.append(' ')
                        result.append(' ')
                        i += 2
                        break
                    result.append(' ' if self.content[i] != '\n' else '\n')
                    i += 1
            else:
                result.append(self.content[i])
                i += 1
        
        return ''.join(result)
    
    def extract_functions(self, max_code_chars: int) -> List[Dict[str, Any]]:
        """抽取所有函数定义"""
        functions = []
        
        # 模式：查找看起来像函数的代码行
        i = 0
        while i < len(self.cleaned_lines):
            line = self.cleaned_lines[i]
            
            # 检查此行是否可能包含函数定义的开始
            if self._is_function_def_start(line, i):
                func_info = self._extract_function_at(i)
                if func_info:
                    code = func_info["code"]
                    if len(code) > max_code_chars:
                        code = code[:max_code_chars] + "\n...<truncated>"
                    
                    functions.append({
                        "name": func_info["name"],
                        "start_line": func_info["start_line"],
                        "end_line": func_info["end_line"],
                        "code": code
                    })
                    
                    i = func_info["end_line"]
                    continue
            
            i += 1
        
        return functions
    
    def _is_function_def_start(self, line: str, line_num: int) -> bool:
        """判断行是否可能是函数定义的开始"""
        line = line.strip()
        
        # 空行或注释行
        if not line or line.startswith('*') or line.startswith('#'):
            return False
        
        # 排除明显的非函数行
        if line.endswith(';'):  # 声明而非定义
            return False
        
        # 排除以 } 开头的行（通常是块的结束）
        if line.startswith('}'):
            return False
        
        # 排除 else/else if 等关键字开头的行
        if re.match(r'^\s*(else\s+)?if\s*\(', line):
            return False
        
        # 排除 while/for/do 这样的控制构造
        if re.search(r'\b(while|for|do)\s*\(', line):
            return False
        
        if line.endswith('{') or ')' in line:
            # 可能是函数定义的一部分
            return self._looks_like_function_signature(line)
        
        return False
    
    def _looks_like_function_signature(self, line: str) -> bool:
        """判断是否看起来像函数签名"""
        line = line.lstrip()
        
        # 排除 else/else if 这样的关键字
        if re.match(r'^else\s*(\{|if\s*\()', line):
            return False
        
        # 排除以 } 开头的行（通常是块的结束）
        if line.startswith('}'):
            return False
        
        # 排除 } while(n) 这样的宏块
        if re.match(r'^\s*\}\s*while\s*\(', line):
            return False
        
        # 排除宏调用和大写名称（通常是宏）
        # 查找 ( 前最后的标识符，如果全大写则可能是宏
        match = re.search(r'(\w+)\s*\(', line)
        if match:
            identifier = match.group(1)
            # 全大写的通常是宏
            if identifier.isupper():
                return False
        
        # 排除某些控制构造关键字（更全面的检查）
        control_keywords = r'^\s*(if|for|while|switch|else|do|catch|case|default|return|break|continue|sizeof|defined|_Pragma)\s*[\(\{]'
        if re.match(control_keywords, line):
            return False
        
        # 排除 typedef, struct, union, enum 声明的开始
        if re.match(r'^\s*(typedef|struct|union|enum)\b', line):
            return False
        
        # 排除宏定义行
        if line.startswith('#define'):
            return False
        
        # 排除 } else 或 }else 格式
        if re.match(r'^\s*\}\s*(else\s*)?(\{|if)', line):
            return False
        
        # 函数应该在某处有 ( 和 )
        if '(' not in line or ')' not in line:
            return False
        
        # 排除函数指针：有 (*xxx) 的模式
        if re.search(r'\(\s*\*', line):
            return False
        
        # 排除有 ; 的声明（不是定义）
        if line.rstrip().endswith(';'):
            return False
        
        # 排除 goto label 冒号
        if ':' in line and not '::' in line and line.count(':') == line.count(';') + 1:
            return False
        
        # 在此行中寻找 (...) { 或仅 (...) 的模式（函数可能多行）
        if '{' in line:
            # 必须有 )...{ 的模式
            if not re.search(r'\)\s*\{', line):
                return False
        else:
            # 如果没有 {，检查是否有 (...) 且可能跟随其他东西
            # 确保括号平衡或接近平衡
            paren_count = line.count('(') - line.count(')')
            if paren_count < -1:  # 太多右括号，不太可能是函数
                return False
        
        # 排除行末是反斜杠的情况（通常是宏定义的延续）
        if line.rstrip().endswith('\\'):
            return False
        
        return True
    
    def _extract_function_at(self, start_line_num: int) -> Optional[Dict[str, Any]]:
        """从指定行开始抽取完整的函数定义"""
        # 首先找到 {
        open_brace_line = None
        for i in range(start_line_num, min(start_line_num + 50, len(self.cleaned_lines))):
            if '{' in self.cleaned_lines[i]:
                open_brace_line = i
                break
        
        if open_brace_line is None:
            return None
        
        # 从 { 的位置开始字节计数，找到匹配的 }
        # 先将所有行连接，计算字节位置
        start_byte = sum(len(self.cleaned_lines[j]) + 1 for j in range(open_brace_line))  # +1 for \n
        start_byte += self.cleaned_lines[open_brace_line].find('{')
        
        # 从本行开始计数括号
        text_from_open = self.cleaned_lines[open_brace_line][self.cleaned_lines[open_brace_line].find('{'):]
        for i in range(open_brace_line + 1, len(self.cleaned_lines)):
            text_from_open += '\n' + self.cleaned_lines[i]
        
        # 括号匹配
        brace_count = 0
        end_pos = None
        for i, ch in enumerate(text_from_open):
            if ch == '{':
                brace_count += 1
            elif ch == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_pos = i
                    break
        
        if end_pos is None:
            return None
        
        func_text = text_from_open[:end_pos + 1]
        func_end_line = open_brace_line + func_text.count('\n')
        
        # 抽取源代码（包括原始注释）
        func_code_lines = self.lines[start_line_num:func_end_line + 1]
        func_code = '\n'.join(func_code_lines)
        
        # 提取函数名（从函数签名部分，不是函数体）
        signature_part = '\n'.join(self.cleaned_lines[start_line_num:open_brace_line + 1])
        func_name = self._extract_function_name(signature_part)
        
        return {
            "name": func_name,
            "start_line": start_line_num + 1,  # 1-based
            "end_line": func_end_line + 1,     # 1-based
            "code": func_code
        }
    
    def _extract_function_name(self, func_text: str) -> str:
        """从函数文本中抽取函数名（优先从函数签名部分）"""
        # 查找 identifier(...) 的模式，函数名是最后一个 ( 前的标识符
        # 但要排除宏调用
        
        # 首先尝试找最后一个 ( 前的标识符
        matches = list(re.finditer(r'(\w+)\s*\(', func_text))
        if matches:
            # 取最后一个匹配（最接近实际函数签名的）
            func_name = matches[-1].group(1)
            # 确保不是纯大写的宏
            if not func_name.isupper():
                return func_name
            # 如果最后一个是大写的，尝试倒数第二个
            if len(matches) > 1:
                func_name = matches[-2].group(1)
                if not func_name.isupper():
                    return func_name
        
        return "<unknown>"


def extract_functions(file_path: Path, max_code_chars: int) -> List[Dict[str, Any]]:
    """从单个 C 文件中抽取函数定义"""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception as e:
        print(f"    [ERROR] Failed to read {file_path}: {e}")
        return []

    try:
        analyzer = CCodeAnalyzer(content)
        functions = analyzer.extract_functions(max_code_chars)
        return functions
    except Exception as e:
        print(f"    [ERROR] Failed to analyze {file_path}: {e}")
        return []


def collect_files_to_process(lwip_root: Path, scope_files: List[str], include_headers: bool) -> List[tuple[str, Path]]:
    """
    根据配置项收集待处理文件。
    支持两种 scope_files 条目：
    1) 文件路径: src/core/ipv4/igmp.c
    2) 目录路径: src/core/ipv4/  -> 自动展开该目录下所有 .c（以及可选 .h）
    """
    suffixes = {".c"}
    if include_headers:
        suffixes.add(".h")

    collected: Dict[str, Path] = {}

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


def main():
    """主函数"""
    repo_root = Path(__file__).resolve().parents[1]
    
    print(f"RFC Audit - C Function Extractor (Advanced Heuristic)")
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
    
    all_functions = []
    
    for rel_path, full_path in files_to_process:
        print(f"  Processing: {rel_path}")
        functions = extract_functions(full_path, max_code_chars)
        
        # 添加 file 字段
        for func in functions:
            func["file"] = rel_path.replace('\\', '/')  # 统一为 POSIX 路径
        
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
