r"""Generate static configurator illustrations from accepted CAD geometry.

This is a manual asset-generation tool. It is not imported by the Flask app or
worker at runtime. Images are original renders of the project's synthetic AED
models; no external catalogue imagery is used.

Usage:
    .\.venv\Scripts\python.exe tools\render_frontend_assets.py
"""

from __future__ import annotations

import math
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


def _resolve_nut(catalogue, nut_geometry):
    return resolve(
        catalogue,
        NutSelection(
            geometry=nut_geometry,
            diameter_um=MM("6"),
            pitch_um=MM("1"),
            standard_preference=StandardPreference("SYNTH", "9076"),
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


def _generate(catalogue, resolved, path, **kwargs):
    result = generate_fastener(
        resolved,
        GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),
        GenerationPolicy.DEVELOPMENT,
    )
    _render(result.solid, path, **kwargs)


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
    for name, resolved in families.items():
        _generate(catalogue, resolved, OUT / name)

    for drive in (
        DriveType.SLOTTED,
        DriveType.PHILLIPS,
        DriveType.POZIDRIV,
        DriveType.INTERNAL_HEX,
        DriveType.HEXALOBULAR,
    ):
        _generate(
            catalogue,
            _resolve_headed(catalogue, "9077", HeadGeometry.COUNTERSUNK, drive),
            OUT / f"drive-countersunk-{drive.value}.png",
            size=(300, 240),
            top=True,
        )
    for drive in (DriveType.INTERNAL_HEX, DriveType.SLOTTED):
        _generate(
            catalogue,
            _resolve_set(catalogue, PointGeometry.CUP, drive),
            OUT / f"drive-set-{drive.value}.png",
            size=(300, 240),
            top=True,
        )
    for point in (PointGeometry.FLAT, PointGeometry.CONE, PointGeometry.DOG, PointGeometry.CUP):
        _generate(
            catalogue,
            _resolve_set(catalogue, point, DriveType.INTERNAL_HEX),
            OUT / f"point-{point.value}.png",
            size=(360, 260),
            camera=(0.85, -1.0, -0.2),
            point_view=True,
        )

    _generate(catalogue, _resolve_nut(catalogue, NutGeometry.HEX), OUT / "nut-normal.png", size=(280, 240))
    _generate(catalogue, _resolve_nut(catalogue, NutGeometry.THIN_HEX), OUT / "nut-thin.png", size=(280, 240))
    _generate(catalogue, _resolve_washer(catalogue, WasherGeometry.FLAT), OUT / "washer-normal.png", size=(280, 240))
    _generate(catalogue, _resolve_washer(catalogue, WasherGeometry.LARGE_FLAT), OUT / "washer-large.png", size=(280, 240))

    # Countersunk drive selectors: conventional orthographic top-view line art.
    for drive in (
        DriveType.SLOTTED,
        DriveType.PHILLIPS,
        DriveType.POZIDRIV,
        DriveType.INTERNAL_HEX,
        DriveType.HEXALOBULAR,
    ):
        resolved = _resolve_headed(catalogue, "9077", HeadGeometry.COUNTERSUNK, drive)
        result = generate_fastener(
            resolved,
            GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),
            GenerationPolicy.DEVELOPMENT,
        )
        _svg(
            result.solid,
            OUT / f"drive-countersunk-{drive.value}.svg",
            width=240,
            height=240,
            projection=(0, 0, 1),
        )

    # Point selectors: half-section line art focused on the point end.
    section_heights = {
        PointGeometry.FLAT: 1.2,
        PointGeometry.CONE: 1.6,
        PointGeometry.DOG: 1.5,
        PointGeometry.CUP: 1.8,
    }
    for point in (PointGeometry.FLAT, PointGeometry.CONE, PointGeometry.DOG, PointGeometry.CUP):
        resolved = _resolve_set(catalogue, point, DriveType.INTERNAL_HEX)
        result = generate_fastener(
            resolved,
            GeometryOptions(thread_representation=ThreadRepresentation.VISUAL),
            GenerationPolicy.DEVELOPMENT,
        )
        section = _point_section(result.solid, section_heights[point])
        _svg(
            section,
            OUT / f"point-{point.value}.svg",
            width=260,
            height=220,
            projection=(-1, 0, 0),
        )

    # The shaded point renders are superseded by the line sections above.
    for path in list(OUT.glob("point-*.png")):
        path.unlink()
    for path in list(OUT.glob("drive-countersunk-*.png")):
        path.unlink()

    # Crop the common background margins so the assets feel consistent at small sizes.
    for path in OUT.glob("*.png"):
        image = Image.open(path).convert("RGB")
        # Keep the generated framing; the renderer already uses consistent margins.
        image.save(path, optimize=True)
    print(f"Generated {len(list(OUT.glob('*.png')))} PNG assets in {OUT}")
    manifest = {
        "schema": 1,
        "note": "Original illustrative renders of accepted synthetic CAD models; not normative drawings.",
        "assets": {
            "hex-bolt.png": {"kind": "family", "source": "SYNTH 9060", "point": None},
            "socket-cap.png": {"kind": "family", "source": "SYNTH 9070", "point": None},
            "countersunk.png": {"kind": "family", "source": "SYNTH 9077", "point": None},
            "set-screw.png": {"kind": "family", "source": "SYNTH 9080", "point": "cup"},
            "hex-nut.png": {"kind": "family", "source": "SYNTH 9076", "point": None},
            "washer.png": {"kind": "family", "source": "SYNTH 9075", "point": None},
            "drive-set-internal_hex.png": {"kind": "drive", "source": "SYNTH 9080", "drive": "internal_hex"},
            "drive-set-slotted.png": {"kind": "drive", "source": "SYNTH 9081", "drive": "slotted"},
            **{
                f"drive-countersunk-{drive.value}.svg": {
                    "kind": "drive", "source": "SYNTH 9077", "drive": drive.value,
                }
                for drive in (
                    DriveType.SLOTTED, DriveType.PHILLIPS, DriveType.POZIDRIV,
                    DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR,
                )
            },
            **{
                f"point-{point.value}.svg": {
                    "kind": "point", "source": "SYNTH 9080", "point": point.value,
                }
                for point in (PointGeometry.FLAT, PointGeometry.CONE, PointGeometry.DOG, PointGeometry.CUP)
            },
            "nut-normal.png": {"kind": "form", "source": "SYNTH 9076", "form": "hex"},
            "nut-thin.png": {"kind": "form", "source": "SYNTH 9076", "form": "thin_hex"},
            "washer-normal.png": {"kind": "form", "source": "SYNTH 9075", "form": "flat"},
            "washer-large.png": {"kind": "form", "source": "SYNTH 9075", "form": "large_flat"},
        },
    }
    (OUT / "manifest.json").write_text(
        __import__("json").dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
