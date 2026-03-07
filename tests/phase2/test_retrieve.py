#!/usr/bin/env python3
"""
Phase 2 Retrieve 测试脚本。

测试 retrieve 模块的基本功能：
- 加载已有审计记录
- 执行 retrieval
- 追加 context_pool
- 追加 RETRIEVAL history

运行方式：
    python tests/phase2/test_retrieve.py
"""

import sys
from pathlib import Path

# 添加项目根目录到 sys.path
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2.storage import load_record, save_record
from src.phase2.retrieve import Retriever


def print_separator(title: str = "") -> None:
    """打印分隔符。"""
    if title:
        print(f"\n{'=' * 60}")
        print(f"  {title}")
        print('=' * 60)
    else:
        print('-' * 60)


def test_retrieve() -> None:
    """测试 Retriever 的基本功能。"""
    print_separator("Phase 2 Retrieve 测试")
    
    # 1. 加载已有的审计记录
    print("\n1. 加载审计记录...")
    record_path = project_root / "src" / "phase2" / "data" / "rfc2236_2.3_1.json"
    
    if not record_path.exists():
        print(f"   ✗ 记录文件不存在: {record_path}")
        return
    
    try:
        record = load_record(str(record_path))
        print(f"   ✓ 加载成功: session_id = {record.session_id}")
        print(f"   - property: {record.property.text[:80]}...")
        
        # 记录初始状态
        initial_context_count = len(record.context_pool)
        initial_history_count = len(record.history)
        
        print(f"   - context_pool 初始大小: {initial_context_count}")
        print(f"   - history 初始长度: {initial_history_count}")
    except Exception as e:
        print(f"   ✗ 加载失败: {e}")
        return
    
    print_separator()
    
    # 2. 创建 Retriever 实例
    print("\n2. 创建 Retriever 实例...")
    try:
        retriever = Retriever()
        print("   ✓ 创建成功")
    except Exception as e:
        print(f"   ✗ 创建失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    print_separator()
    
    # 3. 执行 retrieval
    print("\n3. 执行 retrieval...")
    try:
        updated_record = retriever.run(record)
        print("   ✓ retrieval 执行成功")
    except Exception as e:
        print(f"   ✗ retrieval 执行失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    print_separator()
    
    # 4. 打印结果
    print("\n4. Retrieval 结果:")
    print(f"   - session_id: {updated_record.session_id}")
    print(f"   - context_pool 最终大小: {len(updated_record.context_pool)}")
    print(f"     (新增 {len(updated_record.context_pool) - initial_context_count} 个上下文)")
    print(f"   - history 最终长度: {len(updated_record.history)}")
    print(f"     (新增 {len(updated_record.history) - initial_history_count} 条记录)")
    
    print_separator()
    
    # 5. 打印最后一条 history
    print("\n5. 最后一条 history:")
    if updated_record.history:
        last_history = updated_record.history[-1]
        print(f"   - stage: {last_history.stage}")
        
        if last_history.stage == "RETRIEVAL":
            output = last_history.output
            queries = output.get("queries", [])
            retrieved = output.get("retrieved", [])
            
            print(f"\n   - queries ({len(queries)} 个):")
            if queries:
                for i, query in enumerate(queries, 1):
                    print(f"     [{i}] {query.get('tool')}({query.get('arg')})")
            else:
                print("     (无查询)")
            
            print(f"\n   - retrieved ({len(retrieved)} 个):")
            if retrieved:
                for i, item in enumerate(retrieved[:10], 1):
                    print(f"     [{i}] {item.get('kind')} - {item.get('name')} ({item.get('path')})")
                if len(retrieved) > 10:
                    print(f"     ... 还有 {len(retrieved) - 10} 个")
            else:
                print("     (无结果)")
    else:
        print("   (无 history)")
    
    print_separator()
    
    # 6. 统计 context_pool 类型分布
    print("\n6. Context Pool 类型分布:")
    kind_count: dict[str, int] = {}
    for item in updated_record.context_pool:
        kind_count[item.kind] = kind_count.get(item.kind, 0) + 1
    
    for kind, count in sorted(kind_count.items()):
        print(f"   - {kind}: {count} 个")
    
    print_separator()
    
    # 7. 保存更新后的记录
    print("\n7. 保存更新后的记录...")
    try:
        save_record(updated_record, str(record_path))
        print(f"   ✓ 记录已保存到: {record_path}")
    except Exception as e:
        print(f"   ✗ 保存失败: {e}")
        import traceback
        traceback.print_exc()
    
    print_separator("测试完成")
    print("\n总结:")
    print(f"  - 成功加载审计记录")
    print(f"  - 成功执行 retrieval")
    print(f"  - context_pool 增加了 {len(updated_record.context_pool) - initial_context_count} 个上下文")
    print(f"  - history 增加了 {len(updated_record.history) - initial_history_count} 条记录")
    print(f"  - 已将更新后的记录写回 JSON 文件")
    print()


if __name__ == "__main__":
    try:
        test_retrieve()
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
