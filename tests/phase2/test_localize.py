"""
Phase 2 Localization 完整流程测试。

此测试从 outputs/properties.json 读取一条 RFC property，
创建 AuditRecord，运行 Localizer，保存结果。

运行方式：
    python tests/phase2/test_localize.py
"""

import json
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2 import (
    Localizer,
    build_default_record_path,
    create_empty_record,
    save_record,
)


def load_property_from_file(
    properties_file: str = "outputs/properties.json", property_index: int = 0
) -> dict:
    """从 properties.json 读取一条 property。

    Args:
        properties_file: properties.json 文件路径
        property_index: 要读取的 property 索引（默认第一条）

    Returns:
        property 字典

    Raises:
        FileNotFoundError: 文件不存在
        ValueError: properties 为空或索引越界
    """
    properties_path = project_root / properties_file

    if not properties_path.exists():
        raise FileNotFoundError(
            f"Properties file not found: {properties_file}\n"
            f"Expected at: {properties_path}"
        )

    with open(properties_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    properties = data.get("properties", [])
    if not properties:
        raise ValueError("No properties found in properties.json")

    if property_index >= len(properties):
        raise ValueError(
            f"Property index {property_index} out of range. "
            f"Total properties: {len(properties)}"
        )

    prop = properties[property_index]

    # 确保必需字段存在
    required_fields = ["id", "rfc", "section", "level", "text"]
    missing_fields = [f for f in required_fields if f not in prop]
    if missing_fields:
        raise ValueError(
            f"Property missing required fields: {missing_fields}\n"
            f"Property: {prop}"
        )

    return prop


def main(property_index: int = 1):
    """运行完整的 localization 测试流程。
    
    Args:
        property_index: 要使用的 property 索引（默认第二条，索引1）
                       第一条通常是 RFC 2119 关键词说明，不太适合测试
    """
    print("=" * 70)
    print("Phase 2 Localization 完整流程测试")
    print("=" * 70)

    try:
        # 1. 从 properties.json 读取一条 property
        print("\n[1] 读取 RFC property...")
        property_data = load_property_from_file("outputs/properties.json", property_index=property_index)
        print(f"  ✓ Property ID: {property_data['id']}")
        print(f"  ✓ RFC: {property_data['rfc']}")
        print(f"  ✓ Section: {property_data['section']}")
        print(f"  ✓ Level: {property_data['level']}")
        print(f"  ✓ Text: {property_data['text'][:80]}...")

        # 2. 创建空的 AuditRecord
        print("\n[2] 创建空 AuditRecord...")
        record = create_empty_record(
            session_id=property_data["id"],
            property_id=property_data["id"],
            rfc=property_data["rfc"],
            section=property_data["section"],
            level=property_data["level"],
            text=property_data["text"],
        )
        print(f"  ✓ Session ID: {record.session_id}")
        print(f"  ✓ 初始 history 长度: {record.history_count()}")
        print(f"  ✓ 初始 context_pool 长度: {record.context_count()}")

        # 3. 创建 Localizer
        print("\n[3] 创建 Localizer...")
        localizer = Localizer("config.yaml")
        print(f"  ✓ Localizer 初始化成功")
        print(f"  ✓ Function map 大小: {len(localizer.function_map)}")
        print(f"  ✓ 配置 top_k: {localizer.config.top_k}")
        print(f"  ✓ 配置 max_steps: {localizer.config.max_steps}")

        # 4. 执行 localization
        print("\n[4] 执行 Localization...")
        print("  (调用 LLM，可能需要一些时间...)")
        updated_record = localizer.run(record)
        print(f"  ✓ Localization 完成")

        # 5. 保存到磁盘
        print("\n[5] 保存 AuditRecord...")
        save_path = build_default_record_path(updated_record.session_id, "config.yaml")
        save_record(updated_record, save_path, pretty=True)
        print(f"  ✓ 已保存到: {save_path}")

        # 6. 打印结果
        print("\n" + "=" * 70)
        print("测试结果")
        print("=" * 70)
        print(f"Property ID: {property_data['id']}")
        print(f"保存路径: {save_path}")
        print(f"Session ID: {updated_record.session_id}")
        print(f"History 长度: {updated_record.history_count()}")
        print(f"Context Pool 长度: {updated_record.context_count()}")

        # 打印 context_pool 中的函数
        if updated_record.context_pool:
            print(f"\nContext Pool 中的函数:")
            for i, ctx in enumerate(updated_record.context_pool, 1):
                if ctx.kind == "function":
                    print(f"  {i}. {ctx.name} ({ctx.path})")
        else:
            print("\n⚠ Context Pool 为空（未定位到任何函数）")

        # 打印最后一条 history
        if updated_record.history:
            last_history = updated_record.history[-1]
            print(f"\n最后一条 History:")
            print(f"  - Stage: {last_history.stage}")
            print(f"  - 候选项数: {len(last_history.input.get('entries', []))}")
            print(f"  - 选中项: {last_history.output.get('selected', [])}")
        else:
            print("\n⚠ History 为空（localization 未记录任何步骤）")

        # 打印所有 history 步骤的摘要
        if updated_record.history:
            print(f"\n所有 History 步骤:")
            for i, step in enumerate(updated_record.history, 1):
                selected_count = len(step.output.get('selected', []))
                print(f"  步骤 {i}: {step.stage}, 选中 {selected_count} 项")

        # 简单验证（不使用严格断言）
        print("\n" + "=" * 70)
        print("验证")
        print("=" * 70)
        
        if updated_record.session_id == property_data["id"]:
            print("✓ Session ID 匹配")
        else:
            print("✗ Session ID 不匹配")
        
        if updated_record.history_count() > 0:
            print(f"✓ History 包含 {updated_record.history_count()} 条记录")
        else:
            print("⚠ History 为空（可能是 LLM 未返回结果或配置问题）")
        
        if updated_record.context_count() > 0:
            print(f"✓ Context Pool 包含 {updated_record.context_count()} 个项目")
        else:
            print("⚠ Context Pool 为空（可能未定位到相关函数）")

        print("\n" + "=" * 70)
        print("✓ 测试完成：Localization 流程已完整运行")
        print("=" * 70)
        
        # 提示
        if updated_record.history_count() == 0:
            print("\n提示: 如果 history 为空，可能的原因：")
            print("  1. .env 文件中的 DEEPSEEK_API_KEY 未配置或无效")
            print("  2. LLM API 调用失败")
            print("  3. 网络连接问题")
            print("  4. 尝试运行: python tests/phase2/test_localizer_with_env.py 验证配置")

        return updated_record

    except FileNotFoundError as e:
        print(f"\n✗ 文件未找到: {e}")
        print("请确保在项目根目录运行此测试。")
        sys.exit(1)

    except ValueError as e:
        print(f"\n✗ 数据错误: {e}")
        sys.exit(1)

    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    # 支持命令行参数指定 property 索引
    import sys
    
    # 预定义的测试用例（IGMP 相关）
    PRESET_CASES = {
        "checksum-send": (1, "IGMP Checksum - 发送时计算校验和"),
        "checksum-recv": (2, "IGMP Checksum - 接收时验证校验和"),
        "querier": (4, "IGMP Querier 选举"),
        "leave": (6, "IGMP Leave Group 消息"),
        "version": (12, "IGMP 版本兼容性"),
        "report": (22, "IGMP Membership Report"),
    }
    
    property_idx = 1  # 默认使用第二条 property（索引1）
    
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        
        # 检查是否是预设的测试用例名称
        if arg in PRESET_CASES:
            property_idx, description = PRESET_CASES[arg]
            print(f"使用预设测试用例: {description}\n")
        else:
            # 尝试作为索引解析
            try:
                property_idx = int(arg)
            except ValueError:
                print(f"无效的参数: {arg}")
                print("\n使用方式:")
                print("  python tests/phase2/test_localize.py [property_index]")
                print("  python tests/phase2/test_localize.py [preset_name]")
                print("\n可用的预设测试用例:")
                for name, (idx, desc) in PRESET_CASES.items():
                    print(f"  {name:<16} - {desc} (索引 {idx})")
                sys.exit(1)
    
    result = main(property_index=property_idx)
