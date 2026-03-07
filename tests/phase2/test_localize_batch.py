"""
Phase 2 Localization 批量测试。

测试多个 RFC properties，特别是 IGMP 相关的。

运行方式：
    python tests/phase2/test_localize_batch.py
"""

import json
import sys
from pathlib import Path
from typing import List, Dict

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2 import (
    Localizer,
    build_default_record_path,
    create_empty_record,
    save_record,
)


# 定义要测试的 property 索引和描述
TEST_CASES = [
    {
        "index": 1,
        "id": "rfc2236:2.3:1",
        "description": "IGMP Checksum - 发送数据包时计算和插入校验和",
        "expected_keywords": ["checksum", "igmp", "send"],
    },
    {
        "index": 2,
        "id": "rfc2236:2.3:2",
        "description": "IGMP Checksum - 接收数据包时验证校验和",
        "expected_keywords": ["checksum", "igmp", "recv", "verify"],
    },
    {
        "index": 4,
        "id": "rfc2236:3:1",
        "description": "IGMP Querier 选举 - 低 IP 路由器成为 Querier",
        "expected_keywords": ["query", "querier", "router"],
    },
    {
        "index": 6,
        "id": "rfc2236:3:3",
        "description": "IGMP Leave Group - 主机离开组播组",
        "expected_keywords": ["leave", "group", "report"],
    },
    {
        "index": 10,
        "id": "rfc2236:3:7",
        "description": "IGMP Leave Group - Non-Querier 忽略 Leave 消息",
        "expected_keywords": ["leave", "querier", "ignore"],
    },
    {
        "index": 12,
        "id": "rfc2236:4:2",
        "description": "IGMP 版本兼容 - 接口状态变量",
        "expected_keywords": ["igmpv1", "igmpv2", "state"],
    },
]


def load_all_properties() -> List[Dict]:
    """加载所有 properties。"""
    properties_path = project_root / "outputs/properties.json"
    
    if not properties_path.exists():
        raise FileNotFoundError(f"Properties file not found: {properties_path}")
    
    with open(properties_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    return data.get("properties", [])


def run_test_case(localizer: Localizer, test_case: Dict, properties: List[Dict]) -> Dict:
    """运行单个测试用例。
    
    Args:
        localizer: Localizer 实例
        test_case: 测试用例配置
        properties: 所有 properties
        
    Returns:
        测试结果字典
    """
    property_index = test_case["index"]
    
    if property_index >= len(properties):
        return {
            "success": False,
            "error": f"Property index {property_index} out of range",
        }
    
    property_data = properties[property_index]
    
    print(f"\n{'=' * 70}")
    print(f"测试用例: {test_case['id']}")
    print(f"描述: {test_case['description']}")
    print(f"{'=' * 70}")
    
    try:
        # 创建 AuditRecord
        print(f"\n[1] 创建 AuditRecord...")
        record = create_empty_record(
            session_id=property_data["id"],
            property_id=property_data["id"],
            rfc=property_data["rfc"],
            section=property_data["section"],
            level=property_data["level"],
            text=property_data["text"],
        )
        print(f"  ✓ Property: {property_data['id']}")
        print(f"  ✓ Level: {property_data['level']}")
        print(f"  ✓ Text: {property_data['text'][:80]}...")
        
        # 执行 localization
        print(f"\n[2] 执行 Localization...")
        print(f"  (调用 LLM...)")
        
        # 重置 localizer 的计数器
        localizer.step_count = 0
        
        updated_record = localizer.run(record)
        print(f"  ✓ 完成")
        
        # 保存结果
        print(f"\n[3] 保存结果...")
        save_path = build_default_record_path(updated_record.session_id, "config.yaml")
        save_record(updated_record, save_path, pretty=True)
        print(f"  ✓ 已保存到: {save_path}")
        
        # 收集结果
        result = {
            "success": True,
            "property_id": property_data["id"],
            "property_text": property_data["text"],
            "level": property_data["level"],
            "history_count": updated_record.history_count(),
            "context_count": updated_record.context_count(),
            "functions": [],
            "files": set(),
        }
        
        # 提取函数信息
        for ctx in updated_record.context_pool:
            if ctx.kind == "function":
                result["functions"].append({
                    "name": ctx.name,
                    "path": ctx.path,
                })
                result["files"].add(ctx.path)
        
        # 打印结果摘要
        print(f"\n[4] 结果摘要:")
        print(f"  - History 步骤数: {result['history_count']}")
        print(f"  - Context Pool 大小: {result['context_count']}")
        print(f"  - 定位到的文件数: {len(result['files'])}")
        
        if result["functions"]:
            print(f"  - 定位到的函数:")
            for func in result["functions"]:
                print(f"    · {func['name']} ({func['path']})")
        else:
            print(f"  ⚠ 未定位到任何函数")
        
        return result
        
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "property_id": property_data["id"],
            "error": str(e),
        }


