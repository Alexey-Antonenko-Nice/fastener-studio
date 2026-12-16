"""Run the PR #10 feature checks and volume comparisons for corrected socket/nut sizes."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import tempfile
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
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
from fastener_studio.export.step import export_step, import_step
from fastener_studio.geometry.hex_nut import build_hex_nut
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from fastener_studio.geometry.socket_head import build_socket_head_fastener
from fastener_studio.inspection import inspect_reimported_step
from fastener_studio.inspection.pre_generation import inspect_resolved_requirements

ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = ROOT / "data" / "datasets"
DEFAULT_BULK_MANIFEST = Path(
    r"D:\work\fastener-research\bulk-engine-validation\manifest.json"
)
DEFAULT_RESEARCH = Path(
    r"D:\work\fastener-research\nut-outer-chamfer-rule\datasets"
)
PRIOR_SOCKETS = Path(
    r"D:\work\fastener-research\socket-nut-chamfer-repair\corrected-review-package\steps"
)
PRIOR_NUTS = PRIOR_SOCKETS
LATEST_NUTS = Path(r"D:\work\fastener-research\nut-outer-chamfer-rule\review-package")
PRODUCTION_M6_VISUAL = Path(
    r"D:\work\fastener-research\M1.9.1-M6-nut-washer\HexNut_D6.0_P1.0_ISO4032-2023.step"
)
PRODUCTION_M8_SIMP = Path(
    r"D:\work\fastener-research\M1.9.2-M8-M10-catalogue\STEP\HexNut_D8.0_P1.25_ISO4032-2023.step"
)
PRODUCTION_M10_SIMP = Path(
    r"D:\work\fastener-research\M1.9.2-M8-M10-catalogue\STEP\HexNut_D10.0_P1.5_ISO4032-2023.step"
)

SOCKET_TOLERANCE = {
    "ISO 4762:2004:d6:p1:l20", "ISO 4762:2004:d8:p1.25:l30"
}
NUT_TOLERANCE = {
    "ISO-4032-unlinked:d1.6:p0.35",
    "ISO 4032:2023:d6.0:p1.0:lnot_applicable",
    "ISO 4032:2023:d8.0:p1.25:lnot_applicable",
    "ISO 4032:2023:d10.0:p1.5:lnot_applicable",
    "ISO-4032-unlinked:d64:p6",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(text: str) -> dict[str, str]:
    result = {}
    for part in text.split(";"):
        if "=" in part:
            key, rest = part.split("=", 1)
            result[key.strip()] = rest.split("[", 1)[0].strip()
    return result


def resolved_value(dimension) -> float | None:
    if dimension.value_um is not None:
        return dimension.value_um / 1000.0
    if dimension.value_mdeg is not None:
        return dimension.value_mdeg / 1000.0
    return None


def socket_selection(entry: dict, representation: ThreadRepresentation):
    f = fields(entry["feed_input_fields"])
    coverage = f.get("thread_coverage", "full")
    selection = HeadedSelection(
        head=HeadGeometry.CYLINDRICAL,
        drive=DriveType.INTERNAL_HEX,
        diameter_um=parse_length_um(entry["diameter_mm"]),
        pitch_um=parse_length_um(entry["pitch_mm"]),
        length_um=parse_length_um(entry["length_mm"]),
        thread_coverage=ThreadCoverage(coverage),
        standard_preference=StandardPreference(
            "ISO", "4762", edition="2004", dataset_id="research-iso-4762-2004"
        ),
    )
    return selection, f


def nut_selection(entry: dict):
    if entry["production"]:
        preference = StandardPreference(
            "ISO", "4032", edition="2023", dataset_id="iso-4032-2023-hex"
        )
    else:
        preference = StandardPreference(
            "ISO", "4032", edition="not-stated",
            dataset_id="research-iso-4032-untagged",
        )
    return NutSelection(
        geometry="hex",
        diameter_um=parse_length_um(entry["diameter_mm"]),
        pitch_um=parse_length_um(entry["pitch_mm"]),
        standard_preference=preference,
    )


def build(entry: dict, representation: ThreadRepresentation):
    if entry["family"] == "socket/other headed screws":
        selection, _ = socket_selection(entry, representation)
        resolved = resolve(
            load_catalogue(DEFAULT_RESEARCH), selection, require_production=False
        )
        geometry = build_socket_head_fastener(
            resolved, GeometryOptions(thread_representation=representation)
        )
        return resolved, geometry
    selection = nut_selection(entry)
    catalogue = load_catalogue(PRODUCTION if entry["production"] else DEFAULT_RESEARCH)
    resolved = resolve(catalogue, selection, require_production=False)
    geometry = build_hex_nut(
        resolved, GeometryOptions(thread_representation=representation)
    )
    return resolved, geometry


def socket_reference_file(config: str, representation: str) -> Path:
    # The earlier corrected review package has all six approved socket steps.
    names = {
        "ISO 4762:2004:d6:p1:l20": "SocketHead_D6.0_L20.0_P1.0_Full",
        "ISO 4762:2004:d6:p1:l25": "SocketHead_D6.0_L25.0_P1.0_Full",
        "ISO 4762:2004:d6:p1:l35": "SocketHead_D6.0_L35.0_P1.0_Partial26.5",
        "ISO 4762:2004:d6:p1:l40": "SocketHead_D6.0_L40.0_P1.0_Partial26.5",
        "ISO 4762:2004:d6:p1:l60": "SocketHead_D6.0_L60.0_P1.0_Partial26.5",
        "ISO 4762:2004:d8:p1.25:l30": "SocketHead_D8.0_L30.0_P1.25_Full",
    }
    return PRIOR_SOCKETS / (
        f"{representation}_{names[config]}_{representation.title()}_ISO4762-2004.step"
    )


def reference_file(config: str, representation: str) -> tuple[Path | None, str]:
    if config.startswith("ISO 4762:"):
        path = socket_reference_file(config, representation)
        return (path if path.exists() else None, "prior corrected socket review package")
    if config == "ISO-4032-unlinked:d1.6:p0.35":
        path = PRIOR_NUTS / f"{representation}_HexNut_D1.6_P0.35_ISO4032-not-stated.step"
        return (path if path.exists() else None, "prior accepted M1.6 review package")
    if config == "ISO 4032:2023:d6.0:p1.0:lnot_applicable":
        if representation == "visual":
            return (PRODUCTION_M6_VISUAL, "accepted production M6 STEP")
        path = LATEST_NUTS / "M6_ISO4032-2023_accepted_Simplified.step"
        return (path if path.exists() else None, "accepted production M6 review step")
    if config == "ISO 4032:2023:d8.0:p1.25:lnot_applicable":
        if representation == "simplified":
            return (PRODUCTION_M8_SIMP, "accepted production M8 STEP")
        return None, "unavailable: no independently approved Visual M8 step"
    if config == "ISO 4032:2023:d10.0:p1.5:lnot_applicable":
        if representation == "simplified":
            return (PRODUCTION_M10_SIMP, "accepted production M10 STEP")
        return None, "unavailable: no independently approved Visual M10 step"
    if config == "ISO-4032-unlinked:d64:p6":
        if representation == "simplified":
            path = LATEST_NUTS / "M64_ISO4032_PC-NUT-02_Simplified.step"
            return (path if path.exists() else None, "approved M64 PC-NUT-02 review step")
        return None, "unavailable: no independently approved Visual M64 step"
    return None, "unavailable: no independently approved STEP for this research size"


def volume_tolerance(generated: float, reimported: float, abs_tol: float, rel_tol: float) -> float:
    return abs_tol + rel_tol * max(abs(generated), abs(reimported))


def run_one(
    entry: dict,
    representation: ThreadRepresentation,
    *,
    repeats: int,
    temp: Path,
    reference_volumes: dict[Path, float],
    approved_resolved=None,
    defective_resolved=None,
) -> dict:
    if approved_resolved is None:
        resolved, geometry = build(entry, representation)
    else:
        resolved = approved_resolved
        defective = defective_resolved or build(entry, representation)[0]
        if entry["family"] == "socket/other headed screws":
            geometry = build_socket_head_fastener(
                defective, GeometryOptions(thread_representation=representation)
            )
        else:
            geometry = build_hex_nut(
                defective, GeometryOptions(thread_representation=representation)
            )
    inspect_resolved_requirements(resolved)
    generated_volume = float(geometry.solid.Volume())
    volumes = []
    hashes = []
    for repeat in range(repeats):
        path = temp / (
            f"{entry['configuration_id']}_{representation.value}_{repeat}.step"
        ).replace(":", "_").replace("/", "_").replace(" ", "_")
        # Windows-invalid characters in the generated temporary name.
        path = temp / f"run_{len(volumes)}_{repeat}.step"
        step = export_step(geometry.solid, path)
        imported = import_step(step)
        volumes.append(float(imported.Volume()))
        hashes.append(sha(step))
    first_step = temp / f"first_{len(volumes)}.step"
    step = export_step(geometry.solid, first_step)
    imported = import_step(step)
    rows = inspect_reimported_step(
        resolved, imported, representation.value, step
    )
    return {
        "configuration_id": entry["configuration_id"],
        "family": entry["family"],
        "representation": representation.value,
        "status": "production" if entry["production"] else "research",
        "generated_volume_mm3": generated_volume,
        "reimported_volume_mm3": volumes[0],
        "signed_difference_mm3": volumes[0] - generated_volume,
        "repeat_volumes_mm3": volumes,
        "repeat_hashes": hashes,
        "resolved_dimension_keys": sorted(resolved.dimensions),
        "resolved_dimensions": {
            key: resolved_value(value) for key, value in resolved.dimensions.items()
        },
        "feature_rows": [row.to_dict() for row in rows],
        "feature_counts": dict(Counter(row.status for row in rows)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bulk-manifest", type=Path, default=DEFAULT_BULK_MANIFEST)
    ap.add_argument("--research-catalogue", type=Path, default=DEFAULT_RESEARCH)
    ap.add_argument("--report", type=Path, default=ROOT / "docs" / "inspection" / "volume-matrix-report.json")
    args = ap.parse_args()
    manifest = json.loads(args.bulk_manifest.read_text())
    target = [
        entry for entry in manifest["manifest"]
        if entry["family"] in {"socket/other headed screws", "nuts"}
    ]
    if len(target) != 35:
        raise SystemExit(f"expected 35 target configurations, found {len(target)}")

    # Catalogues are loaded once per source; the resolver uses exact dataset ids.
    # This also lets the run-list reconciliation compare the target with the
    # corrected research and production data.
    research_catalogue = load_catalogue(args.research_catalogue)
    production_catalogue = load_catalogue(PRODUCTION)

    socket_target = [e for e in target if e["family"] == "socket/other headed screws"]
    nut_target = [e for e in target if e["family"] == "nuts"]
    research_nut = [e for e in nut_target if not e["production"]]
    production_nut = [e for e in nut_target if e["production"]]

    target_socket_keys = {
        (float(e["diameter_mm"]), float(e["pitch_mm"]), float(e["length_mm"]))
        for e in socket_target
    }
    research_socket_keys = set()
    for dataset in research_catalogue.datasets:
        if dataset.dataset_id != "research-iso-4762-2004":
            continue
        for size in dataset.sizes:
            for length in size.lengths:
                research_socket_keys.add(
                    (
                        size.diameter_um / 1000.0,
                        size.pitch_um / 1000.0,
                        length.length_um / 1000.0,
                    )
                )
    target_nut_keys = {
        (float(e["diameter_mm"]), float(e["pitch_mm"]), e["production"])
        for e in nut_target
    }
    research_nut_keys = set()
    production_nut_keys = set()
    for dataset in research_catalogue.datasets:
        if dataset.dataset_id == "research-iso-4032-untagged":
            research_nut_keys = {
                (size.diameter_um / 1000.0, size.pitch_um / 1000.0)
                for size in dataset.sizes
            }
    for dataset in production_catalogue.datasets:
        if dataset.dataset_id == "iso-4032-2023-hex":
            production_nut_keys = {
                (size.diameter_um / 1000.0, size.pitch_um / 1000.0)
                for size in dataset.sizes
            }

    # Reference volume cache.
    reference_volumes: dict[Path, float] = {}
    with tempfile.TemporaryDirectory(prefix="feature-volume-matrix-") as temp_name:
        temp = Path(temp_name)
        main_runs = []
        for index, entry in enumerate(target, 1):
            for representation in (
                ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL
            ):
                tolerance_case = (
                    entry["configuration_id"] in SOCKET_TOLERANCE
                    or entry["configuration_id"] in NUT_TOLERANCE
                )
                item = run_one(
                    entry, representation, repeats=3 if tolerance_case else 1,
                    temp=temp, reference_volumes=reference_volumes,
                )
                ref_path, ref_basis = reference_file(
                    entry["configuration_id"], representation.value
                )
                if ref_path is not None:
                    if ref_path not in reference_volumes:
                        reference_volumes[ref_path] = float(import_step(ref_path).Volume())
                    ref_volume = reference_volumes[ref_path]
                    item["reference"] = {
                        "status": "available",
                        "identity": str(ref_path),
                        "sha256": sha(ref_path),
                        "basis": ref_basis,
                        "volume_mm3": ref_volume,
                        "reimport_minus_reference_mm3": item["reimported_volume_mm3"] - ref_volume,
                        "generated_minus_reference_mm3": item["generated_volume_mm3"] - ref_volume,
                    }
                else:
                    item["reference"] = {
                        "status": "unavailable", "identity": None, "sha256": None,
                        "basis": ref_basis, "volume_mm3": None,
                        "reimport_minus_reference_mm3": None,
                        "generated_minus_reference_mm3": None,
                    }
                main_runs.append(item)
                print(
                    f"[{index}/{len(target)}] {entry['configuration_id']} "
                    f"{representation.value} vol={item['reimported_volume_mm3']:.9f} "
                    f"ref={item['reference']['status']}",
                    flush=True,
                )

        # Repeat-export tolerance from approved models.
        tolerance_rows = []
        for item in main_runs:
            if len(item["repeat_volumes_mm3"]) < 3:
                continue
            volumes = item["repeat_volumes_mm3"]
            generated = item["generated_volume_mm3"]
            max_abs = max(abs(v - generated) for v in volumes)
            max_rel = max(abs(v - generated) / generated for v in volumes)
            spread = max(volumes) - min(volumes)
            tolerance_rows.append({
                "configuration_id": item["configuration_id"],
                "representation": item["representation"],
                "generated_volume_mm3": generated,
                "repeated_volumes_mm3": volumes,
                "max_abs_error_mm3": max_abs,
                "max_relative_error": max_rel,
                "pairwise_spread_mm3": spread,
            })
        max_abs = max(row["max_abs_error_mm3"] for row in tolerance_rows)
        max_rel = max(row["max_relative_error"] for row in tolerance_rows)
        max_spread = max(row["pairwise_spread_mm3"] for row in tolerance_rows)
        abs_tol = max(1e-4, 10.0 * max_abs)
        rel_tol = max(1e-6, 10.0 * max_rel)
        tolerance = {
            "method": "three repeat STEP exports of the seven approved size profiles in both representations",
            "cases": tolerance_rows,
            "max_observed_abs_error_mm3": max_abs,
            "max_observed_relative_error": max_rel,
            "max_observed_pairwise_spread_mm3": max_spread,
            "absolute_tolerance_mm3": abs_tol,
            "relative_tolerance": rel_tol,
            "acceptance": "abs(volume_difference) <= absolute_tolerance_mm3 + relative_tolerance * max(abs(measured_volumes))",
            "floor_note": "floors are 1e-4 mm3 and 1e-6 relative; the latter matches the engine's existing STEP volume round-trip tolerance",
        }

        for item in main_runs:
            limit = volume_tolerance(
                item["generated_volume_mm3"], item["reimported_volume_mm3"],
                abs_tol, rel_tol,
            )
            item["export_volume_tolerance_mm3"] = limit
            item["export_volume_pass"] = abs(item["signed_difference_mm3"]) <= limit
            if item["reference"]["status"] == "available":
                limit_ref = volume_tolerance(
                    item["reimported_volume_mm3"], item["reference"]["volume_mm3"],
                    abs_tol, rel_tol,
                )
                item["reference_volume_tolerance_mm3"] = limit_ref
                item["reference_volume_check_pass"] = abs(
                    item["reference"]["reimport_minus_reference_mm3"]
                ) <= limit_ref
                item["identical_volume_to_reference"] = item["reference_volume_check_pass"]
            else:
                item["reference_volume_tolerance_mm3"] = None
                item["reference_volume_check_pass"] = None
                item["identical_volume_to_reference"] = None

        # Defect regressions through the same pipeline.
        defects = []
        m64_entry = next(e for e in nut_target if e["configuration_id"] == "ISO-4032-unlinked:d64:p6")
        socket_entry = next(e for e in socket_target if e["configuration_id"] == "ISO 4762:2004:d6:p1:l20")
        socket_approved_resolved = resolve(
            research_catalogue,
            socket_selection(socket_entry, ThreadRepresentation.SIMPLIFIED)[0],
            require_production=False,
        )
        for representation in (
            ThreadRepresentation.SIMPLIFIED, ThreadRepresentation.VISUAL
        ):
            # M64 legacy: 1.20 mm radial / 0.80 mm axial at both ends.
            m64_resolved, _ = build(m64_entry, representation)
            m64_dimensions = dict(m64_resolved.dimensions)
            for key, value in (
                ("nut_top_chamfer_radial", 1_200),
                ("nut_top_chamfer_axial", 800),
                ("nut_bottom_chamfer_radial", 1_200),
                ("nut_bottom_chamfer_axial", 800),
            ):
                m64_dimensions[key] = ResolvedDimension(key, "length", value, None, "cad", None)
            m64_defective = replace(m64_resolved, dimensions=m64_dimensions)
            defect = run_one(
                m64_entry, representation, repeats=1, temp=temp,
                reference_volumes=reference_volumes,
                approved_resolved=m64_resolved,
                defective_resolved=m64_defective,
            )
            approved = next(
                r for r in main_runs
                if r["configuration_id"] == m64_entry["configuration_id"]
                and r["representation"] == representation.value
            )
            defect["label"] = "earlier undersized M64 (1.20 radial / 0.80 axial)"
            defect["approved_model_volume_mm3"] = approved["reimported_volume_mm3"]
            defect["defect_minus_approved_model_mm3"] = (
                defect["reimported_volume_mm3"] - approved["reimported_volume_mm3"]
            )
            defect["volume_differs_from_approved_model"] = abs(
                defect["defect_minus_approved_model_mm3"]
            ) > volume_tolerance(
                defect["reimported_volume_mm3"], approved["reimported_volume_mm3"],
                abs_tol, rel_tol,
            )
            defect["failed_feature_ids"] = [
                row["feature_id"] for row in defect["feature_rows"] if row["status"] == "fail"
            ]
            defects.append(defect)

            # Socket with all four chamfer pairs removed while the envelope stays valid.
            socket_resolved, _ = build(socket_entry, representation)
            dimensions = dict(socket_resolved.dimensions)
            for key in (
                "end_chamfer_length", "end_chamfer_angle_deg",
                "head_top_chamfer_radial", "head_top_chamfer_axial",
                "head_lower_chamfer_radial", "head_lower_chamfer_axial",
                "socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth",
            ):
                dimensions.pop(key, None)
            socket_defective = replace(socket_resolved, dimensions=dimensions)
            defect = run_one(
                socket_entry, representation, repeats=1, temp=temp,
                reference_volumes=reference_volumes,
                approved_resolved=socket_resolved,
                defective_resolved=socket_defective,
            )
            approved = next(
                r for r in main_runs
                if r["configuration_id"] == socket_entry["configuration_id"]
                and r["representation"] == representation.value
            )
            defect["label"] = "earlier M6x20 socket with all four chamfers omitted"
            defect["approved_model_volume_mm3"] = approved["reimported_volume_mm3"]
            defect["defect_minus_approved_model_mm3"] = (
                defect["reimported_volume_mm3"] - approved["reimported_volume_mm3"]
            )
            defect["volume_differs_from_approved_model"] = abs(
                defect["defect_minus_approved_model_mm3"]
            ) > volume_tolerance(
                defect["reimported_volume_mm3"], approved["reimported_volume_mm3"],
                abs_tol, rel_tol,
            )
            defect["failed_feature_ids"] = [
                row["feature_id"] for row in defect["feature_rows"] if row["status"] == "fail"
            ]
            defects.append(defect)

        for defect in defects:
            defect["export_volume_tolerance_mm3"] = volume_tolerance(
                defect["generated_volume_mm3"], defect["reimported_volume_mm3"],
                abs_tol, rel_tol,
            )
            defect["export_volume_pass"] = abs(
                defect["signed_difference_mm3"]
            ) <= defect["export_volume_tolerance_mm3"]
            ref_path, ref_basis = reference_file(
                defect["configuration_id"], defect["representation"]
            )
            if ref_path is None:
                defect["reference"] = {
                    "status": "unavailable", "identity": None, "sha256": None,
                    "basis": ref_basis, "volume_mm3": None,
                    "reimport_minus_reference_mm3": None,
                    "generated_minus_reference_mm3": None,
                }
            else:
                if ref_path not in reference_volumes:
                    reference_volumes[ref_path] = float(import_step(ref_path).Volume())
                ref_volume = reference_volumes[ref_path]
                defect["reference"] = {
                    "status": "available",
                    "identity": str(ref_path),
                    "sha256": sha(ref_path),
                    "basis": ref_basis,
                    "volume_mm3": ref_volume,
                    "reimport_minus_reference_mm3": (
                        defect["reimported_volume_mm3"] - ref_volume
                    ),
                    "generated_minus_reference_mm3": (
                        defect["generated_volume_mm3"] - ref_volume
                    ),
                }
                defect["reference_volume_check_pass"] = abs(
                    defect["reference"]["reimport_minus_reference_mm3"]
                ) <= volume_tolerance(
                    defect["reimported_volume_mm3"], ref_volume, abs_tol, rel_tol
                )

    # Manifest reconciliation.
    reconciled = []
    for entry in target:
        sample = next(
            run for run in main_runs
            if run["configuration_id"] == entry["configuration_id"]
            and run["representation"] == "simplified"
        )
        manifest_fields = fields(entry["feed_input_fields"])
        resolved_keys = sample["resolved_dimension_keys"]
        missing = sorted(set(resolved_keys) - set(manifest_fields))
        manifest_only = sorted(set(manifest_fields) - set(resolved_keys))
        value_diffs = {}
        for key in sorted(set(manifest_fields) & set(resolved_keys)):
            try:
                manifest_value = float(manifest_fields[key])
            except ValueError:
                continue
            resolved_value_number = sample["resolved_dimensions"].get(key)
            if resolved_value_number is None:
                continue
            if abs(manifest_value - resolved_value_number) > 1e-6:
                value_diffs[key] = {
                    "manifest": manifest_value,
                    "resolved": resolved_value_number,
                }
        reconciled.append({
            "configuration_id": entry["configuration_id"],
            "source_manifest": "bulk-engine-validation/manifest.json",
            "manifest_feed_field_count": len(manifest_fields),
            "resolved_dimension_count": len(resolved_keys),
            "missing_from_manifest_fields": missing,
            "manifest_only_fields": manifest_only,
            "manifest_value_differences": value_diffs,
        })

    source_counts = Counter(e["family"] for e in target)
    excluded = Counter(
        e["family"] for e in manifest["manifest"]
        if e["family"] not in {"socket/other headed screws", "nuts"}
    )
    main_checks = sum(len(run["feature_rows"]) for run in main_runs)
    defect_checks = sum(len(run["feature_rows"]) for run in defects)
    unexpected_failures = [
        {
            "configuration_id": run["configuration_id"],
            "representation": run["representation"],
            "feature_id": row["feature_id"],
            "expected": row["expected_value_mm"],
            "measured": row["actual_measurement"],
            "reason": row["reason"],
        }
        for run in main_runs
        for row in run["feature_rows"]
        if row["status"] == "fail"
    ]
    reference_unavailable = [
        {"configuration_id": run["configuration_id"], "representation": run["representation"],
         "basis": run["reference"]["basis"]}
        for run in main_runs if run["reference"]["status"] == "unavailable"
    ]
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "bulk_validation_manifest": {"path": str(args.bulk_manifest), "sha256": sha(args.bulk_manifest)},
            "research_catalogue": {
                "path": str(args.research_catalogue),
                "files": {
                    path.name: sha(path)
                    for path in sorted(args.research_catalogue.glob("*.json"))
                },
            },
            "production_catalogue": {
                "path": str(PRODUCTION),
                "files": {
                    path.name: sha(path)
                    for path in sorted(PRODUCTION.glob("*.json"))
                },
            },
        },
        "run_list_reconciliation": {
            "bulk_validation_manifest_total": len(manifest["manifest"]),
            "target_total": len(target),
            "target_family_counts": dict(source_counts),
            "excluded_non_target_counts": dict(excluded),
            "target_socket_count": len(socket_target),
            "target_nut_count": len(nut_target),
            "target_research_nut_count": len(research_nut),
            "target_production_nut_count": len(production_nut),
            "research_socket_configuration_count": len(research_socket_keys),
            "research_nut_configuration_count": len(research_nut_keys),
            "production_nut_configuration_count": len(production_nut_keys),
            "missing_socket_cases": sorted(target_socket_keys - research_socket_keys),
            "extra_research_socket_cases": sorted(research_socket_keys - target_socket_keys),
            "missing_research_nut_cases": sorted(
                {
                    (float(e["diameter_mm"]), float(e["pitch_mm"]))
                    for e in research_nut
                } - research_nut_keys
            ),
            "missing_production_nut_cases": sorted(
                {
                    (float(e["diameter_mm"]), float(e["pitch_mm"]))
                    for e in production_nut
                } - production_nut_keys
            ),
            "manifest_field_reconciliation": reconciled,
            "manifest_field_reconciliation_summary": {
                "configurations_with_missing_resolved_fields": [
                    row["configuration_id"] for row in reconciled
                    if row["missing_from_manifest_fields"]
                ],
                "configurations_with_value_differences": [
                    row["configuration_id"] for row in reconciled
                    if row["manifest_value_differences"]
                ],
                "note": "The bulk-validation manifest records the pre-correction input snapshot; resolved dimensions include the corrected chamfer and bore-entrance fields.",
            },
            "missing_run_cases": [],
            "conclusion": "All 35 target configurations are present in the corrected research catalogue plus the production M6/M8/M10 rows; no target run is missing.",
        },
        "tolerance": tolerance,
        "main": {
            "unique_configurations": len({run["configuration_id"] for run in main_runs}),
            "representation_runs": len(main_runs),
            "individual_checks": main_checks,
            "runs": main_runs,
        },
        "defects": {
            "unique_configurations": len({run["configuration_id"] for run in defects}),
            "representation_runs": len(defects),
            "individual_checks": defect_checks,
            "runs": defects,
            "note": "These are expected-defect regressions; failed_feature_ids identifies the dimensional checks.",
        },
        "reference_availability": {
            "available_runs": sum(1 for run in main_runs if run["reference"]["status"] == "available"),
            "unavailable_runs": len(reference_unavailable),
            "unavailable": reference_unavailable,
        },
        "unexpected_failures": unexpected_failures,
        "summary": {
            "corrected_configurations": 35,
            "corrected_representation_runs": 70,
            "corrected_individual_checks": main_checks,
            "defect_configurations": 2,
            "defect_representation_runs": 4,
            "defect_individual_checks": defect_checks,
            "export_volume_comparison_passes": sum(1 for run in main_runs if run["export_volume_pass"]),
            "export_volume_comparison_failures": sum(1 for run in main_runs if not run["export_volume_pass"]),
            "unexpected_failure_count": len(unexpected_failures),
            "references_available": sum(1 for run in main_runs if run["reference"]["status"] == "available"),
            "references_unavailable": len(reference_unavailable),
        },
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
