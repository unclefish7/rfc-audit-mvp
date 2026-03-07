"""
Phase 2 Validation 最小流程测试。

运行方式：
    python tests/phase2/test_validate.py
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2.storage import load_record, save_record
from src.phase2.validate import Validator


def main() -> None:
    # 从现有 record 文件加载一个已有审计记录
    record_path = project_root / "src/phase2/data/rfc2236_2.3_1.json"
    if not record_path.exists():
        raise FileNotFoundError(f"Record file not found: {record_path}")

    print("=" * 60)
    print("Phase 2 Validation Test")
    print("=" * 60)

    # 加载 record
    record = load_record(str(record_path))
    print(f"Loaded record: {record.session_id}")
    print(f"History count before validation: {len(record.history)}")

    # 创建 Validator 并执行 validation
    validator = Validator("config.yaml")
    updated_record = validator.run(record)
    save_record(updated_record, str(record_path), pretty=True)

    print(f"History count after validation: {len(updated_record.history)}")

    # 打印最后一条 history
    if not updated_record.history:
        print("No history available.")
        return

    last_step = updated_record.history[-1]
    print("-" * 60)
    print(f"Last stage: {last_step.stage}")

    if last_step.stage == "VALIDATION":
        output = last_step.output if isinstance(last_step.output, dict) else {}
        print(f"Bug: {output.get('bug', '<missing>')}")
        print(f"Label: {output.get('label', '<missing>')}")
        print(f"Reason: {output.get('reason', '<missing>')}")
    else:
        print(f"Last stage is not VALIDATION: {last_step.stage}")

    print("=" * 60)
    print("Validation test completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
