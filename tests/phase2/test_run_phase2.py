"""Phase 2 runner smoke test.

Run style:
    python tests/phase2/test_run_phase2.py
"""

import json
import sys
from pathlib import Path

# Add project root for imports.
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from src.phase2.run_phase2 import Phase2Runner


def _load_properties(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"properties file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    if isinstance(payload, dict) and isinstance(payload.get("properties"), list):
        return payload["properties"]

    if isinstance(payload, list):
        return payload

    raise ValueError("unexpected properties.json format")


def main() -> None:
    properties_path = project_root / "outputs" / "properties.json"
    properties = _load_properties(properties_path)

    if not properties:
        raise ValueError("no properties found in outputs/properties.json")

    # Keep test lightweight: run first 2 properties at most.
    sample = properties[:5]

    runner = Phase2Runner(config_path=str(project_root / "config.yaml"))

    print("=" * 72)
    print("Phase 2 Runner Test")
    print("=" * 72)

    for item in sample:
        record, saved_path = runner.run_property_and_save(item)

        final_label = (
            record.final_result.label
            if record.final_result is not None
            else "<none>"
        )

        print(f"property_id: {item.get('id', '<missing>')}")
        print(f"final_result.label: {final_label}")
        print(f"history_count: {len(record.history)}")
        print(f"context_pool_count: {len(record.context_pool)}")
        print(f"saved_path: {saved_path}")
        print("-" * 72)


if __name__ == "__main__":
    main()
