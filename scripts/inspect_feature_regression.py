"""One-command feature-inspection demonstration."""

from __future__ import annotations

import json
import tempfile
from dataclasses import replace
from pathlib import Path

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    DriveType,
    HeadedSelection,
    HeadGeometry,
    NutSelection,
    ThreadCoverage,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.export.step import export_step
from fastener_studio.inspection import inspect_reimported_step
from fastener_studio.inspection.pre_generation import inspect_resolved_requirements
from fastener_studio.inspection.pre_generation import FeatureRequirementError
from fastener_studio.domain.resolved import ResolvedDimension

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "datasets"
M64_FIXTURES = ROOT / "tests" / "fixtures" / "inspection-m64"
PARTIAL_SOCKET_FIXTURES = ROOT / "tests" / "fixtures" / "inspection-iso4762"


def m64_reference(catalogue, representation, *, legacy=False):
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("64"),
            pitch_um=parse_length_um("6"),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="not-stated", dataset_id="inspection-m64-iso4032"
            ),
        ),
    )
    if legacy:
        dimensions = dict(resolved.dimensions)
        for key, value in (
            ("nut_top_chamfer_radial", 1_200),
            ("nut_top_chamfer_axial", 800),
            ("nut_bottom_chamfer_radial", 1_200),
            ("nut_bottom_chamfer_axial", 800),
        ):
            dimensions[key] = ResolvedDimension(key, "length", value, None, "cad", None)
        resolved = replace(resolved, dimensions=dimensions)
    geometry = build_hex_nut(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def partial_socket_reference(catalogue, length, representation):
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um("6"),
            pitch_um=parse_length_um("1"),
            length_um=parse_length_um(str(length)),
            thread_coverage=ThreadCoverage.PARTIAL,
            standard_preference=StandardPreference(
                "ISO", "4762", edition="2004",
                dataset_id="inspection-iso4762-partial",
            ),
        ),
    )
    geometry = build_socket_head_fastener(
        resolved,
        GeometryOptions(thread_representation=representation),
    )
    return resolved, geometry


