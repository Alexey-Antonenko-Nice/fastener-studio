"""Build the repository feature-checklist registry and 57-variant coverage table."""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "inspection"
OUT.mkdir(parents=True, exist_ok=True)

MODULES = [
    {"module_id": "body", "features": ["solid", "bounding_box", "bearing_face_to_tip", "positive_volume"]},
    {"module_id": "head", "features": ["head_diameter", "head_height", "upper_external_chamfer", "lower_external_chamfer"]},
    {"module_id": "drive", "features": ["socket_af", "socket_depth", "socket_entrance"]},
    {"module_id": "point", "features": ["point_geometry", "point_length"]},
    {"module_id": "flange", "features": ["flange_diameter", "flange_thickness", "flange_upper_angle"]},
    {"module_id": "thread", "features": ["thread_coverage", "thread_transition"]},
    {"module_id": "nut", "features": ["width_across_flats", "nut_height", "bore_diameter", "bore_entrances", "external_chamfers"]},
]

FEATURES = [
    {
        "feature_id": "socket.thread_tip",
        "location": "distal threaded tip",
        "applicability": "required for reviewed cylindrical/internal-hex ISO 4762 profiles",
        "dimension_fields": ["end_chamfer_length", "end_chamfer_angle_deg"],
        "basis": "approved project CAD choice PC-SOCKET-01",
        "unit": "mm",
        "datum": "distal tip; Z=-nominal length",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "socket.head_top",
        "location": "upper outer head rim",
        "applicability": "required for reviewed cylindrical/internal-hex ISO 4762 profiles",
        "dimension_fields": ["head_top_chamfer_radial", "head_top_chamfer_axial"],
        "basis": "approved project CAD choice PC-SOCKET-01",
        "unit": "mm",
        "datum": "upper head face Z=head_height",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "socket.head_lower",
        "location": "lower bearing-face rim",
        "applicability": "required for reviewed cylindrical/internal-hex ISO 4762 profiles",
        "dimension_fields": ["head_lower_chamfer_radial", "head_lower_chamfer_axial"],
        "basis": "approved project CAD choice PC-SOCKET-01",
        "unit": "mm",
        "datum": "lower bearing face Z=0",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "socket.entrance",
        "location": "hex-socket top entrance",
        "applicability": "required for reviewed cylindrical/internal-hex ISO 4762 profiles",
        "dimension_fields": ["socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth"],
        "basis": "approved project CAD choice PC-SOCKET-01",
        "unit": "mm",
        "datum": "top entrance plane Z=head_height",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "socket.thread_transition",
        "location": "selected partial-thread start from bearing-face datum Z=0",
        "applicability": "M6x35, M6x40 and M6x60 ISO 4762 partial-thread controls",
        "dimension_fields": ["length", "threaded_length"],
        "basis": "portable control fixture; length minus resolved threaded extent",
        "expected_values_by_configuration_mm": {
            "M6x35": 8.5,
            "M6x40": 13.5,
            "M6x60": 33.5,
        },
        "visual_landmark": "root-cylinder centre of the visual groove nearest the bearing face",
        "visual_landmark_offset_from_selected_start_mm": 1.1375,
        "simplified_status": "unobservable when shank and thread diameters are equal",
        "unit": "mm",
        "datum": "bearing face Z=0",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "socket.threaded_extent",
        "location": "resolved partial-thread extent from distal tip",
        "applicability": "M6x35, M6x40 and M6x60 ISO 4762 partial-thread controls",
        "dimension_fields": ["threaded_length"],
        "basis": "portable control fixture; resolved ThreadSpec",
        "expected_value_mm": 26.5,
        "visual_landmark": "bearing-adjacent visual groove centre, offset-corrected selected start",
        "simplified_status": "resolver evidence only; physical extent unobservable when diameters are equal",
        "unit": "mm",
        "datum": "distal tip to selected thread start",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "nut.external_top",
        "location": "upper external hex chamfer",
        "applicability": "required for reviewed normal hex nuts",
        "dimension_fields": ["nut_top_chamfer_radial", "nut_top_chamfer_axial"],
        "basis": "approved project CAD rule PC-NUT-01",
        "unit": "mm",
        "datum": "section through opposite hex corners; Z=height-axial/2",
        "tolerance_mm": 0.02,
        "profile_override": {
            "when": "normal ISO 4032 M64x6 nut with 95 mm across flats",
            "basis": "Alexey SolidWorks approval",
            "expected_radial_mm": 6.60,
            "expected_axial_mm": 2.73,
        },
        "executable": True,
    },
    {
        "feature_id": "nut.external_bottom",
        "location": "lower external hex chamfer",
        "applicability": "required for reviewed normal hex nuts",
        "dimension_fields": ["nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial"],
        "basis": "approved project CAD rule PC-NUT-01",
        "unit": "mm",
        "datum": "section through opposite hex corners; Z=axial/2",
        "tolerance_mm": 0.02,
        "profile_override": {
            "when": "normal ISO 4032 M64x6 nut with 95 mm across flats",
            "basis": "Alexey SolidWorks approval",
            "expected_radial_mm": 6.60,
            "expected_axial_mm": 2.73,
        },
        "executable": True,
    },
    {
        "feature_id": "nut.bore_upper",
        "location": "upper bore entrance",
        "applicability": "required for reviewed normal hex nuts",
        "dimension_fields": ["bore_upper_entrance_diameter", "bore_upper_entrance_depth"],
        "basis": "approved project CAD rule PC-NUT-01",
        "unit": "mm",
        "datum": "upper end face Z=height",
        "tolerance_mm": 0.02,
        "executable": True,
    },
    {
        "feature_id": "nut.bore_lower",
        "location": "lower bore entrance",
        "applicability": "required for reviewed normal hex nuts",
        "dimension_fields": ["bore_lower_entrance_diameter", "bore_lower_entrance_depth"],
        "basis": "approved project CAD rule PC-NUT-01",
        "unit": "mm",
        "datum": "lower end face Z=0",
        "tolerance_mm": 0.02,
        "executable": True,
    },
]

