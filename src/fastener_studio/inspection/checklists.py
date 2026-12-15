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
    directory = root / "docs" / "inspection"
    with (directory / "variant-inventory.csv").open("r", encoding="utf-8-sig", newline="") as stream:
        inventory_rows = list(csv.DictReader(stream))
    with (directory / "variant-coverage.csv").open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    payload = load_feature_checklists(root)
    inventory_ids = [row["form_id"] for row in inventory_rows]
    coverage_ids = [row["variant_id"] for row in rows]
    checklist_ids = [row["variant_id"] for row in payload["variants"]]
    inventory_set = set(inventory_ids)
    checklist_set = set(checklist_ids)
    duplicate_inventory_ids = sorted({
        value for value in inventory_ids if inventory_ids.count(value) > 1
    })
    duplicate_checklist_ids = sorted({
        value for value in checklist_ids if checklist_ids.count(value) > 1
    })
    duplicate_coverage_ids = sorted({
        value for value in coverage_ids if coverage_ids.count(value) > 1
    })
    modules = {row["module_id"] for row in payload["modules"]}
    missing_modules = sorted({
        module
        for variant in payload["variants"]
        for module in variant["checklist_modules"]
        if module not in modules
    })
    documented_count = sum(
        variant["checklist_status"] == "documented"
        for variant in payload["variants"]
    )
    executable_variants = sorted(
        variant["variant_id"]
        for variant in payload["variants"]
        if variant["step_inspection_status"] == "executable_for_reviewed_profile"
    )
    missing_ids = sorted(inventory_set - checklist_set)
    extra_ids = sorted(checklist_set - inventory_set)
    missing_coverage_ids = sorted(inventory_set - set(coverage_ids))
    extra_coverage_ids = sorted(set(coverage_ids) - inventory_set)
    ok = (
        len(inventory_ids) == len(set(inventory_ids)) == 57
        and len(coverage_ids) == len(set(coverage_ids)) == 57
        and len(checklist_ids) == len(set(checklist_ids)) == 57
        and not missing_ids
        and not extra_ids
        and not missing_coverage_ids
        and not extra_coverage_ids
        and not duplicate_inventory_ids
        and not duplicate_checklist_ids
        and not duplicate_coverage_ids
        and not missing_modules
    )
    return {
        "inventory_row_count": len(inventory_rows),
        "checklist_registry_count": len(checklist_ids),
        "coverage_row_count": len(rows),
        "missing_variant_ids": missing_ids,
        "extra_variant_ids": extra_ids,
        "missing_coverage_ids": missing_coverage_ids,
        "extra_coverage_ids": extra_coverage_ids,
        "duplicate_inventory_ids": duplicate_inventory_ids,
        "duplicate_checklist_ids": duplicate_checklist_ids,
        "duplicate_coverage_ids": duplicate_coverage_ids,
        "documented_variant_count": documented_count,
        "executable_step_inspection_count": len(executable_variants),
        "executable_step_inspection_variants": executable_variants,
        "not_yet_executable_variant_ids": sorted(checklist_set - set(executable_variants)),
        "missing_modules": missing_modules,
        "ok": ok,
    }