def main() -> int:
    catalogue = load_catalogue(FIXTURES)
    m64_catalogue = load_catalogue(M64_FIXTURES)
    partial_socket_catalogue = load_catalogue(PARTIAL_SOCKET_FIXTURES)
    accepted_socket = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um("6"),
            pitch_um=parse_length_um("1"),
            length_um=parse_length_um("20"),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("SYNTH", "9070"),
        ),
    )

    accepted_nut = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("6"),
            pitch_um=parse_length_um("1"),
            standard_preference=StandardPreference("SYNTH", "9076"),
        ),
    )

    reports = []
    with tempfile.TemporaryDirectory(prefix="feature-inspection-") as temp:
        temp_path = Path(temp)
        for representation in (ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL):
            inspect_resolved_requirements(accepted_socket)
            geometry = build_socket_head_fastener(
                accepted_socket,
                GeometryOptions(thread_representation=representation),
            )
            step = export_step(geometry.solid, temp_path / f"socket-{representation.value}.step")
            reports.extend(row.to_dict() for row in inspect_reimported_step(
                accepted_socket, geometry.solid, representation.value, step
            ))

            inspect_resolved_requirements(accepted_nut)
            nut = build_hex_nut(
                accepted_nut,
                GeometryOptions(thread_representation=representation),
            )
            step = export_step(nut.solid, temp_path / f"nut-{representation.value}.step")
            reports.extend(row.to_dict() for row in inspect_reimported_step(
                accepted_nut, nut.solid, representation.value, step
            ))

        # A valid sharp-edged socket that preserves the envelope but omits the
        # upper rim chamfer must fail at the specific upper-rim location.
        socket_dimensions = dict(accepted_socket.dimensions)
        socket_dimensions.pop("head_top_chamfer_radial")
        socket_dimensions.pop("head_top_chammer_axial", None)
        socket_dimensions.pop("head_top_chamfer_axial")
        sharp_socket = replace(accepted_socket, dimensions=socket_dimensions)
        sharp_geometry = build_socket_head_fastener(sharp_socket)
        sharp_step = export_step(sharp_geometry.solid, temp_path / "sharp-socket-simplified.step")
        reports.extend(row.to_dict() for row in inspect_reimported_step(
            sharp_socket, sharp_geometry.solid, "simplified", sharp_step
        ))

        for representation in (ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL):
            for case, legacy in (("approved", False), ("legacy", True)):
                m64, m64_geometry = m64_reference(
                    m64_catalogue, representation, legacy=legacy
                )
                inspect_resolved_requirements(m64)
                m64_step = export_step(
                    m64_geometry.solid,
                    temp_path / f"m64-{case}-{representation.value}.step",
                )
                reports.extend(row.to_dict() for row in inspect_reimported_step(
                    m64, m64_geometry.solid, representation.value, m64_step
                ))

        for length in (35, 40, 60):
            for representation in (
                ThreadRepresentation.SIMPLIFIED,
                ThreadRepresentation.VISUAL,
            ):
                partial, partial_geometry = partial_socket_reference(
                    partial_socket_catalogue, length, representation
                )
                inspect_resolved_requirements(partial)
                partial_step = export_step(
                    partial_geometry.solid,
                    temp_path / f"iso4762-m6x{length}-{representation.value}.step",
                )
                reports.extend(row.to_dict() for row in inspect_reimported_step(
                    partial, partial_geometry.solid, representation.value, partial_step
                ))

        missing_socket = dict(accepted_socket.dimensions)
        missing_socket.pop("head_lower_chamfer_axial")
        try:
            inspect_resolved_requirements(replace(accepted_socket, dimensions=missing_socket))
        except FeatureRequirementError as exc:
            reports.append({
                "configuration": "SYNTH 9070:M6x20",
                "representation": "pre-generation",
                "feature_id": "socket.head_lower",
                "location": "lower bearing-face rim",
                "expected_value_mm": None,
                "expected_min_mm": None,
                "expected_max_mm": None,
                "actual_measurement": None,
                "tolerance_mm": 0.02,
                "status": "fail",
                "reason": f"missing required field: {exc.missing[0].field}",
                "step_hash": "",
            })

    sample = ROOT / "docs" / "inspection" / "sample-report.json"
    sample.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
    passed = sum(row["status"] == "pass" for row in reports)
    failed = sum(row["status"] == "fail" for row in reports)
    unobservable = sum(row["status"] == "unobservable" for row in reports)
    open_rows = sum(row["status"] == "open" for row in reports)
    m64_results = {}
    partial_results = {}
    outer_chamfer_ids = (
        "nut.external_top",
        "nut.external_top_depth",
        "nut.external_bottom",
        "nut.external_bottom_depth",
    )
    for representation in ("simplified", "visual"):
        m64_results[representation] = {}
        for case, label in (
            ("approved reference", "approved"),
            ("legacy negative reference", "legacy"),
        ):
            case_rows = [
                row for row in reports
                if f"M64x6 normal hex nut {case}" in row["configuration"]
                and row["representation"] == representation
            ]
            m64_results[representation][label] = {
                "solid": next(
                    row["status"] for row in case_rows
                    if row["feature_id"] == "body.solid"
                ),
                "outer_chamfers": {
                    row["feature_id"]: row["status"]
                    for row in case_rows
                    if row["feature_id"] in outer_chamfer_ids
                },
            }
    for length, expected_start in ((35, 8.5), (40, 13.5), (60, 33.5)):
        partial_results[f"M6x{length}"] = {}
        for representation in ("simplified", "visual"):
            case_rows = [
                row for row in reports
                if f"M6x{length} partial" in row["configuration"]
                and row["representation"] == representation
            ]
            transition = next(
                row for row in case_rows
                if row["feature_id"] == "socket.thread_transition"
            )
            transition_input = next(
                row for row in case_rows
                if row["feature_id"] == "socket.thread_transition_input"
            )
            extent_input = next(
                row for row in case_rows
                if row["feature_id"] == "socket.threaded_extent_input"
            )
            extent = next(
                row for row in case_rows
                if row["feature_id"] == "socket.threaded_extent"
            )
            groove = next(
                (
                    row for row in case_rows
                    if row["feature_id"] == "socket.thread_transition_visual_groove"
                ),
                None,
            )
            partial_results[f"M6x{length}"][representation] = {
                "selected_thread_start_mm": transition["expected_value_mm"],
                "expected_thread_start_mm": expected_start,
                "threaded_extent_mm": extent["expected_value_mm"],
                "thread_start_input_status": transition_input["status"],
                "threaded_extent_input_status": extent_input["status"],
                "transition_status": transition["status"],
                "transition_measurement_mm": transition["actual_measurement"],
                "bearing_adjacent_groove_center_mm": (
                    groove["actual_measurement"] if groove else None
                ),
                "bearing_adjacent_groove_status": groove["status"] if groove else None,
                "threaded_extent_status": extent["status"],
            }
    print(json.dumps({
        "report": str(sample),
        "passed": passed,
        "failed": failed,
        "unobservable": unobservable,
        "open": open_rows,
        "m64_references": m64_results,
        "partial_thread_controls": partial_results,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