def main():
    """运行批量测试。"""
    print("=" * 70)
    print("Phase 2 Localization 批量测试")
    print("特别关注 IGMP 相关的 RFC properties")
    print("=" * 70)
    
    try:
        # 加载 properties
        print("\n[准备] 加载 properties...")
        properties = load_all_properties()
        print(f"  ✓ 共加载 {len(properties)} 个 properties")
        
        # 创建 Localizer（复用同一个实例）
        print("\n[准备] 创建 Localizer...")
        localizer = Localizer("config.yaml")
        print(f"  ✓ Localizer 初始化成功")
        print(f"  ✓ Function map 大小: {len(localizer.function_map)}")
        print(f"  ✓ 配置 top_k: {localizer.config.top_k}")
        print(f"  ✓ 配置 max_steps: {localizer.config.max_steps}")
        
        # 运行所有测试用例
        results = []
        for test_case in TEST_CASES:
            result = run_test_case(localizer, test_case, properties)
            results.append(result)
        
        # 打印总体统计
        print("\n" + "=" * 70)
        print("测试总结")
        print("=" * 70)
        
        successful = [r for r in results if r.get("success", False)]
        failed = [r for r in results if not r.get("success", False)]
        
        print(f"\n总测试数: {len(results)}")
        print(f"成功: {len(successful)}")
        print(f"失败: {len(failed)}")
        
        # 详细结果表格
        print(f"\n{'序号':<4} {'Property ID':<18} {'Level':<10} {'函数数':<8} {'状态':<6}")
        print("-" * 70)
        
        for i, result in enumerate(results, 1):
            if result.get("success", False):
                status = "✓"
                func_count = result.get("context_count", 0)
                level = result.get("level", "N/A")
            else:
                status = "✗"
                func_count = 0
                level = "N/A"
            
            prop_id = result.get("property_id", "N/A")
            print(f"{i:<4} {prop_id:<18} {level:<10} {func_count:<8} {status:<6}")
        
        # 统计定位到的所有文件
        all_files = set()
        all_functions = set()
        for result in successful:
            all_files.update(result.get("files", set()))
            all_functions.update(f["name"] for f in result.get("functions", []))
        
        print(f"\n总计定位到:")
        print(f"  - {len(all_files)} 个文件")
        print(f"  - {len(all_functions)} 个不同的函数")
        
        if all_files:
            print(f"\n涉及的文件:")
            for file_path in sorted(all_files):
                print(f"  - {file_path}")
        
        # 检查是否有失败的测试
        if failed:
            print(f"\n失败的测试:")
            for result in failed:
                prop_id = result.get("property_id", "N/A")
                error = result.get("error", "Unknown error")
                print(f"  - {prop_id}: {error}")
        
        # 分析结果
        print("\n" + "=" * 70)
        print("分析")
        print("=" * 70)
        
        # 检查是否所有测试都定位到了函数
        empty_results = [r for r in successful if r.get("context_count", 0) == 0]
        if empty_results:
            print(f"\n⚠ 以下测试未定位到函数:")
            for result in empty_results:
                prop_id = result.get("property_id", "N/A")
                prop_text = result.get("property_text", "")[:60]
                print(f"  - {prop_id}: {prop_text}...")
            print(f"\n  可能原因:")
            print(f"    1. LLM 认为当前代码库中没有相关实现")
            print(f"    2. 索引树中的摘要不够准确")
            print(f"    3. Prompt 需要优化")
        
        # 检查是否有测试定位到了很多函数
        large_results = [r for r in successful if r.get("context_count", 0) > 5]
        if large_results:
            print(f"\n✓ 以下测试定位到了较多函数 (>5):")
            for result in large_results:
                prop_id = result.get("property_id", "N/A")
                count = result.get("context_count", 0)
                print(f"  - {prop_id}: {count} 个函数")
        
        print("\n" + "=" * 70)
        if failed:
            print(f"✗ 测试完成，有 {len(failed)} 个失败")
        else:
            print("✓ 所有测试完成")
        print("=" * 70)
        
        return results
        
    except Exception as e:
        print(f"\n✗ 批量测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    results = main()
