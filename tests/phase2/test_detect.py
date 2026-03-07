"""
Phase 2 Detection 最小流程测试。

运行方式：
    python tests/phase2/test_detect.py
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2.detect import Detector
from src.phase2.storage import load_record, save_record


def main() -> None:
    record_path = project_root / "src/phase2/data/rfc2236_2.3_1.json"
    if not record_path.exists():
        raise FileNotFoundError(f"Record file not found: {record_path}")

    record = load_record(str(record_path))
    detector = Detector("config.yaml")
    updated_record = detector.run(record)
    save_record(updated_record, str(record_path), pretty=True)

    print("=" * 60)
    print("Phase 2 Detection Test")
    print("=" * 60)
    print(f"session_id: {updated_record.session_id}")
    print(f"history_count: {len(updated_record.history)}")
    print(f"saved_to: {record_path}")

    if not updated_record.history:
        print("last_stage: <none>")
        print("last_label: <none>")
        print("last_reason: <none>")
        return

    last_step = updated_record.history[-1]
    output = last_step.output if isinstance(last_step.output, dict) else {}
    print(f"last_stage: {last_step.stage}")
    print(f"last_label: {output.get('label', '<missing>')}")
    print(f"last_reason: {output.get('reason', '<missing>')}")


if __name__ == "__main__":
    main()
