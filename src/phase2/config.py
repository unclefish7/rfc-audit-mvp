"""
Phase 2 配置读取模块。

从 config.yaml 读取 phase2 相关配置，提供默认值。
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Phase2Config:
    """Phase 2 配置。"""

    data_dir: str
    default_record_file: str
    pretty_json: bool


@dataclass
class LocalizationConfig:
    """Localization 配置。"""

    index_json: str
    extracted_functions_json: str
    top_k: int
    max_steps: int


def load_phase2_config(config_path: str = "config.yaml") -> Phase2Config:
    """从 config.yaml 读取 phase2 配置。

    如果找不到 config.yaml 或没有 phase2 配置，则使用默认值：
    - data_dir = "src/phase2/data"
    - default_record_file = "audit_record.json"
    - pretty_json = True

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        Phase2Config 实例
    """
    # 默认值
    default_data_dir = "src/phase2/data"
    default_record_file = "audit_record.json"
    default_pretty_json = True

    # 尝试读取配置文件
    config_file = Path(config_path)
    if not config_file.exists():
        return Phase2Config(
            data_dir=default_data_dir,
            default_record_file=default_record_file,
            pretty_json=default_pretty_json,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        # 读取失败，使用默认值
        return Phase2Config(
            data_dir=default_data_dir,
            default_record_file=default_record_file,
            pretty_json=default_pretty_json,
        )

    # 获取 phase2 配置
    phase2_data = config_data.get("phase2", {})
    if not isinstance(phase2_data, dict):
        phase2_data = {}

    # 读取各项配置，如果不存在则使用默认值
    data_dir = phase2_data.get("data_dir", default_data_dir)
    default_record_file_val = phase2_data.get(
        "default_record_file", default_record_file
    )
    pretty_json = phase2_data.get("pretty_json", default_pretty_json)

    return Phase2Config(
        data_dir=str(data_dir),
        default_record_file=str(default_record_file_val),
        pretty_json=bool(pretty_json),
    )


def load_localization_config(config_path: str = "config.yaml") -> LocalizationConfig:
    """从 config.yaml 读取 phase2_localization 配置。

    如果找不到 config.yaml 或没有 phase2_localization 配置，则使用默认值：
    - index_json = "outputs/index.json"
    - extracted_functions_json = "outputs/extracted_functions.json"
    - top_k = 3
    - max_steps = 20

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        LocalizationConfig 实例
    """
    # 默认值
    default_index_json = "outputs/index.json"
    default_extracted_functions_json = "outputs/extracted_functions.json"
    default_top_k = 3
    default_max_steps = 20

    # 尝试读取配置文件
    config_file = Path(config_path)
    if not config_file.exists():
        return LocalizationConfig(
            index_json=default_index_json,
            extracted_functions_json=default_extracted_functions_json,
            top_k=default_top_k,
            max_steps=default_max_steps,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        # 读取失败，使用默认值
        return LocalizationConfig(
            index_json=default_index_json,
            extracted_functions_json=default_extracted_functions_json,
            top_k=default_top_k,
            max_steps=default_max_steps,
        )

    # 获取 phase2_localization 配置
    localization_data = config_data.get("phase2_localization", {})
    if not isinstance(localization_data, dict):
        localization_data = {}

    # 读取各项配置，如果不存在则使用默认值
    index_json = localization_data.get("index_json", default_index_json)
    extracted_functions_json = localization_data.get(
        "extracted_functions_json", default_extracted_functions_json
    )
    top_k = localization_data.get("top_k", default_top_k)
    max_steps = localization_data.get("max_steps", default_max_steps)

    return LocalizationConfig(
        index_json=str(index_json),
        extracted_functions_json=str(extracted_functions_json),
        top_k=int(top_k),
        max_steps=int(max_steps),
    )
