"""
Phase 2 审计记录基础设施。

提供审计记录的数据结构、配置管理和存储功能。
"""

from .config import (
    DetectionConfig,
    LocalizationConfig,
    Phase2Config,
    RetrievalConfig,
    RetrieveConfig,
        ValidateConfig,
    load_detection_config,
    load_localization_config,
    load_phase2_config,
    load_retrieval_config,
    load_retrieve_config,
    load_validate_config,
)
from .detect import Detector
from .localize import Localizer
from .retrieval_index import RetrievalIndex
from .retrieve import Retriever
from .validate import Validator
from .schema import AuditRecord, ContextItem, FinalResult, HistoryStep, Property
from .storage import (
    append_context_item,
    append_context_items,
    append_history_step,
    build_default_record_path,
    clear_final_result,
    create_empty_record,
    load_record,
    save_record,
    save_record_inplace,
    update_final_result,
)

__all__ = [
    # Schema
    "Property",
    "ContextItem",
    "HistoryStep",
    "FinalResult",
    "AuditRecord",
    # Config
    "Phase2Config",
    "load_phase2_config",
    "DetectionConfig",
    "load_detection_config",
    "LocalizationConfig",
    "load_localization_config",
    "RetrievalConfig",
    "load_retrieval_config",
    "RetrieveConfig",
    "load_retrieve_config",
        "ValidateConfig",
        "load_validate_config",
    # Storage - 基础功能
    "save_record",
    "load_record",
    "create_empty_record",
    "build_default_record_path",
    # Storage - 增量更新功能
    "save_record_inplace",
    "append_context_item",
    "append_context_items",
    "append_history_step",
    "update_final_result",
    "clear_final_result",
    # Localization
    "Localizer",
    # Detection
    "Detector",
    # Retrieval
    "RetrievalIndex",
    "Retriever",
    # Validation
    "Validator",
]
