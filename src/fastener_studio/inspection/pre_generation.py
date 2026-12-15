"""Pre-generation feature requirement checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..domain.resolved import ResolvedFastener


@dataclass(frozen=True, slots=True)
class FeatureRequirementResult:
    feature_id: str
    location: str
    field: str
    status: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "feature_id": self.feature_id,
            "location": self.location,
            "field": self.field,
            "status": self.status,
            "reason": self.reason,
        }


class FeatureRequirementError(ValueError):
    def __init__(self, configuration: str, missing: Iterable[FeatureRequirementResult]):
        self.configuration = configuration
        self.missing = tuple(missing)
        super().__init__(
            f"Resolved configuration {configuration!r} is missing required feature inputs: "
            + "; ".join(f"{row.feature_id}.{row.field}" for row in self.missing)
        )


def _config(resolved: ResolvedFastener) -> str:
    standard = resolved.standard
    variant = resolved.variant.to_dict()
    diameter = resolved.selection.get("diameter_mm")
    length = resolved.selection.get("length_mm")
    return f"{standard.designation}:{diameter}:{length}:{variant}"


def inspect_resolved_requirements(resolved: ResolvedFastener) -> tuple[FeatureRequirementResult, ...]:
    """Return requirements scoped to the resolved variant.

    Missing reviewed-profile chamfer inputs are reported even though those fields
    remain optional in the general dataset schema.
    """

    rows: list[FeatureRequirementResult] = []
    category = resolved.category.value
    variant = resolved.variant
    standard = resolved.standard
    socket_profile = (
        category == "headed_fastener"
        and variant.head == "cylindrical"
        and variant.drive == "internal_hex"
        and (
            (standard.system == "ISO" and standard.number == "4762")
            or standard.dataset_id in {"synth-socket-9070", "research-iso-4762-2004"}
        )
    )
    nut_profile = (
        category == "nut"
        and variant.nut_geometry == "hex"
        and (
            (standard.system == "ISO" and standard.number == "4032")
            or standard.dataset_id in {"iso-4032-2023-hex", "research-iso-4032-untagged", "synth-nut-9076"}
        )
    )

    if socket_profile:
        pairs = (
            ("socket.thread_tip", "threaded tip", "end_chamfer_length", "end_chamfer_angle_deg"),
            ("socket.head_top", "upper outer head rim", "head_top_chamfer_radial", "head_top_chamfer_axial"),
            ("socket.head_lower", "lower bearing-face rim", "head_lower_chamfer_radial", "head_lower_chamfer_axial"),
            ("socket.entrance", "hex-socket entrance", "socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth"),
        )
        for feature_id, location, first, second in pairs:
            first_dim = resolved.dimensions.get(first)
            second_dim = resolved.dimensions.get(second)
            if first_dim is None or second_dim is None:
                missing = first if first_dim is None else second
                rows.append(FeatureRequirementResult(
                    feature_id, location, missing, "missing",
                    f"Reviewed socket-head profile requires {missing}",
                ))
            else:
                rows.append(FeatureRequirementResult(
                    feature_id, location, first + "," + second, "present",
                    "Required reviewed-profile chamfer inputs are resolved",
                ))

    if nut_profile:
        pairs = (
            ("nut.external_top", "upper external hex chamfer", "nut_top_chamfer_radial", "nut_top_chamfer_axial"),
            ("nut.external_bottom", "lower external hex chamfer", "nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial"),
            ("nut.bore_upper", "upper bore entrance", "bore_upper_entrance_diameter", "bore_upper_entrance_depth"),
            ("nut.bore_lower", "lower bore entrance", "bore_lower_entrance_diameter", "bore_lower_entrance_depth"),
        )
        for feature_id, location, first, second in pairs:
            first_dim = resolved.dimensions.get(first)
            second_dim = resolved.dimensions.get(second)
            if first_dim is None or second_dim is None:
                missing = first if first_dim is None else second
                rows.append(FeatureRequirementResult(
                    feature_id, location, missing, "missing",
                    f"Reviewed normal-hex-nut profile requires {missing}",
                ))
            else:
                rows.append(FeatureRequirementResult(
                    feature_id, location, first + "," + second, "present",
                    "Required reviewed-profile chamfer inputs are resolved",
                ))

    missing = [row for row in rows if row.status == "missing"]
    if missing:
        raise FeatureRequirementError(_config(resolved), missing)
    return tuple(rows)
