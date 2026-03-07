"""Phase 2 workflow runner.

Provides a reusable state-machine entrypoint for running full Phase 2 on
single or multiple RFC properties.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from .config import load_phase2_config
from .detect import Detector
from .localize import Localizer
from .retrieve import Retriever
from .schema import AuditRecord, FinalResult, HistoryStep
from .storage import build_default_record_path, create_empty_record, save_record
from .validate import Validator


@dataclass
class Phase2RunConfig:
    """Runtime config for Phase 2 state-machine execution."""

    max_detect_retrieve_rounds: int
    enable_validate_after_no: bool
    save_record: bool


def load_phase2_run_config(config_path: str = "config.yaml") -> Phase2RunConfig:
    """Load phase2_run config from config.yaml with safe defaults."""
    # Import locally to avoid circular dependency between modules.
    from .config import load_phase2_run_config as _load_phase2_run_config

    cfg = _load_phase2_run_config(config_path)
    return Phase2RunConfig(
        max_detect_retrieve_rounds=cfg.max_detect_retrieve_rounds,
        enable_validate_after_no=cfg.enable_validate_after_no,
        save_record=cfg.save_record,
    )


class Phase2Runner:
    """Reusable Phase 2 state-machine runner."""

    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = config_path
        self.run_config = load_phase2_run_config(config_path)
        self.phase2_config = load_phase2_config(config_path)

        self.localizer = Localizer(config_path)
        self.detector = Detector(config_path)
        self.validator = Validator(config_path)
        self._retriever: Retriever | None = None

    def _get_retriever(self) -> Retriever:
        if self._retriever is None:
            self._retriever = Retriever(self.config_path)
        return self._retriever

    def _create_record_for_property(self, property_item: dict) -> AuditRecord:
        required = ("id", "rfc", "section", "level", "text")
        missing = [key for key in required if key not in property_item]
        if missing:
            raise ValueError(f"property_item missing required fields: {missing}")

        prop_id = str(property_item["id"])
        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        session_id = f"{prop_id}:{now}:{uuid4().hex[:8]}"

        return create_empty_record(
            session_id=session_id,
            property_id=prop_id,
            rfc=str(property_item["rfc"]),
            section=str(property_item["section"]),
            level=str(property_item["level"]),
            text=str(property_item["text"]),
        )

    def _get_latest_history_by_stage(
        self, record: AuditRecord, stage_name: str
    ) -> HistoryStep | None:
        for step in reversed(record.history):
            if step.stage == stage_name:
                return step
        return None

    def _get_latest_detection_label(self, record: AuditRecord) -> str | None:
        latest = self._get_latest_history_by_stage(record, "DETECTION")
        if latest is None or not isinstance(latest.output, dict):
            return None
        label = str(latest.output.get("label", "")).strip().upper()
        return label if label in {"YES", "NO", "UNKNOWN"} else None

    def _get_latest_validation_label(self, record: AuditRecord) -> str | None:
        latest = self._get_latest_history_by_stage(record, "VALIDATION")
        if latest is None or not isinstance(latest.output, dict):
            return None
        label = str(latest.output.get("label", "")).strip().upper()
        return label if label in {"CONFIRMED", "REJECTED"} else None

    def _set_final_result(self, record: AuditRecord) -> None:
        detection_label = self._get_latest_detection_label(record)
        validation_label = self._get_latest_validation_label(record)

        final_label = "UNKNOWN"

        if detection_label == "YES":
            final_label = "CONFORM"
        elif detection_label == "NO":
            if validation_label == "CONFIRMED":
                final_label = "VIOLATION"
            elif validation_label == "REJECTED":
                final_label = "FALSE_POSITIVE"
            else:
                final_label = "UNKNOWN"
        elif detection_label == "UNKNOWN":
            final_label = "UNKNOWN"

        record.set_final_result(FinalResult(label=final_label))

    def _save_record(self, record: AuditRecord) -> str:
        path = build_default_record_path(record.session_id, config_path=self.config_path)
        save_record(record, path, pretty=self.phase2_config.pretty_json)
        return path

    def run_property(self, property_item: dict) -> AuditRecord:
        """Run full Phase 2 flow on one property using state-machine logic."""
        record = self._create_record_for_property(property_item)

        # INIT -> LOCALIZE
        record = self.localizer.run(record)

        # DETECT <-> RETRIEVE loop (bounded)
        rounds = 0
        while True:
            record = self.detector.run(record)
            detect_label = self._get_latest_detection_label(record)

            if detect_label == "YES":
                break

            if detect_label == "NO":
                if self.run_config.enable_validate_after_no:
                    record = self.validator.run(record)
                break

            # Treat missing/invalid labels as UNKNOWN for safety.
            if rounds >= self.run_config.max_detect_retrieve_rounds:
                break

            retriever = self._get_retriever()
            record = retriever.run(record)
            rounds += 1

        self._set_final_result(record)

        if self.run_config.save_record:
            self._save_record(record)

        return record

    def run_property_and_save(self, property_item: dict) -> tuple[AuditRecord, str]:
        """Run one property and always persist the result record."""
        record = self.run_property(property_item)
        path = self._save_record(record)
        return record, path

    def run_properties(self, properties: list[dict]) -> list[AuditRecord]:
        """Batch entrypoint that reuses run_property for each input item."""
        records: list[AuditRecord] = []
        for item in properties:
            try:
                records.append(self.run_property(item))
            except Exception as exc:
                prop_id = item.get("id", "<unknown>") if isinstance(item, dict) else "<invalid>"
                print(f"[phase2-runner] skip property {prop_id}: {exc}")
        return records
