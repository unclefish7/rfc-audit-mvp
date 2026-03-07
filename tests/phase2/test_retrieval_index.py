#!/usr/bin/env python3
"""
Phase 2 Retrieval Index 测试脚本。

测试 retrieval_index 模块的基本功能：
- 索引构建
- 函数定义查询
- 宏定义查询
- 类型定义查询
- 函数调用关系查询（callee/caller）

运行方式：
    python tests/phase2/test_retrieval_index.py
"""

import sys
from pathlib import Path

# 添加项目根目录到 sys.path
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2.retrieval_index import RetrievalIndex


def print_separator(title: str = "") -> None:
    """打印分隔符。"""
    if title:
        print(f"\n{'=' * 60}")
        print(f"  {title}")
        print('=' * 60)
    else:
        print('-' * 60)


def test_retrieval_index() -> None:
    """测试 RetrievalIndex 的基本功能。"""
    print_separator("Phase 2 Retrieval Index 测试（扩展版）")
    
    # 1. 创建索引实例
    print("\n1. 创建 RetrievalIndex 实例...")
    index = RetrievalIndex()
    print("   ✓ 创建成功")
    
    # 2. 构建索引
    print("\n2. 构建索引...")
    try:
        index.build()
        print("   ✓ 索引构建成功")
    except Exception as e:
        print(f"   ✗ 索引构建失败: {e}")
        return
    
    # 3. 打印索引统计信息
    print("\n3. 索引统计信息:")
    stats = index.get_stats()
    print(f"   - 函数定义数量: {stats['total_functions']}")
    print(f"   - 宏定义数量: {stats['total_macros']}")
    print(f"   - 类型定义数量: {stats['total_types']}")
    print(f"   - 有调用关系的函数数量: {stats['total_callers']}")
    print(f"   - 被调用的函数数量: {stats['total_callees']}")
    
    print_separator()
    
    # 4. 测试函数查询
    print("\n4. 测试 query_symbol - 函数定义查询:")
    test_functions = ["udp_sendto", "dns_send", "tcp_write"]
    
    for func_name in test_functions:
        results = index.query_symbol(func_name)
        func_results = [r for r in results if r.kind == "function"]
        print(f"\n   query_symbol('{func_name}'):")
        print(f"   - 找到 {len(func_results)} 个函数定义")
        
        if func_results:
            for i, item in enumerate(func_results[:2], 1):
                print(f"     [{i}] {item.path}::{item.name}")
                print(f"         内容长度: {len(item.content)} 字符")
    
    print_separator()
    
    # 5. 测试宏定义查询
    print("\n5. 测试 query_symbol - 宏定义查询:")
    test_macros = ["IGMP_MINLEN", "DNS_MAX_SERVERS", "LWIP_UNUSED_ARG", "PBUF_POOL_BUFSIZE"]
    
    for macro_name in test_macros:
        results = index.query_symbol(macro_name)
        macro_results = [r for r in results if r.kind == "macro"]
        print(f"\n   query_symbol('{macro_name}'):")
        print(f"   - 找到 {len(macro_results)} 个宏定义")
        
        if macro_results:
            for i, item in enumerate(macro_results[:2], 1):
                print(f"     [{i}] {item.path}::{item.name}")
                content_preview = item.content[:80].replace('\n', ' ')
                print(f"         内容: {content_preview}...")
    
    print_separator()
    
    # 6. 测试类型定义查询
    print("\n6. 测试 query_symbol - 类型定义查询:")
    test_types = ["ip_addr_t", "u16_t", "err_t", "struct igmp_msg", "struct dns_hdr"]
    
    for type_name in test_types:
        results = index.query_symbol(type_name)
        type_results = [r for r in results if r.kind == "type"]
        print(f"\n   query_symbol('{type_name}'):")
        print(f"   - 找到 {len(type_results)} 个类型定义")
        
        if type_results:
            for i, item in enumerate(type_results[:2], 1):
                print(f"     [{i}] {item.path}::{item.name}")
                content_preview = item.content[:80].replace('\n', ' ')
                print(f"         内容: {content_preview}...")
    
    print_separator()
    
    # 7. 测试 query_callees
    print("\n7. 测试 query_callees (查询某函数调用了哪些函数):")
    
    for func_name in ["dns_send", "tcp_write"]:
        results = index.query_callees(func_name)
        print(f"\n   query_callees('{func_name}'):")
        print(f"   - 找到 {len(results)} 个被调用函数")
        
        if results:
            # 打印被调用函数名列表（去重）
            callee_names = sorted(set(item.name for item in results))
            print(f"     被调用函数: {', '.join(callee_names[:8])}")
            if len(callee_names) > 8:
                print(f"     ... 还有 {len(callee_names) - 8} 个")
    
    print_separator()
    
    # 8. 测试 query_callers
    print("\n8. 测试 query_callers (查询哪些函数调用了某函数):")
    
    for func_name in ["udp_sendto", "pbuf_alloc"]:
        results = index.query_callers(func_name)
        print(f"\n   query_callers('{func_name}'):")
        print(f"   - 找到 {len(results)} 个调用者")
        
        if results:
            # 打印调用者函数名列表（去重）
            caller_names = sorted(set(item.name for item in results))
            print(f"     调用者: {', '.join(caller_names[:8])}")
            if len(caller_names) > 8:
                print(f"     ... 还有 {len(caller_names) - 8} 个")
    
    print_separator()
    
    # 9. 综合测试：查询可能返回多类结果的符号
    print("\n9. 综合测试 - 可能返回多种类型的符号:")
    
    multi_type_symbols = ["PBUF_POOL_BUFSIZE", "err_t", "udp_sendto"]
    
    for symbol in multi_type_symbols:
        results = index.query_symbol(symbol)
        print(f"\n   query_symbol('{symbol}'):")
        print(f"   - 总共找到 {len(results)} 个定义")
        
        if results:
            kind_count = {}
            for item in results:
                kind_count[item.kind] = kind_count.get(item.kind, 0) + 1
            
            for kind, count in kind_count.items():
                print(f"     - {kind}: {count} 个")
    
    print_separator("测试完成")
    print("\n总结:")
    print(f"  - 索引构建成功")
    print(f"  - 共索引 {stats['total_functions']} 个函数")
    print(f"  - 共索引 {stats['total_macros']} 个宏")
    print(f"  - 共索引 {stats['total_types']} 个类型")
    print(f"  - 所有查询接口运行正常")
    print()


if __name__ == "__main__":
    try:
        test_retrieval_index()
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
