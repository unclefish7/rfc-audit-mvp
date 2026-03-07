"""
Phase 2 基础设施使用示例。

演示如何使用 phase2 模块创建、保存、加载和增量更新审计记录。
"""

from src.phase2 import (
    ContextItem,
    FinalResult,
    HistoryStep,
    append_context_item,
    append_history_step,
    build_default_record_path,
    create_empty_record,
    load_phase2_config,
    load_record,
    save_record,
    save_record_inplace,
    update_final_result,
)


def main():
    """运行示例流程。"""
    print("=" * 60)
    print("Phase 2 基础设施示例（含增量更新）")
    print("=" * 60)

    # 1. 从 config.yaml 读取 phase2 配置
    print("\n[1] 读取配置...")
    config = load_phase2_config("config.yaml")
    print(f"  - data_dir: {config.data_dir}")
    print(f"  - default_record_file: {config.default_record_file}")
    print(f"  - pretty_json: {config.pretty_json}")

    # 2. 创建一个空的 AuditRecord
    print("\n[2] 创建空审计记录...")
    session_id = "rfc2236:2.5:1"
    record = create_empty_record(
        session_id=session_id,
        property_id="rfc2236:2.5:1",
        rfc="2236",
        section="2.5",
        level="MUST",
        text="Example RFC requirement text for demonstration",
    )
    print(f"  - session_id: {record.session_id}")
    print(f"  - property.id: {record.property.id}")

    # 3. 根据 session_id 生成默认保存路径
    print("\n[3] 生成默认保存路径...")
    save_path = build_default_record_path(session_id, "config.yaml")
    print(f"  - 保存路径: {save_path}")

    # 4. 保存初始 record
    print("\n[4] 保存初始记录...")
    save_record(record, save_path, pretty=config.pretty_json)
    print(f"  - 已保存到: {save_path}")

    # 5. 演示增量更新 - 方式 A：内存对象模式
    print("\n[5] 增量更新（方式 A：内存对象模式）...")
    print("  - 加载记录...")
    record = load_record(save_path)

    print("  - 追加一个 ContextItem...")
    context_item = ContextItem(
        kind="function",
        path="src/core/ipv4/igmp.c",
        name="igmp_input",
        content="void igmp_input(...) { /* function body */ }",
    )
    record.add_context(context_item)
    print(f"    context_count: {record.context_count()}")

    print("  - 追加一个 HistoryStep...")
    history_step = HistoryStep(
        stage="LOCALIZATION",
        input={"rfc_section": "RFC requirement text"},
        output={"selected": ["src/core/ipv4"]},
    )
    record.add_history_step(history_step)
    print(f"    history_count: {record.history_count()}")

    print("  - 保存更新后的记录...")
    save_record_inplace(record, save_path)
    print("  - 已保存")

    # 6. 演示增量更新 - 方式 B：文件直改模式
    print("\n[6] 增量更新（方式 B：文件直改模式）...")

    print("  - 直接追加另一个 ContextItem...")
    context_item2 = ContextItem(
        kind="macro",
        path="src/include/lwip/igmp.h",
        name="IGMP_MINLEN",
        content="#define IGMP_MINLEN 8",
    )
    append_context_item(save_path, context_item2)
    print("    已追加")

    print("  - 直接追加另一个 HistoryStep...")
    history_step2 = HistoryStep(
        stage="DETECTION",
        input={"context": ["igmp_input"]},
        output={"matched": True},
    )
    append_history_step(save_path, history_step2)
    print("    已追加")

    print("  - 直接更新 final_result...")
    final_result = FinalResult(label="UNKNOWN")
    update_final_result(save_path, final_result)
    print("    已更新")

    # 7. 读回来验证
    print("\n[7] 读回验证...")
    loaded_record = load_record(save_path)
    print(f"  - session_id: {loaded_record.session_id}")
    print(f"  - context_pool 长度: {len(loaded_record.context_pool)}")
    print(f"  - history 长度: {len(loaded_record.history)}")
    if loaded_record.final_result:
        print(f"  - final_result.label: {loaded_record.final_result.label}")
    else:
        print("  - final_result: None")

    # 打印详细信息
    print("\n  详细内容:")
    print(f"    context_pool[0].name: {loaded_record.context_pool[0].name}")
    print(f"    context_pool[1].name: {loaded_record.context_pool[1].name}")
    print(f"    history[0].stage: {loaded_record.history[0].stage}")
    print(f"    history[1].stage: {loaded_record.history[1].stage}")

    # 8. 总结
    print("\n" + "=" * 60)
    print("总结")
    print("=" * 60)
    print(f"配置的 data_dir: {config.data_dir}")
    print(f"保存路径: {save_path}")
    print(f"session_id: {session_id}")
    print(f"context_pool 长度: {len(loaded_record.context_pool)}")
    print(f"history 长度: {len(loaded_record.history)}")
    if loaded_record.final_result:
        print(f"final_result.label: {loaded_record.final_result.label}")
    print("\n✓ 示例执行完成（含增量更新演示）")


if __name__ == "__main__":
    main()
