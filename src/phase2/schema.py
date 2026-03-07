"""
Phase 2 审计记录数据结构定义。

定义了用于审计工作流的核心数据类：
- Property: RFC 属性定义
- ContextItem: 上下文池中的代码元素
- HistoryStep: 审计历史步骤
- FinalResult: 最终审计结果
- AuditRecord: 完整的审计记录
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class Property:
    """RFC 属性定义。"""

    id: str
    rfc: str
    section: str
    level: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        """转换为字典。"""
        return {
            "id": self.id,
            "rfc": self.rfc,
            "section": self.section,
            "level": self.level,
            "text": self.text,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Property":
        """从字典创建实例。"""
        return cls(
            id=data["id"],
            rfc=data["rfc"],
            section=data["section"],
            level=data["level"],
            text=data["text"],
        )


@dataclass
class ContextItem:
    """上下文池中的代码元素。

    kind 只允许: "function" / "macro" / "type"
    """

    kind: str
    path: str
    name: str
    content: str

    def to_dict(self) -> dict[str, Any]:
        """转换为字典。"""
        return {
            "kind": self.kind,
            "path": self.path,
            "name": self.name,
            "content": self.content,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextItem":
        """从字典创建实例。"""
        return cls(
            kind=data["kind"],
            path=data["path"],
            name=data["name"],
            content=data["content"],
        )


@dataclass
class HistoryStep:
    """审计历史中的一个步骤。

    stage 只允许: "LOCALIZATION" / "DETECTION" / "RETRIEVAL" / "VALIDATION"
    """

    stage: str
    input: dict[str, Any]
    output: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """转换为字典。"""
        return {
            "stage": self.stage,
            "input": self.input,
            "output": self.output,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HistoryStep":
        """从字典创建实例。"""
        return cls(
            stage=data["stage"],
            input=data["input"],
            output=data["output"],
        )


@dataclass
class FinalResult:
    """最终审计结果。

    label 允许: "CONFORM" / "VIOLATION" / "FALSE_POSITIVE" / "UNKNOWN"
    """

    label: str

    def to_dict(self) -> dict[str, Any]:
        """转换为字典。"""
        return {
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FinalResult":
        """从字典创建实例。"""
        return cls(label=data["label"])


@dataclass
class AuditRecord:
    """完整的审计记录。"""

    session_id: str
    property: Property
    context_pool: list[ContextItem]
    history: list[HistoryStep]
    final_result: FinalResult | None

    def to_dict(self) -> dict[str, Any]:
        """转换为字典，可直接 JSON 序列化。"""
        return {
            "session_id": self.session_id,
            "property": self.property.to_dict(),
            "context_pool": [item.to_dict() for item in self.context_pool],
            "history": [step.to_dict() for step in self.history],
            "final_result": self.final_result.to_dict() if self.final_result else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AuditRecord":
        """从字典恢复实例，正确处理嵌套对象。"""
        return cls(
            session_id=data["session_id"],
            property=Property.from_dict(data["property"]),
            context_pool=[ContextItem.from_dict(item) for item in data["context_pool"]],
            history=[HistoryStep.from_dict(step) for step in data["history"]],
            final_result=(
                FinalResult.from_dict(data["final_result"])
                if data["final_result"]
                else None
            ),
        )

    # --- 增量更新方法 ---

    def add_context(self, item: ContextItem) -> None:
        """追加一个上下文项到 context_pool。

        Args:
            item: 要追加的上下文项
        """
        self.context_pool.append(item)

    def add_contexts(self, items: list[ContextItem]) -> None:
        """批量追加多个上下文项到 context_pool。

        Args:
            items: 要追加的上下文项列表
        """
        self.context_pool.extend(items)

    def add_history_step(self, step: HistoryStep) -> None:
        """追加一个历史步骤到 history。

        Args:
            step: 要追加的历史步骤
        """
        self.history.append(step)

    def set_final_result(self, result: FinalResult) -> None:
        """设置最终审计结果。

        Args:
            result: 最终结果
        """
        self.final_result = result

    def clear_final_result(self) -> None:
        """清空最终审计结果，将其置为 None。"""
        self.final_result = None

    def history_count(self) -> int:
        """返回历史步骤数量。"""
        return len(self.history)

    def context_count(self) -> int:
        """返回上下文项数量。"""
        return len(self.context_pool)
