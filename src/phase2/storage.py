"""
Phase 2 审计记录存储模块。

提供 AuditRecord 的 JSON 读写功能，包括完整读写和增量更新。
"""

import json
import re
from pathlib import Path

from .config import load_phase2_config
from .schema import AuditRecord, ContextItem, FinalResult, HistoryStep, Property


def save_record(record: AuditRecord, path: str, pretty: bool = True) -> None:
    """保存审计记录到 JSON 文件。

    Args:
        record: 要保存的审计记录
        path: 保存路径
        pretty: 是否格式化输出，True 时使用 indent=2
    """
    # 转换为字典
    data = record.to_dict()

    # 确保父目录存在
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    # 写入文件
    with open(file_path, "w", encoding="utf-8") as f:
        if pretty:
            json.dump(data, f, ensure_ascii=False, indent=2)
        else:
            json.dump(data, f, ensure_ascii=False)


def load_record(path: str) -> AuditRecord:
    """从 JSON 文件加载审计记录。

    Args:
        path: 文件路径

    Returns:
        AuditRecord 实例

    Raises:
        FileNotFoundError: 文件不存在
        json.JSONDecodeError: JSON 格式错误
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return AuditRecord.from_dict(data)


def create_empty_record(
    session_id: str,
    property_id: str,
    rfc: str,
    section: str,
    level: str,
    text: str,
) -> AuditRecord:
    """创建一个空的审计记录。

    Args:
        session_id: 会话 ID
        property_id: 属性 ID
        rfc: RFC 编号
        section: RFC 章节
        level: 要求级别 (MUST/SHOULD/MAY 等)
        text: RFC 要求文本

    Returns:
        新创建的空审计记录
    """
    property_obj = Property(
        id=property_id,
        rfc=rfc,
        section=section,
        level=level,
        text=text,
    )

    return AuditRecord(
        session_id=session_id,
        property=property_obj,
        context_pool=[],
        history=[],
        final_result=None,
    )


def _sanitize_session_id(session_id: str) -> str:
    """将 session_id 转换为安全的文件名。

    替换不适合文件名的字符（如冒号、斜杠等）为下划线。

    Args:
        session_id: 原始 session_id

    Returns:
        安全的文件名字符串
    """
    # 替换不适合文件名的字符为下划线
    safe_name = re.sub(r'[:\\/<>"|?*]', "_", session_id)
    return safe_name


def build_default_record_path(
    session_id: str, config_path: str = "config.yaml"
) -> str:
    """构建默认的审计记录保存路径。

    从 config.yaml 读取 phase2.data_dir，生成路径：
    {data_dir}/{sanitized_session_id}.json

    Args:
        session_id: 会话 ID
        config_path: 配置文件路径

    Returns:
        完整的文件路径
    """
    # 加载配置
    config = load_phase2_config(config_path)

    # 清理 session_id 为安全的文件名
    safe_session_id = _sanitize_session_id(session_id)

    # 构建路径
    data_dir = Path(config.data_dir)
    file_path = data_dir / f"{safe_session_id}.json"

    return str(file_path)


# --- 增量更新功能 ---


def _resolve_pretty(pretty: bool | None, config_path: str = "config.yaml") -> bool:
    """解析 pretty 参数。

    优先级：显式传入 > config.yaml > 默认值 True

    Args:
        pretty: 显式传入的 pretty 参数
        config_path: 配置文件路径

    Returns:
        最终使用的 pretty 值
    """
    if pretty is not None:
        return pretty

    # 从配置读取
    try:
        config = load_phase2_config(config_path)
        return config.pretty_json
    except Exception:
        # 读取失败，使用默认值
        return True


def save_record_inplace(
    record: AuditRecord, path: str, pretty: bool | None = None
) -> None:
    """保存已在内存中修改过的审计记录。

    与 save_record 类似，但 pretty 参数支持 None（自动从配置读取）。

    Args:
        record: 要保存的审计记录
        path: 保存路径
        pretty: 是否格式化输出，None 时自动从配置读取
    """
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)


def append_context_item(
    path: str, item: ContextItem, pretty: bool | None = None
) -> AuditRecord:
    """追加一个上下文项到已有的审计记录。

    加载 -> 追加 -> 保存 -> 返回

    Args:
        path: 审计记录文件路径
        item: 要追加的上下文项
        pretty: 是否格式化输出，None 时自动从配置读取

    Returns:
        更新后的审计记录
    """
    record = load_record(path)
    record.add_context(item)
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)
    return record


def append_context_items(
    path: str, items: list[ContextItem], pretty: bool | None = None
) -> AuditRecord:
    """批量追加多个上下文项到已有的审计记录。

    加载 -> 批量追加 -> 保存 -> 返回

    Args:
        path: 审计记录文件路径
        items: 要追加的上下文项列表
        pretty: 是否格式化输出，None 时自动从配置读取

    Returns:
        更新后的审计记录
    """
    record = load_record(path)
    record.add_contexts(items)
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)
    return record


def append_history_step(
    path: str, step: HistoryStep, pretty: bool | None = None
) -> AuditRecord:
    """追加一个历史步骤到已有的审计记录。

    加载 -> 追加 -> 保存 -> 返回

    Args:
        path: 审计记录文件路径
        step: 要追加的历史步骤
        pretty: 是否格式化输出，None 时自动从配置读取

    Returns:
        更新后的审计记录
    """
    record = load_record(path)
    record.add_history_step(step)
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)
    return record


def update_final_result(
    path: str, result: FinalResult, pretty: bool | None = None
) -> AuditRecord:
    """更新已有审计记录的最终结果。

    加载 -> 更新 -> 保存 -> 返回

    Args:
        path: 审计记录文件路径
        result: 新的最终结果
        pretty: 是否格式化输出，None 时自动从配置读取

    Returns:
        更新后的审计记录
    """
    record = load_record(path)
    record.set_final_result(result)
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)
    return record


def clear_final_result(path: str, pretty: bool | None = None) -> AuditRecord:
    """清空已有审计记录的最终结果。

    加载 -> 清空 -> 保存 -> 返回

    Args:
        path: 审计记录文件路径
        pretty: 是否格式化输出，None 时自动从配置读取

    Returns:
        更新后的审计记录
    """
    record = load_record(path)
    record.clear_final_result()
    resolved_pretty = _resolve_pretty(pretty)
    save_record(record, path, pretty=resolved_pretty)
    return record