payload = {
    "schema_version": "1.0",
    "modules": MODULES,
    "features": FEATURES,
}
inventory_path = OUT / "variant-inventory.csv"
with inventory_path.open("r", encoding="utf-8-sig", newline="") as stream:
    inventory = list(csv.DictReader(stream))

if not inventory or any(not row.get("form_id") for row in inventory):
    raise ValueError(f"{inventory_path} must contain a form_id for every inventory row.")

socket_profile_id = "head:cylindrical:internal_hex"
normal_nut_profile_id = "nut:hex"
rows = []
variants = []
for item in inventory:
    category = item["category"]
    form_id = item["form_id"]
    if category == "headed_fastener":
        modules = ["body", "head", "drive", "thread"]
        if "flanged" in (item.get("head") or "") or "flanged" in form_id:
            modules.append("flange")
    elif category == "set_screw":
        modules = ["body", "point", "drive", "thread"]
    elif category == "nut":
        modules = ["body", "nut", "thread"]
        if item.get("geometry") == "flanged":
            modules.append("flange")
    elif category == "washer":
        modules = ["body"]
    else:
        raise ValueError(f"Unknown category {category!r} in {form_id!r}.")

    profile_id = (
        "iso4762_socket_head_screw"
        if form_id == socket_profile_id
        else "normal_hex_nut"
        if form_id == normal_nut_profile_id
        else None
    )
    row = {
        "variant_id": form_id,
        "category": category,
        "family": item["family"],
        "checklist_modules": ";".join(modules),
        "checklist_documented": "yes",
        "executable_step_inspection": "yes" if profile_id else "no",
        "inspection_profile_id": profile_id or "",
        "generator_supported": item["generator_supported"],
        "schema_classified": item["schema_classified"],
        "form_qualifier": item["qualifier"],
        "remaining_gap": item["remaining_gap"],
    }
    rows.append(row)
    variants.append({
        "variant_id": form_id,
        "checklist_modules": modules,
        "checklist_status": "documented",
        "step_inspection_status": (
            "executable_for_reviewed_profile" if profile_id else "not_implemented"
        ),
        "inspection_profile_id": profile_id,
    })

payload["inventory_source"] = {
    "file": "variant-inventory.csv",
    "identifier_field": "form_id",
}
payload["variants"] = variants
(OUT / "checklists.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

fieldnames = list(rows[0])
with (OUT / "variant-coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

from sys import path as sys_path

sys_path.insert(0, str(ROOT / "src"))
from fastener_studio.inspection.checklists import validate_variant_coverage

audit = validate_variant_coverage(ROOT)
(OUT / "variant-coverage-audit.json").write_text(
    json.dumps(audit, indent=2) + "\n",
    encoding="utf-8",
)
if not audit["ok"]:
    raise ValueError(f"Variant inventory reconciliation failed: {audit}")

print(
    f"Wrote {len(rows)} exact form IDs; "
    f"{audit['documented_variant_count']} documented, "
    f"{audit['executable_step_inspection_count']} with executable STEP inspections."
)
