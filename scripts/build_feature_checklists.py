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
(OUT / "checklists.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

catalogue = json.loads((ROOT / "data" / "catalogue" / "candidate_standards.json").read_text(encoding="utf-8"))
inventory = []
for family in catalogue["families"]:
    for item in family["candidates"]:
        inventory.append({
            "system": item["system"],
            "number": item["number"],
            "edition": item.get("edition"),
            "category": family["category"],
            "name": family["name"],
            "designation": f'{item["system"]} {item["number"]}',
            "basis": "candidate inventory",
        })

for family in catalogue["families"]:
    for item in family["iso_counterparts"]:
        inventory.append({
            "system": item["system"],
            "number": item["number"],
            "edition": None,
            "category": family["category"],
            "name": family["name"],
            "designation": f'{item["system"]} {item["number"]}',
            "basis": "candidate ISO/DIN counterpart",
        })

# The 57-ID inventory is the 45 candidate identities plus the first 12
# counterpart identities. The remaining counterparts stay planning records.
inventory = inventory[:57]

rows = []
for index, item in enumerate(inventory, start=1):
    category = item["category"]
    if category == "headed_fastener":
        modules = "body;head;drive;flange;thread" if "socket" in item["name"].lower() else "body;head;drive;flange;thread"
    elif category == "set_screw":
        modules = "body;point;drive;thread"
    elif category == "nut":
        modules = "body;nut;flange;thread"
    else:
        modules = "body"
    rows.append({
        "variant_id": f"V{index:03d}",
        "category": category,
        "family": item["name"],
        "designation": item["designation"],
        "edition": item["edition"] or "unresolved",
        "applicable_checklist_modules": modules,
        "checklist_modules": modules,
        "applicability": "unresolved" if item["edition"] is None else "candidate",
        "dimensional_status": "unresolved",
        "basis": item["basis"],
    })

fieldnames = list(rows[0])
with (OUT / "variant-coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

print(f"Wrote {len(rows)} unique variant IDs to {OUT}")
