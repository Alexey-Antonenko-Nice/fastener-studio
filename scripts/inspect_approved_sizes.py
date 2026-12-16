"""Generate the approved-size post-export feature-inspection report."""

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
from fastener_studio.domain.resolved import ResolvedDimension
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.export.step import export_step
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.inspection import inspect_reimported_step
from fastener_studio.inspection.pre_generation import inspect_resolved_requirements

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "tests" / "fixtures"
APPROVED_SOCKET = FIXTURE_ROOT / "inspection-approved-iso4762"
APPROVED_M16 = FIXTURE_ROOT / "inspection-approved-iso4032"
M64_FIXTURE = FIXTURE_ROOT / "inspection-m64"
PRODUCTION = ROOT / "data" / "datasets"


def _socket(catalogue, diameter: str, length: str, representation):
    resolved = resolve(
        catalogue,
        HeadedSelection(
            head=HeadGeometry.CYLINDRICAL,
            drive=DriveType.INTERNAL_HEX,
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um("1" if diameter == "6" else "1.25"),
            length_um=parse_length_um(length),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference(
                "ISO", "4762", edition="2004",
                dataset_id="inspection-iso4762-approved",
            ),
        ),
    )
    return resolved, build_socket_head_fastener(
        resolved, GeometryOptions(thread_representation=representation)
    )


def _m16(catalogue, representation):
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("1.6"),
            pitch_um=parse_length_um("0.35"),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="not-stated",
                dataset_id="inspection-m1.6-iso4032",
            ),
        ),
    )
    return resolved, build_hex_nut(
        resolved, GeometryOptions(thread_representation=representation)
    )


def _production(catalogue, diameter: str, representation):
    pitch = {"6": "1", "8": "1.25", "10": "1.5"}[diameter]
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um(diameter),
            pitch_um=parse_length_um(pitch),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="2023",
                dataset_id="iso-4032-2023-hex",
            ),
        ),
    )
    return resolved, build_hex_nut(
        resolved, GeometryOptions(thread_representation=representation)
    )


def _m64(catalogue, representation, *, legacy: bool = False):
    resolved = resolve(
        catalogue,
        NutSelection(
            geometry="hex",
            diameter_um=parse_length_um("64"),
            pitch_um=parse_length_um("6"),
            standard_preference=StandardPreference(
                "ISO", "4032", edition="not-stated",
                dataset_id="inspection-m64-iso4032",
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
    return resolved, build_hex_nut(
        resolved, GeometryOptions(thread_representation=representation)
    )


def _socket_missing_chamfers(catalogue, diameter: str, length: str, representation):
    reference, _ = _socket(catalogue, diameter, length, representation)
    keys = {
        "end_chamfer_length", "end_chamfer_angle_deg",
        "head_top_chamfer_radial", "head_top_chamfer_axial",
        "head_lower_chamfer_radial", "head_lower_chamfer_axial",
        "socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth",
    }
    dimensions = {
        key: value for key, value in reference.dimensions.items() if key not in keys
    }
    defective = replace(reference, dimensions=dimensions)
    geometry = build_socket_head_fastener(
        defective, GeometryOptions(thread_representation=representation)
    )
    return reference, geometry


def _append(report, resolved, solid, representation, step, label):
    inspect_resolved_requirements(resolved)
    for row in inspect_reimported_step(resolved, solid, representation.value, step):
        item = row.to_dict()
        item["case"] = label
        report.append(item)


def main() -> int:
    socket_catalogue = load_catalogue(APPROVED_SOCKET)
    m16_catalogue = load_catalogue(APPROVED_M16)
    m64_catalogue = load_catalogue(M64_FIXTURE)
    production_catalogue = load_catalogue(PRODUCTION)
    report = []
    with tempfile.TemporaryDirectory(prefix="approved-size-inspection-") as temp:
        output = Path(temp)
        for representation in (ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL):
            for diameter, length in (("6", "20"), ("8", "30")):
                resolved, geometry = _socket(
                    socket_catalogue, diameter, length, representation
                )
                step = export_step(
                    geometry.solid,
                    output / f"approved-socket-m{diameter}-{representation.value}.step",
                )
                _append(report, resolved, geometry.solid, representation, step,
                        f"approved ISO 4762 M{diameter}x{length}")

            for key, builder, label in (
                ("m1.6", lambda: _m16(m16_catalogue, representation), "approved M1.6 research nut"),
                ("m6", lambda: _production(production_catalogue, "6", representation), "accepted M6 production nut"),
                ("m8", lambda: _production(production_catalogue, "8", representation), "accepted M8 production nut"),
                ("m10", lambda: _production(production_catalogue, "10", representation), "accepted M10 production nut"),
                ("m64", lambda: _m64(m64_catalogue, representation), "approved M64 reference nut"),
            ):
                resolved, geometry = builder()
                step = export_step(
                    geometry.solid, output / f"approved-{key}-{representation.value}.step"
                )
                _append(report, resolved, geometry.solid, representation, step, label)

            resolved, geometry = _m64(m64_catalogue, representation, legacy=True)
            step = export_step(
                geometry.solid, output / f"legacy-m64-{representation.value}.step"
            )
            _append(report, resolved, geometry.solid, representation, step,
                    "earlier undersized M64 negative reference")

            for diameter, length in (("6", "20"), ("8", "30")):
                resolved, geometry = _socket_missing_chamfers(
                    socket_catalogue, diameter, length, representation
                )
                step = export_step(
                    geometry.solid,
                    output / f"earlier-socket-m{diameter}-{representation.value}.step",
                )
                _append(report, resolved, geometry.solid, representation, step,
                        f"earlier M{diameter} socket missing all four chamfers")

    target = ROOT / "docs" / "inspection" / "approved-size-report.json"
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    failed = [row for row in report if row["status"] == "fail"]
    approved = [
        row for row in report
        if row["case"].startswith(("approved", "accepted"))
    ]
    print(json.dumps({
        "report": str(target),
        "rows": len(report),
        "approved_rows": len(approved),
        "approved_failures": sum(row["status"] == "fail" for row in approved),
        "failure_rows": len(failed),
        "failure_feature_ids": sorted({(row["case"], row["feature_id"]) for row in failed}),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
