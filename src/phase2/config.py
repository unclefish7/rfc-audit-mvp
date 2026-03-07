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


@dataclass
class DetectionConfig:
    """Detection 配置。"""

    max_code_chars: int
    prompt_language: str
    empty_context_label: str


@dataclass
class RetrievalConfig:
    """Retrieval 索引配置。"""

    source_root: str
    include_headers: bool
    enable_macro_index: bool
    enable_type_index: bool


@dataclass
class RetrieveConfig:
    """Retrieve 配置。"""

    max_history_chars: int
    max_queries: int
    prompt_language: str


@dataclass
class ValidateConfig:
    """Validate 配置。"""

    max_code_chars: int
    max_history_chars: int
    prompt_language: str
    bug_source: str


@dataclass
class Phase2RunConfig:
    """Phase 2 runner state-machine config."""

    max_detect_retrieve_rounds: int
    enable_validate_after_no: bool
    save_record: bool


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


def load_detection_config(config_path: str = "config.yaml") -> DetectionConfig:
    """从 config.yaml 读取 phase2_detection 配置。

    如果找不到 config.yaml 或没有 phase2_detection 配置，则使用默认值：
    - max_code_chars = 20000
    - prompt_language = "zh"
    - empty_context_label = "UNKNOWN"

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        DetectionConfig 实例
    """
    default_max_code_chars = 20000
    default_prompt_language = "zh"
    default_empty_context_label = "UNKNOWN"

    config_file = Path(config_path)
    if not config_file.exists():
        return DetectionConfig(
            max_code_chars=default_max_code_chars,
            prompt_language=default_prompt_language,
            empty_context_label=default_empty_context_label,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return DetectionConfig(
            max_code_chars=default_max_code_chars,
            prompt_language=default_prompt_language,
            empty_context_label=default_empty_context_label,
        )

    detection_data = config_data.get("phase2_detection", {})
    if not isinstance(detection_data, dict):
        detection_data = {}

    max_code_chars = detection_data.get("max_code_chars", default_max_code_chars)
    prompt_language = detection_data.get("prompt_language", default_prompt_language)
    empty_context_label = detection_data.get(
        "empty_context_label", default_empty_context_label
    )

    # 防御式归一化，避免非法标签破坏固定输出集合
    label_normalized = str(empty_context_label).strip().upper() or "UNKNOWN"
    if label_normalized not in {"YES", "NO", "UNKNOWN"}:
        label_normalized = "UNKNOWN"

    return DetectionConfig(
        max_code_chars=max(1, int(max_code_chars)),
        prompt_language=str(prompt_language).strip().lower() or "zh",
        empty_context_label=label_normalized,
    )


def load_retrieval_config(config_path: str = "config.yaml") -> RetrievalConfig:
    """从 config.yaml 读取 phase2_retrieval 配置。

    如果找不到 config.yaml 或没有 phase2_retrieval 配置，则使用默认值：
    - source_root = "data/lwip"
    - include_headers = True
    - enable_macro_index = True
    - enable_type_index = True

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        RetrievalConfig 实例
    """
    default_source_root = "data/lwip"
    default_include_headers = True
    default_enable_macro_index = True
    default_enable_type_index = True

    config_file = Path(config_path)
    if not config_file.exists():
        return RetrievalConfig(
            source_root=default_source_root,
            include_headers=default_include_headers,
            enable_macro_index=default_enable_macro_index,
            enable_type_index=default_enable_type_index,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return RetrievalConfig(
            source_root=default_source_root,
            include_headers=default_include_headers,
            enable_macro_index=default_enable_macro_index,
            enable_type_index=default_enable_type_index,
        )

    retrieval_data = config_data.get("phase2_retrieval", {})
    if not isinstance(retrieval_data, dict):
        retrieval_data = {}

    source_root = retrieval_data.get("source_root", default_source_root)
    include_headers = retrieval_data.get("include_headers", default_include_headers)
    enable_macro_index = retrieval_data.get("enable_macro_index", default_enable_macro_index)
    enable_type_index = retrieval_data.get("enable_type_index", default_enable_type_index)

    return RetrievalConfig(
        source_root=str(source_root),
        include_headers=bool(include_headers),
        enable_macro_index=bool(enable_macro_index),
        enable_type_index=bool(enable_type_index),
    )


def load_retrieve_config(config_path: str = "config.yaml") -> RetrieveConfig:
    """从 config.yaml 读取 phase2_retrieve 配置。

    如果找不到 config.yaml 或没有 phase2_retrieve 配置，则使用默认值：
    - max_history_chars = 65536
    - max_queries = 3
    - prompt_language = "zh"

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        RetrieveConfig 实例
    """
    default_max_history_chars = 65536
    default_max_queries = 3
    default_prompt_language = "zh"

    config_file = Path(config_path)
    if not config_file.exists():
        return RetrieveConfig(
            max_history_chars=default_max_history_chars,
            max_queries=default_max_queries,
            prompt_language=default_prompt_language,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return RetrieveConfig(
            max_history_chars=default_max_history_chars,
            max_queries=default_max_queries,
            prompt_language=default_prompt_language,
        )

    retrieve_data = config_data.get("phase2_retrieve", {})
    if not isinstance(retrieve_data, dict):
        retrieve_data = {}

    max_history_chars = retrieve_data.get("max_history_chars", default_max_history_chars)
    max_queries = retrieve_data.get("max_queries", default_max_queries)
    prompt_language = retrieve_data.get("prompt_language", default_prompt_language)

    return RetrieveConfig(
        max_history_chars=int(max_history_chars),
        max_queries=int(max_queries),
        prompt_language=str(prompt_language),
    )


def load_validate_config(config_path: str = "config.yaml") -> ValidateConfig:
    """从 config.yaml 读取 phase2_validate 配置。

    如果找不到 config.yaml 或没有 phase2_validate 配置，则使用默认值：
    - max_code_chars = 20000
    - max_history_chars = 12000
    - prompt_language = "zh"
    - bug_source = "auto"

    Args:
        config_path: 配置文件路径，默认为 "config.yaml"

    Returns:
        ValidateConfig 实例
    """
    default_max_code_chars = 20000
    default_max_history_chars = 12000
    default_prompt_language = "zh"
    default_bug_source = "auto"

    config_file = Path(config_path)
    if not config_file.exists():
        return ValidateConfig(
            max_code_chars=default_max_code_chars,
            max_history_chars=default_max_history_chars,
            prompt_language=default_prompt_language,
            bug_source=default_bug_source,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return ValidateConfig(
            max_code_chars=default_max_code_chars,
            max_history_chars=default_max_history_chars,
            prompt_language=default_prompt_language,
            bug_source=default_bug_source,
        )

    validate_data = config_data.get("phase2_validate", {})
    if not isinstance(validate_data, dict):
        validate_data = {}

    max_code_chars = validate_data.get("max_code_chars", default_max_code_chars)
    max_history_chars = validate_data.get("max_history_chars", default_max_history_chars)
    prompt_language = validate_data.get("prompt_language", default_prompt_language)
    bug_source = validate_data.get("bug_source", default_bug_source)

    # 归一化语言设置
    language = str(prompt_language).strip().lower() or "zh"
    if language not in {"zh", "en"}:
        language = "zh"

    return ValidateConfig(
        max_code_chars=max(1, int(max_code_chars)),
        max_history_chars=max(1, int(max_history_chars)),
        prompt_language=language,
        bug_source=str(bug_source).strip().lower(),
    )


def load_phase2_run_config(config_path: str = "config.yaml") -> Phase2RunConfig:
    """Load phase2_run config.

    Defaults:
    - max_detect_retrieve_rounds = 3
    - enable_validate_after_no = True
    - save_record = True
    """

    default_max_rounds = 3
    default_enable_validate_after_no = True
    default_save_record = True

    config_file = Path(config_path)
    if not config_file.exists():
        return Phase2RunConfig(
            max_detect_retrieve_rounds=default_max_rounds,
            enable_validate_after_no=default_enable_validate_after_no,
            save_record=default_save_record,
        )

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config_data: dict[str, Any] = yaml.safe_load(f) or {}
    except Exception:
        return Phase2RunConfig(
            max_detect_retrieve_rounds=default_max_rounds,
            enable_validate_after_no=default_enable_validate_after_no,
            save_record=default_save_record,
        )

    run_data = config_data.get("phase2_run", {})
    if not isinstance(run_data, dict):
        run_data = {}

    max_rounds = run_data.get("max_detect_retrieve_rounds", default_max_rounds)
    enable_validate_after_no = run_data.get(
        "enable_validate_after_no", default_enable_validate_after_no
    )
    save_record = run_data.get("save_record", default_save_record)

    return Phase2RunConfig(
        max_detect_retrieve_rounds=max(0, int(max_rounds)),
        enable_validate_after_no=bool(enable_validate_after_no),
        save_record=bool(save_record),
    )
