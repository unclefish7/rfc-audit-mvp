#!/usr/bin/env python3
"""Reusable pipeline: extract functions then build semantic index."""

from __future__ import annotations

import argparse
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import yaml

try:
    from . import extract_functions as extract_module
    from . import indexing_agent as indexing_module
except ImportError:
    # Fallback for direct script execution: python src/build_semantic_index.py
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import extract_functions as extract_module
    import indexing_agent as indexing_module


@contextmanager
def _temporary_argv(new_argv: list[str]):
    """Temporarily override sys.argv for script-style entrypoints."""
    old_argv = sys.argv[:]
    sys.argv = new_argv
    try:
        yield
    finally:
        sys.argv = old_argv


def _load_config(repo_root: Path) -> dict[str, Any]:
    config_path = repo_root / "config.yaml"
    if not config_path.exists():
        raise FileNotFoundError(f"config.yaml not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def run_extract_then_index(limit: int = 0) -> dict[str, str]:
    """Run extraction first, then indexing.

    Args:
        limit: Limit number of functions passed to indexing stage. 0 means all.

    Returns:
        A small result dict containing output file paths.
    """
    repo_root = Path(__file__).resolve().parents[1]
    config = _load_config(repo_root)

    outputs_dir = repo_root / config["paths"]["outputs_dir"]
    extract_out = outputs_dir / config["extract_functions"]["out_json"]
    index_out = outputs_dir / config.get("indexing", {}).get("out_index_json", "index.json")

    print("[pipeline] Step 1/2: extract functions")
    extract_module.main()

    print("[pipeline] Step 2/2: build semantic index")
    argv = ["indexing_agent.py"]
    if limit > 0:
        argv.extend(["--limit", str(limit)])

    with _temporary_argv(argv):
        indexing_module.main()

    return {
        "extract_output": str(extract_out),
        "index_output": str(index_out),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run extract_functions and indexing_agent in one reusable flow"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Only index first N functions; 0 means all",
    )
    args = parser.parse_args()

    result = run_extract_then_index(limit=max(0, int(args.limit)))
    print("[pipeline] done")
    print(f"[pipeline] extract_output: {result['extract_output']}")
    print(f"[pipeline] index_output: {result['index_output']}")


if __name__ == "__main__":
    main()
