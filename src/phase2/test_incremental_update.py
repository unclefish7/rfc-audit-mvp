"""
测试增量更新功能的两种使用方式。
"""

from src.phase2 import (
    ContextItem,
    FinalResult,
    HistoryStep,
    append_context_item,
    append_history_step,
    build_default_record_path,
    create_empty_record,
    load_record,
    save_record_inplace,
    update_final_result,
)


def test_mode_a():
    """测试方式 1：内存对象模式。"""
    print("\n" + "=" * 60)
    print("测试方式 1：内存对象模式")
    print("=" * 60)

    # 创建并保存初始记录
    session_id = "test:mode_a:1"
    record_path = build_default_record_path(session_id)

    record = create_empty_record(
        session_id=session_id,
        property_id="test:mode_a:1",
        rfc="9999",
        section="1.1",
        level="MUST",
        text="Test property text",
    )
    save_record_inplace(record, record_path)
    print(f"✓ 创建并保存初始记录: {record_path}")

    # 加载并修改
    record = load_record(record_path)
    record.add_context(
        ContextItem(
            kind="function", path="test.c", name="test_func", content="void test_func() {}"
        )
    )
    record.add_history_step(
        HistoryStep(
            stage="LOCALIZATION", input={"test": "input"}, output={"test": "output"}
        )
    )
    record.set_final_result(FinalResult(label="UNKNOWN"))
    save_record_inplace(record, record_path)
    print("✓ 加载、修改并保存记录")

    # 验证
    loaded = load_record(record_path)
    assert loaded.context_count() == 1, "context_count should be 1"
    assert loaded.history_count() == 1, "history_count should be 1"
    assert loaded.final_result is not None, "final_result should not be None"
    assert loaded.final_result.label == "UNKNOWN", "label should be UNKNOWN"
    print(f"✓ 验证成功: context={loaded.context_count()}, history={loaded.history_count()}, result={loaded.final_result.label}")


def test_mode_b():
    """测试方式 2：文件直改模式。"""
    print("\n" + "=" * 60)
    print("测试方式 2：文件直改模式")
    print("=" * 60)

    # 创建并保存初始记录
    session_id = "test:mode_b:1"
    record_path = build_default_record_path(session_id)

    record = create_empty_record(
        session_id=session_id,
        property_id="test:mode_b:1",
        rfc="9999",
        section="1.2",
        level="SHOULD",
        text="Another test property",
    )
    save_record_inplace(record, record_path)
    print(f"✓ 创建并保存初始记录: {record_path}")

    # 直接修改文件
    append_context_item(
        record_path,
        ContextItem(
            kind="macro", path="test.h", name="TEST_MACRO", content="#define TEST_MACRO 1"
        ),
    )
    print("✓ 追加 context item")

    append_history_step(
        record_path,
        HistoryStep(stage="DETECTION", input={"check": True}, output={"found": True}),
    )
    print("✓ 追加 history step")

    update_final_result(record_path, FinalResult(label="CONFORM"))
    print("✓ 更新 final result")

    # 验证
    loaded = load_record(record_path)
    assert loaded.context_count() == 1, "context_count should be 1"
    assert loaded.history_count() == 1, "history_count should be 1"
    assert loaded.final_result is not None, "final_result should not be None"
    assert loaded.final_result.label == "CONFORM", "label should be CONFORM"
    print(f"✓ 验证成功: context={loaded.context_count()}, history={loaded.history_count()}, result={loaded.final_result.label}")


def main():
    """运行所有测试。"""
    print("\n" + "=" * 60)
    print("Phase 2 增量更新功能测试")
    print("=" * 60)

    test_mode_a()
    test_mode_b()

    print("\n" + "=" * 60)
    print("✓✓✓ 所有测试通过")
    print("=" * 60)


if __name__ == "__main__":
    main()
