"""Machine-readable feature-checklist registry.

The registry contains only project-owned or explicitly recorded values.
Unknown dimensional targets remain unresolved rather than becoming defaults.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True, slots=True)
class ChecklistModule:
    module_id: str
    features: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FeatureRequirement:
    feature_id: str
    location: str
    applicability: str
    dimension_fields: tuple[str, ...]
    expected_basis: str
    expected_value_mm: float | None = None
    expected_min_mm: float | None = None
    expected_max_mm: float | None = None
    tolerance_mm: float = 0.02
    inspection_method: str = "re-import STEP and measure at the named datum"
    executable: bool = False


@dataclass(frozen=True, slots=True)
class FeatureReportRow:
    configuration: str
    representation: str
    feature_id: str
    location: str
    expected_value_mm: float | None
    expected_min_mm: float | None
    expected_max_mm: float | None
    actual_measurement: float | None
    tolerance_mm: float
    status: str
    reason: str
    step_hash: str

    def to_dict(self) -> dict[str, object]:
        return {
            "configuration": self.configuration,
            "representation": self.representation,
            "feature_id": self.feature_id,
            "location": self.location,
            "expected_value_mm": self.expected_value_mm,
            "expected_min_mm": self.expected_min_mm,
            "expected_max_mm": self.expected_max_mm,
            "actual_measurement": self.actual_measurement,
            "tolerance_mm": self.tolerance_mm,
            "status": self.status,
            "reason": self.reason,
            "step_hash": self.step_hash,
        }


MODULES = (
    ChecklistModule("body", ("solid", "bounding_box", "bearing_face_to_tip", "positive_volume")),
    ChecklistModule("head", ("head_diameter", "head_height", "upper_external_chamfer", "lower_external_chamfer")),
    ChecklistModule("drive", ("socket_af", "socket_depth", "socket_entrance")),
    ChecklistModule("thread", ("thread_coverage", "thread_transition")),
    ChecklistModule("nut", ("width_across_flats", "nut_height", "bore_diameter")),
)


def load_feature_checklists(project_root: Path | str) -> dict[str, object]:
    root = Path(project_root)
    path = root / "docs" / "inspection" / "checklists.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    modules = {row["module_id"]: set(row["features"]) for row in payload["modules"]}
    for module in MODULES:
        if module.module_id not in modules:
            raise ValueError(f"missing checklist module: {module.module_id}")
    return payload


def validate_variant_coverage(project_root: Path | str) -> dict[str, object]:
    root = Path(project_root)
    path = root / "docs" / "inspection" / "variant-coverage.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ids = [row["variant_id"] for row in rows]
    duplicates = sorted({value for value in ids if ids.count(value) > 1})
    payload = load_feature_checklists(root)
    modules = {row["module_id"] for row in payload["modules"]}
    missing_modules = sorted({
        module
        for row in rows
        for module in row["checklist_modules"].split(";")
        if module not in modules
    })
    return {
        "row_count": len(rows),
        "unique_variant_count": len(set(ids)),
        "duplicate_variant_ids": duplicates,
        "missing_modules": missing_modules,
        "ok": len(rows) == len(set(ids)) == 57 and not duplicates and not missing_modules,
    }
