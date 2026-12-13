r"""Generate static configurator illustrations from accepted CAD geometry.

This is a manual asset-generation tool. It is not imported by the Flask app or
worker at runtime. Images are original renders of the project's CAD models;
no external catalogue imagery is used.

Usage:
    .\.venv\Scripts\python.exe tools\render_frontend_assets.py
    .\.venv\Scripts\python.exe tools\render_frontend_assets.py --production-families
"""

from __future__ import annotations

import math
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import vtk
from PIL import Image, ImageChops
from cadquery.occ_impl.exporters.svg import getSVG

from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import (
    ComponentCategory,
    DriveType,
    HeadedSelection,
    HeadGeometry,
    NutGeometry,
    NutSelection,
    PointGeometry,
    SetScrewSelection,
    ThreadCoverage,
    WasherGeometry,
    WasherSelection,
)
from fastener_studio.domain.policy import GenerationPolicy
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.geometry.generation import generate_fastener
from fastener_studio.geometry.options import GeometryOptions, ThreadRepresentation
from support.domain_fixtures import FIXTURE_DIR

OUT = ROOT / "frontend" / "assets" / "fasteners"
MM = parse_length_um


def _resolve_headed(catalogue, standard, head, drive, length="20"):
    return resolve(
        catalogue,
        HeadedSelection(
            head=head,
            drive=drive,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM(length),
            thread_coverage=ThreadCoverage("full"),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )


def _resolve_set(catalogue, point, drive, length="12"):
    standard = "9080" if drive is DriveType.INTERNAL_HEX else "9081"
    return resolve(
        catalogue,
        SetScrewSelection(
            point=point,
            drive=drive,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            length_um=MM(length),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )


def _resolve_nut(catalogue, nut_geometry, standard="9076", pitch="1"):
    return resolve(
        catalogue,
        NutSelection(
            geometry=nut_geometry,
            diameter_um=MM("6"),
            pitch_um=MM(pitch),
            standard_preference=StandardPreference("SYNTH", standard),
        ),
    )


def _resolve_washer(catalogue, washer_geometry):
    return resolve(
        catalogue,
        WasherSelection(
            geometry=washer_geometry,
            diameter_um=MM("6"),
            form="A",
            standard_preference=StandardPreference("SYNTH", "9075"),
        ),
    )


def _polydata(shape):
    vertices, triangles = shape.tessellate(0.025, 0.12)
    points = vtk.vtkPoints()
    for point in vertices:
        points.InsertNextPoint(point.x, point.y, point.z)
    cells = vtk.vtkCellArray()
    for tri in triangles:
        cells.InsertNextCell(3)
        for index in tri:
            cells.InsertCellPoint(index)
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.ComputePointNormalsOn()
    normals.SetFeatureAngle(28)
    normals.Update()
    return normals.GetOutput()


def _render(
    shape,
    path: Path,
    size=(560, 380),
    camera=(1.15, -1.35, 0.85),
    top=False,
    point_view=False,
):
    data = _polydata(shape)
    bounds = shape.BoundingBox()
    center = vtk.vtkVector3d(
        (bounds.xmin + bounds.xmax) / 2,
        (bounds.ymin + bounds.ymax) / 2,
        (bounds.zmin + bounds.zmax) / 2,
    )
    diagonal = max(
        bounds.xmax - bounds.xmin,
        bounds.ymax - bounds.ymin,
        bounds.zmax - bounds.zmin,
        1.0,
    )

    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(data)
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    prop = actor.GetProperty()
    prop.SetColor(0.53, 0.60, 0.65)
    prop.SetAmbient(0.30)
    prop.SetDiffuse(0.72)
    prop.SetSpecular(0.42)
    prop.SetSpecularPower(30)
    prop.SetInterpolationToPhong()

    edges = vtk.vtkFeatureEdges()
    edges.SetInputData(data)
    edges.SetFeatureAngle(32)
    edges.FeatureEdgesOn()
    edges.BoundaryEdgesOn()
    edges.NonManifoldEdgesOff()
    edges.ManifoldEdgesOff()
    edge_mapper = vtk.vtkPolyDataMapper()
    edge_mapper.SetInputConnection(edges.GetOutputPort())
    edge_mapper.ScalarVisibilityOff()
    edge_actor = vtk.vtkActor()
    edge_actor.SetMapper(edge_mapper)
    edge_actor.GetProperty().SetColor(0.16, 0.22, 0.26)
    edge_actor.GetProperty().SetLineWidth(1.0)

    renderer = vtk.vtkRenderer()
    renderer.SetBackground(0.965, 0.975, 0.98)
    renderer.AddActor(actor)
    renderer.AddActor(edge_actor)
    renderer.SetLightFollowCamera(1)

    light = vtk.vtkLight()
    light.SetLightTypeToSceneLight()
    light.SetPosition(1.0, -0.6, 1.6)
    light.SetFocalPoint(0, 0, 0)
    light.SetIntensity(0.75)
    renderer.AddLight(light)
    if point_view:
        fill = vtk.vtkLight()
        fill.SetLightTypeToSceneLight()
        fill.SetPosition(-1.0, 1.2, -1.4)
        fill.SetFocalPoint(0, 0, 0)
        fill.SetIntensity(0.85)
        renderer.AddLight(fill)

    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.AddRenderer(renderer)
    window.SetSize(*size)
    window.SetMultiSamples(0)

    camera_obj = renderer.GetActiveCamera()
    if top:
        camera_obj.SetPosition(center[0], center[1], bounds.zmax + diagonal * 1.2)
        camera_obj.SetViewUp(0, 1, 0)
        camera_obj.SetFocalPoint(center[0], center[1], bounds.zmax)
        camera_obj.ParallelProjectionOn()
        camera_obj.SetParallelScale(max(bounds.xmax - bounds.xmin, bounds.ymax - bounds.ymin, 1.0) * 0.68)
    elif point_view:
        camera_obj.SetPosition(
            center[0] + diagonal * camera[0],
            center[1] + diagonal * camera[1],
            bounds.zmin - diagonal * 0.18,
        )
        camera_obj.SetViewUp(0, 0, 1)
        camera_obj.SetFocalPoint(
            center[0],
            center[1],
            bounds.zmin + (bounds.zmax - bounds.zmin) * 0.30,
        )
        camera_obj.ParallelProjectionOn()
        camera_obj.SetParallelScale(max(bounds.xmax - bounds.xmin, bounds.ymax - bounds.ymin, 1.0) * 1.15)
    else:
        camera_obj.SetPosition(
            center[0] + diagonal * camera[0],
            center[1] + diagonal * camera[1],
            center[2] + diagonal * camera[2],
        )
        camera_obj.SetViewUp(0, 0, 1)
        camera_obj.SetFocalPoint(*center)
        camera_obj.ParallelProjectionOn()
        camera_obj.SetParallelScale(diagonal * 0.66)
    window.Render()

    capture = vtk.vtkWindowToImageFilter()
    capture.SetInput(window)
    capture.SetInputBufferTypeToRGB()
    capture.ReadFrontBufferOff()
    capture.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(path))
    writer.SetInputConnection(capture.GetOutputPort())
    writer.Write()


def _normalise_svg(path: Path, width: int, height: int) -> None:
    """Crop HLR output to its ink bounds using a headless browser screenshot."""

    chrome_candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    ]
    browser = next((item for item in chrome_candidates if item.is_file()), None)
    if browser is None:
        return
    raw = path.read_text(encoding="utf-8")
    match = re.search(r"<svg[^>]*>", raw, re.S)
    if not match:
        return
    body = raw[match.end():].rsplit("</svg>", 1)[0]
    offset = 600
    canvas = 1200
    wrapped = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas}" height="{canvas}">'
        f'<g transform="translate({offset},{offset})">{body}</g></svg>'
    )
    raw_path = path.with_suffix(".raw.svg")
    raw_path.write_text(wrapped, encoding="utf-8")
    screenshot = path.with_suffix(".bbox.png")
    try:
        subprocess.run(
            [
                str(browser), "--headless", "--disable-gpu", "--hide-scrollbars",
                f"--screenshot={screenshot}", f"--window-size={canvas},{canvas}",
                f"file:///{raw_path.as_posix()}",
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        image = Image.open(screenshot).convert("RGB")
        diff = ImageChops.difference(image, Image.new("RGB", image.size, (255, 255, 255)))
        bbox = diff.getbbox()
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            size = max(x1 - x0, y1 - y0) + 20
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            vx, vy = cx - size / 2, cy - size / 2
            final = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="{vx:.2f} {vy:.2f} {size:.2f} {size:.2f}" '
                f'preserveAspectRatio="xMidYMid meet">'
                f'<g transform="translate({offset},{offset})">{body}</g></svg>'
            )
            path.write_text(final, encoding="utf-8")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    finally:
        raw_path.unlink(missing_ok=True)
        screenshot.unlink(missing_ok=True)


def _svg(shape, path: Path, *, width=240, height=240, projection=(0, 0, 1), stroke=1.4):
    svg = getSVG(
        shape,
        {
            "width": width,
            "height": height,
            "marginLeft": 0,
            "marginTop": 0,
            "projectionDir": projection,
            "showAxes": False,
            "showHidden": False,
            "strokeWidth": 0.08,
            "strokeColor": (30, 40, 45),
        },
    )
    match = re.search(r"scale\(([-+0-9.eE]+),\s*([-+0-9.eE]+)\)", svg)
    if match:
        scale = max(abs(float(match.group(1))), abs(float(match.group(2))))
        if scale > 0:
            svg = re.sub(
                r'stroke-width="[^"]+"',
                f'stroke-width="{stroke / scale:.5f}"',
                svg,
                count=1,
            )
    path.write_text(svg, encoding="utf-8")
    _normalise_svg(path, width, height)


def _point_section(shape, lower_mm=2.8):
    """Return a half-section of the point end for an engineering line view."""

    bounds = shape.BoundingBox()
    height = min(lower_mm, bounds.zmax - bounds.zmin)
    z0 = bounds.zmin - 0.01
    # A thin axial slice exposes the internal cup cavity while preserving the
    # accepted solid's contours. This is an illustration slice, not a new model.
    slab = __import__("cadquery").Solid.makeBox(0.16, 20, height + 0.02).translate(
        (-0.08, -10, z0)
    )
    return shape.intersect(slab)


def _visible_paths(shape, projection, size=(600, 600)):
    svg = getSVG(
        shape,
        {
            "width": size[0],
            "height": size[1],
            "marginLeft": 0,
            "marginTop": 0,
            "projectionDir": projection,
            "showAxes": False,
            "showHidden": False,
            "strokeWidth": 0.1,
            "strokeColor": (30, 40, 45),
        },
    )
    paths = re.findall(r"<path\b[^>]*\bd=\"([^\"]+)\"[^>]*/?>", svg)
    return paths


def _path_bbox(paths):
    xs: list[float] = []
    ys: list[float] = []
    for path in paths:
        numbers = [float(value) for value in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", path)]
        xs.extend(numbers[0::2])
        ys.extend(numbers[1::2])
    if not xs or not ys:
        raise ValueError("No projected paths found for illustration")
    return min(xs), min(ys), max(xs), max(ys)


def _write_common_svg(items, path_for, *, projection, size, margin=10, scale_group, source, dataset_revision, variant, dimensions, representation, sectioning="none", flip_vertical=True):
    """Write a shared-scale group of HLR line projections.

    Each target is centered in the same fixed canvas, but the same physical
    scale is used across the whole group, so thin nuts and normal washers are
    not enlarged to fill their tiles.
    """

    groups = []
    for item in items:
        _, target = item
        paths = _visible_paths(target, projection)
        groups.append((paths, _path_bbox(paths)))
    max_width = max(box[2] - box[0] for _, box in groups)
    max_height = max(box[3] - box[1] for _, box in groups)
    width, height = size
    scale = min((width - 2 * margin) / max_width, (height - 2 * margin) / max_height)
    for item, (paths, box) in zip(items, groups):
        if not paths:
            raise ValueError("HLR produced no visible paths")
        cx = (box[0] + box[2]) / 2
        cy = (box[1] + box[3]) / 2
        body = "".join(
            f'<path d="{path}" fill="none" stroke="#1e282d" stroke-width="{1.15 / scale:.5f}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
            for path in paths
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet">'
            f'<g transform="translate({width / 2:.3f},{height / 2:.3f}) scale({scale:.6f},{(-scale if flip_vertical else scale):.6f}) '
            f'translate({-cx:.6f},{-cy:.6f})">{body}</g></svg>'
        )
        path_for(item).write_text(svg, encoding="utf-8")


def _generate(catalogue, resolved, path, **kwargs):
    result = generate_fastener(
        resolved,
        GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),
        GenerationPolicy.DEVELOPMENT,
    )
    _render(result.solid, path, **kwargs)


def render_production_families() -> int:
    catalogue = load_catalogue(ROOT / "data" / "datasets", production=True)
    selections = (
        ("hex-bolt.png", HeadedSelection(
            head=HeadGeometry.HEX, drive=DriveType.EXTERNAL_HEX,
            diameter_um=MM("6"), pitch_um=MM("1"), length_um=MM("20"),
            thread_coverage=ThreadCoverage.FULL,
            standard_preference=StandardPreference("ISO", "4017", edition="2014"),
        ), ThreadRepresentation.VISUAL),
        ("hex-nut.png", NutSelection(
            geometry=NutGeometry.HEX, diameter_um=MM("6"), pitch_um=MM("1"),
            standard_preference=StandardPreference("ISO", "4032", edition="2023"),
        ), ThreadRepresentation.VISUAL),
        ("washer.png", WasherSelection(
            geometry=WasherGeometry.FLAT, diameter_um=MM("6"),
            standard_preference=StandardPreference("ISO", "7089", edition="2000"),
        ), ThreadRepresentation.SIMPLIFIED),
    )
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["note"] = "Original illustrations derived from production or synthetic CAD models; not normative drawings. Family assets are shaded rasters; parameter selectors are HLR line projections."
    for filename, selection, representation in selections:
        resolved = resolve(catalogue, selection, require_production=True)
        result = generate_fastener(
            resolved, GeometryOptions(thread_representation=representation), GenerationPolicy.PRODUCTION
        )
        _render(result.solid, OUT / filename, camera=(1.15, -1.35, 0.85))
        entry = manifest["assets"][filename]
        entry["source_dataset"] = resolved.standard.dataset_id
        entry["dataset_revision"] = resolved.standard.dataset_revision
        entry["source_variant"] = resolved.variant.to_dict()
        entry["nominal_dimensions_mm"] = {"diameter_mm": 6}
        if filename == "hex-bolt.png":
            entry["nominal_dimensions_mm"]["length_mm"] = 20
        entry["thread_representation"] = result.actual_representation
        entry["projection_direction"] = [1.15, -1.35, 0.85]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    catalogue = load_catalogue(FIXTURE_DIR)

    families = {
        "hex-bolt.png": _resolve_headed(catalogue, "9060", HeadGeometry.HEX, DriveType.EXTERNAL_HEX),
        "socket-cap.png": _resolve_headed(catalogue, "9070", HeadGeometry.CYLINDRICAL, DriveType.INTERNAL_HEX),
        "countersunk.png": _resolve_headed(catalogue, "9077", HeadGeometry.COUNTERSUNK, DriveType.PHILLIPS),
        "set-screw.png": _resolve_set(catalogue, PointGeometry.CUP, DriveType.INTERNAL_HEX),
        "hex-nut.png": _resolve_nut(catalogue, NutGeometry.HEX),
        "washer.png": _resolve_washer(catalogue, WasherGeometry.FLAT),
    }
    # Keep the accepted shaded family illustrations; only fill missing assets.
    for name, resolved in families.items():
        if not (OUT / name).exists():
            _generate(catalogue, resolved, OUT / name)

    def solid_for(resolved, representation=ThreadRepresentation.VISUAL):
        return generate_fastener(
            resolved,
            GeometryOptions(thread_representation=representation),
            GenerationPolicy.DEVELOPMENT,
        ).solid

    # Two bolt head forms: standard and flanged, same M6 x 20 simplified thread.
    bolt_forms = (
        (HeadGeometry.HEX, "head-bolt-standard.svg", "9060"),
        (HeadGeometry.FLANGED_HEX, "head-bolt-flanged.svg", "9090"),
    )
    bolt_form_resolved = [
        _resolve_headed(catalogue, standard, head, DriveType.EXTERNAL_HEX)
        for head, _, standard in bolt_forms
    ]
    bolt_form_solids = [solid_for(r, ThreadRepresentation.SIMPLIFIED) for r in bolt_form_resolved]
    _write_common_svg(
        list(zip(bolt_forms, bolt_form_solids)),
        lambda item: OUT / item[0][1],
        projection=(1.2, -1.4, 1.0),
        size=(300, 240),
        scale_group="hex-bolt-head-forms",
        source="SYNTH 9060/9090",
        dataset_revision=bolt_form_resolved[0].standard.dataset_revision,
        variant="standard/flanged external hex",
        dimensions={"diameter_mm": 6, "length_mm": 20},
        representation="simplified",
        flip_vertical=False,
    )

    # Three socket head forms: M6 x 20 simplified, common head-up scale.
    socket_forms = (
        (HeadGeometry.CYLINDRICAL, "head-socket-cylindrical.svg", "9070"),
        (HeadGeometry.BUTTON, "head-socket-button.svg", "9095"),
        (HeadGeometry.FLANGED_BUTTON, "head-socket-flanged-button.svg", "9096"),
    )
    socket_form_resolved = [
        _resolve_headed(catalogue, standard, head, DriveType.INTERNAL_HEX)
        for head, _, standard in socket_forms
    ]
    socket_form_solids = [solid_for(r, ThreadRepresentation.SIMPLIFIED) for r in socket_form_resolved]
    _write_common_svg(
        list(zip(socket_forms, socket_form_solids)),
        lambda item: OUT / item[0][1],
        projection=(1.2, -1.4, 1.0),
        size=(300, 240),
        scale_group="hex-socket-head-forms",
        source="SYNTH 9070/9095/9096",
        dataset_revision=socket_form_resolved[0].standard.dataset_revision,
        variant="cylindrical/button/flanged button",
        dimensions={"diameter_mm": 6, "length_mm": 20},
        representation="simplified",
        flip_vertical=False,
    )

    # Five countersunk drives: common top-view frame and physical scale.
    counter_drives = (
        DriveType.SLOTTED,
        DriveType.PHILLIPS,
        DriveType.POZIDRIV,
        DriveType.INTERNAL_HEX,
        DriveType.HEXALOBULAR,
    )
    counter_resolved = [
        _resolve_headed(catalogue, "9077", HeadGeometry.COUNTERSUNK, drive)
        for drive in counter_drives
    ]
    counter_solids = [solid_for(r) for r in counter_resolved]
    counter_paths = {drive: OUT / f"drive-countersunk-{drive.value}.svg" for drive in counter_drives}
    _write_common_svg(
        list(zip(counter_drives, counter_solids)),
        lambda item: counter_paths[item[0]],
        projection=(0, 0, 1),
        size=(260, 260),
        scale_group="countersunk-drives",
        source="SYNTH 9077",
        dataset_revision=counter_resolved[0].standard.dataset_revision,
        variant="countersunk",
        dimensions={"diameter_mm": 6, "length_mm": 20},
        representation="visual",
    )

    # Two set-screw drives: shared three-quarter drive-side view.
    set_drives = ((DriveType.INTERNAL_HEX, "9080"), (DriveType.SLOTTED, "9081"))
    set_resolved = [_resolve_set(catalogue, PointGeometry.CUP, drive) for drive, _ in set_drives]
    set_solids = [solid_for(r) for r in set_resolved]
    set_paths = {drive: OUT / f"drive-set-{drive.value}.svg" for drive, _ in set_drives}
    _write_common_svg(
        list(zip(set_drives, set_solids)),
        lambda item: set_paths[item[0][0]],
        projection=(1.1, -1.25, 1.6),
        size=(280, 260),
        scale_group="set-screw-drives",
        source="SYNTH 9080/9081",
        dataset_revision=set_resolved[0].standard.dataset_revision,
        variant="set-screw/cup-point",
        dimensions={"diameter_mm": 6, "length_mm": 12},
        representation="visual",
    )

    # Four point sections: one common world scale, horizontal axis, drive left.
    point_values = (PointGeometry.FLAT, PointGeometry.CONE, PointGeometry.DOG, PointGeometry.CUP)
    point_resolved = [_resolve_set(catalogue, point, DriveType.INTERNAL_HEX) for point in point_values]
    point_solids = []
    for resolved in point_resolved:
        solid = solid_for(resolved)
        bounds = solid.BoundingBox()
        slab = __import__("cadquery").Solid.makeBox(0.16, 20, bounds.zmax - bounds.zmin + 0.2).translate(
            (-0.08, -10, bounds.zmin - 0.1)
        )
        point_solids.append(solid.intersect(slab))
    point_paths = {point: OUT / f"point-{point.value}.svg" for point in point_values}
    _write_common_svg(
        list(zip(point_values, point_solids)),
        lambda item: point_paths[item[0]],
        projection=(-1, 0, 0),
        size=(400, 160),
        scale_group="set-screw-points",
        source="SYNTH 9080",
        dataset_revision=point_resolved[0].standard.dataset_revision,
        variant="set-screw/flat-cone-dog-cup",
        dimensions={"diameter_mm": 6, "length_mm": 12},
        representation="visual",
        sectioning="thin axial slice through model axis",
    )

    # Nut forms: shared isometric frame; thin nut remains visibly shorter.
    nut_forms = (
        (NutGeometry.HEX, "nut-normal.svg", "9076", "1"),
        (NutGeometry.THIN_HEX, "nut-thin.svg", "9076", "1"),
        (NutGeometry.FLANGED, "nut-flanged.svg", "9094", "1"),
    )
    nut_resolved = [_resolve_nut(catalogue, form, standard, pitch) for form, _, standard, pitch in nut_forms]
    nut_solids = [solid_for(r, ThreadRepresentation.VISUAL) for r in nut_resolved]
    _write_common_svg(
        list(zip(nut_forms, nut_solids)),
        lambda item: OUT / item[0][1],
        projection=(1.15, -1.35, 0.85),
        size=(280, 240),
        scale_group="nut-forms",
        source="SYNTH 9076/9094",
        dataset_revision=nut_resolved[0].standard.dataset_revision,
        variant="normal/thin/flanged hex nut",
        dimensions={"diameter_mm": 6},
        representation="visual",
        flip_vertical=False,
    )

    # Washer forms: shared scale; normal washer is not enlarged to fill.
    washer_forms = (
        (WasherGeometry.FLAT, "washer-normal.svg"),
        (WasherGeometry.LARGE_FLAT, "washer-large.svg"),
    )
    washer_resolved = [_resolve_washer(catalogue, form) for form, _ in washer_forms]
    washer_solids = [solid_for(r, ThreadRepresentation.SIMPLIFIED) for r in washer_resolved]
    _write_common_svg(
        list(zip(washer_forms, washer_solids)),
        lambda item: OUT / item[0][1],
        projection=(1.15, -1.35, 0.85),
        size=(300, 240),
        scale_group="washer-forms",
        source="SYNTH 9075",
        dataset_revision=washer_resolved[0].standard.dataset_revision,
        variant="normal/large plain washer",
        dimensions={"diameter_mm": 6},
        representation="simplified",
    )

    # Remove superseded shaded parameter images.
    for pattern in ("point-*.png", "drive-countersunk-*.png", "drive-set-*.png", "nut-*.png", "washer-*.png"):
        for path in list(OUT.glob(pattern)):
            path.unlink()

    # Crop the common background margins so the assets feel consistent at small sizes.
    for path in OUT.glob("*.png"):
        image = Image.open(path).convert("RGB")
        # Keep the generated framing; the renderer already uses consistent margins.
        image.save(path, optimize=True)
    print(f"Generated {len(list(OUT.glob('*.png')))} PNG assets in {OUT}")
    def asset_entry(kind, source, revision, variant, dimensions, representation, projection, sectioning, scale_group, style):
        return {
            "kind": kind,
            "source_dataset": source,
            "dataset_revision": revision,
            "source_variant": variant,
            "nominal_dimensions_mm": dimensions,
            "thread_representation": representation,
            "projection_direction": list(projection) if projection else None,
            "sectioning": sectioning,
            "rendering_style": style,
            "scale_group": scale_group,
        }

    assets = {
        name: asset_entry(
            "family", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            resolved.variant.to_dict(), {"diameter_mm": 6, "length_mm": 20},
            "visual", None, None, "family-raster", "VTK shaded raster",
        )
        for name, resolved in families.items()
    }
    for index, drive in enumerate(counter_drives):
        resolved = counter_resolved[index]
        assets[f"drive-countersunk-{drive.value}.svg"] = asset_entry(
            "drive", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"head": "countersunk", "drive": drive.value},
            {"diameter_mm": 6, "length_mm": 20}, "visual", (0, 0, 1), None,
            "countersunk-drives", "HLR visible-edge SVG",
        )
    for index, (drive, _) in enumerate(set_drives):
        resolved = set_resolved[index]
        assets[f"drive-set-{drive.value}.svg"] = asset_entry(
            "drive", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"point": "cup", "drive": drive.value},
            {"diameter_mm": 6, "length_mm": 12}, "visual", (1.1, -1.25, 1.6), None,
            "set-screw-drives", "HLR visible-edge SVG",
        )
    for index, point in enumerate(point_values):
        resolved = point_resolved[index]
        assets[f"point-{point.value}.svg"] = asset_entry(
            "point", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"point": point.value, "drive": "internal_hex"},
            {"diameter_mm": 6, "length_mm": 12}, "visual", (-1, 0, 0),
            "thin axial slice through model axis", "set-screw-points", "HLR visible-edge SVG",
        )
    for index, (head, filename, standard) in enumerate(bolt_forms):
        resolved = bolt_form_resolved[index]
        assets[filename] = asset_entry(
            "head-form", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"head": head.value, "drive": "external_hex"},
            {"diameter_mm": 6, "length_mm": 20}, "simplified",
            (1.2, -1.4, 1.0), None, "hex-bolt-head-forms", "HLR visible-edge SVG",
        )
        assets[filename]["display_orientation"] = "head at top; body extending downward"
    for index, (head, filename, standard) in enumerate(socket_forms):
        resolved = socket_form_resolved[index]
        assets[filename] = asset_entry(
            "head-form", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"head": head.value, "drive": "internal_hex"},
            {"diameter_mm": 6, "length_mm": 20}, "simplified",
            (1.2, -1.4, 1.0), None, "hex-socket-head-forms", "HLR visible-edge SVG",
        )
        assets[filename]["display_orientation"] = "head at top; body extending downward"
    for index, (form, filename, standard, pitch) in enumerate(nut_forms):
        resolved = nut_resolved[index]
        assets[filename] = asset_entry(
            "form", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"nut_geometry": form.value}, {"diameter_mm": 6}, "visual",
            (1.15, -1.35, 0.85), None, "nut-forms", "HLR visible-edge SVG",
        )
        assets[filename]["display_orientation"] = "bearing face at bottom; bore visible from above"
    for index, (form, filename) in enumerate(washer_forms):
        resolved = washer_resolved[index]
        assets[filename] = asset_entry(
            "form", resolved.standard.dataset_id, resolved.standard.dataset_revision,
            {"washer_geometry": form.value}, {"diameter_mm": 6}, "simplified",
            (1.15, -1.35, 0.85), None, "washer-forms", "HLR visible-edge SVG",
        )
    manifest = {
        "schema": 2,
        "note": "Original illustrations derived from accepted synthetic CAD models; not normative drawings. Family assets are shaded rasters; parameter selectors are HLR line projections.",
        "assets": assets,
    }
    (OUT / "manifest.json").write_text(
        __import__("json").dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--production-families"]:
        raise SystemExit(render_production_families())
    if sys.argv[1:]:
        raise SystemExit("Usage: render_frontend_assets.py [--production-families]")
    raise SystemExit(main())
