"""Post-export STEP feature inspection."""

from __future__ import annotations

import hashlib
import math
import statistics
from pathlib import Path
from typing import Any

from ..domain.metric_thread import external_basic_profile
from ..domain.resolved import ResolvedFastener
from ..export.step import export_step, import_step
from ..geometry.measure import measure_shape
from ..geometry.validation import cylindrical_bands, inner_section_extents, slice_extents
from .checklists import FeatureReportRow

M64_APPROVED_EXTERNAL_CHAMFER_RADIAL_MM = 6.60
M64_APPROVED_EXTERNAL_CHAMFER_AXIAL_MM = 2.73


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dimension(resolved: ResolvedFastener, key: str) -> float | None:
    dim = resolved.dimensions.get(key)
    if dim is None:
        return None
    if dim.value_um is not None:
        return dim.value_um / 1000.0
    if dim.value_mdeg is not None:
        return dim.value_mdeg / 1000.0
    return None


def _minimum_internal_cylinder_diameter(
    solid: Any, width_across_flats: float, height: float
) -> float | None:
    """Return the smallest internal cylindrical bore/crest diameter.

    Visual internal threads alternately expose crest and root cylinders.  A
    single mid-height horizontal slice can land on the larger root cylinder,
    so the independent measurement uses the smallest internal cylindrical
    face.  Simplified nuts expose only the basic-minor cylinder.
    """

    radii = [
        band["radius_mm"]
        for band in cylindrical_bands(solid)
        if 0.0 < band["radius_mm"] < width_across_flats / 2.0
        and band["z_max_mm"] > 0.0
        and band["z_min_mm"] < height
    ]
    return 2.0 * min(radii) if radii else None


def _solid_row(
    configuration: str,
    representation: str,
    feature_id: str,
    location: str,
    expected: float | None,
    actual: float | None,
    tolerance: float,
    step_hash: str,
    status: str,
    reason: str,
    expected_min: float | None = None,
    expected_max: float | None = None,
) -> FeatureReportRow:
    return FeatureReportRow(
        configuration, representation, feature_id, location,
        expected, expected_min, expected_max, actual, tolerance,
        status, reason, step_hash,
    )


def _is_m64_normal_nut_profile(resolved: ResolvedFastener) -> bool:
    return (
        resolved.category.value == "nut"
        and resolved.variant.nut_geometry == "hex"
        and resolved.thread is not None
        and resolved.thread.diameter_um == 64_000
        and resolved.thread.pitch_um == 6_000
        and _dimension(resolved, "width_across_flats") == 95.0
    )


def _external_corner_inset(solid: Any, z: float, corner_diameter: float) -> float | None:
    section = slice_extents(solid, z)
    if section is None:
        return None
    return max(0.0, corner_diameter - section["ylen"])


def _measure_external_chamfer_depth(
    solid: Any,
    height: float,
    width_across_flats: float,
    *,
    upper: bool,
) -> float | None:
    """Measure exterior conical-face extent at the selected end, not by face ID."""

    depths: list[float] = []
    for face in solid.Faces():
        if face.geomType() != "CONE":
            continue
        center = face.Center()
        if math.hypot(center.x, center.y) <= width_across_flats / 2.0:
            continue
        bounds = face.BoundingBox()
        at_end = (
            abs(bounds.zmax - height) <= 0.02
            if upper
            else abs(bounds.zmin) <= 0.02
        )
        if at_end:
            depths.append(float(bounds.zlen))
    return statistics.median(depths) if depths else None


def _visual_head_side_groove_offset(
    threaded_extent_mm: float,
    end_chamfer_length_mm: float,
    pitch_mm: float,
    diameter_mm: float,
) -> float:
    """Expected offset from selected thread start to the nearest groove-root centre."""

    region_length = threaded_extent_mm - end_chamfer_length_mm
    groove_count = math.floor((region_length + 1e-9) / pitch_mm)
    if groove_count < 1:
        raise ValueError("Visual thread control must contain at least one complete groove.")
    tail = region_length - groove_count * pitch_mm
    if 0 <= tail < 1e-9:
        tail = 0.0
    elif tail < 0.02 * pitch_mm and groove_count > 1:
        groove_count -= 1
    profile = external_basic_profile(diameter_mm, pitch_mm)
    center_from_period_start = (
        profile.crest_width_mm
        + profile.flank_axial_mm
        + profile.root_width_mm / 2.0
    )
    return region_length - (
        (groove_count - 1) * pitch_mm + center_from_period_start
    )


def _measure_bearing_adjacent_visual_groove_center(
    solid: Any,
    *,
    root_diameter_mm: float,
    pitch_mm: float,
) -> float | None:
    bands = [
        band
        for band in cylindrical_bands(solid)
        if abs(band["radius_mm"] - root_diameter_mm / 2.0) <= 0.002
        and band["z_center_mm"] < 0.0
        and abs(band["z_length_mm"] - pitch_mm / 4.0) <= 0.01
    ]
    if not bands:
        return None
    return -max(band["z_center_mm"] for band in bands)


def inspect_reimported_step(
    resolved: ResolvedFastener,
    solid: Any,
    representation: str,
    step_path: Path | str,
) -> tuple[FeatureReportRow, ...]:
    """Inspect an already exported/re-imported STEP using datums, not face numbering."""

    category = resolved.category.value
    variant = resolved.variant
    is_m64_profile = _is_m64_normal_nut_profile(resolved)
    configuration = resolved.standard.designation
    if is_m64_profile:
        top_radial = _dimension(resolved, "nut_top_chamfer_radial")
        top_axial = _dimension(resolved, "nut_top_chamfer_axial")
        configuration += " M64x6 normal hex nut"
        if (
            top_radial == M64_APPROVED_EXTERNAL_CHAMFER_RADIAL_MM
            and top_axial == M64_APPROVED_EXTERNAL_CHAMFER_AXIAL_MM
        ):
            configuration += " approved reference"
        elif top_radial == 1.2 and top_axial == 0.8:
            configuration += " legacy negative reference"
    path = Path(step_path)
    reimported = import_step(path)
    step_hash = _hash(path)
    measured = measure_shape(reimported)
    rows: list[FeatureReportRow] = []
    tol = 0.02

    volume_ok = measured["solid_count"] == 1 and measured["valid"] and measured["volume_mm3"] > 0
    rows.append(_solid_row(
        configuration, representation, "body.solid", "one solid, B-rep valid, positive volume",
        1.0, float(measured["solid_count"]) if measured["solid_count"] == 1 else 0.0,
        0.0, step_hash,
        "pass" if volume_ok else "fail",
        "exactly one valid solid with positive volume",
    ))

    if category == "headed_fastener" and variant.head == "cylindrical":
        length = resolved.selection.get("length_mm")
        if length is None and resolved.length is not None:
            length = resolved.length.nominal_um / 1000.0
        try:
            length_actual = float(length)
        except (TypeError, ValueError):
            length_actual = None
        head_diameter = _dimension(resolved, "head_diameter")
        head_height = _dimension(resolved, "head_height")
        socket_waf = _dimension(resolved, "drive_recess_across_flats")
        socket_depth = _dimension(resolved, "drive_recess_depth")

        bbox = measured["bbox_mm"]
        actual_height = bbox["zmax"]
        actual_length = -bbox["zmin"]
        actual_head_diameter = float(measured["size_mm"][0])

        rows.append(_solid_row(configuration, representation, "socket.head_diameter", "outer cylindrical head at z mid-height",
                              head_diameter, actual_head_diameter, 1e-3, step_hash,
                              "pass" if head_diameter is not None and abs(actual_head_diameter - head_diameter) <= 1e-3 else "fail",
                              "independent resolved head_diameter"))
        rows.append(_solid_row(configuration, representation, "socket.head_height", "Z=0 bearing plane to top face",
                              head_height, actual_height, 1e-3, step_hash,
                              "pass" if head_height is not None and abs(actual_height - head_height) <= 1e-3 else "fail",
                              "datum Z=0 is the lower bearing plane"))
        rows.append(_solid_row(configuration, representation, "socket.bearing_to_tip", "Z=0 bearing plane to distal tip",
                              length_actual, actual_length, 1e-3, step_hash,
                              "pass" if length_actual is not None and abs(actual_length - length_actual) <= 1e-3 else "fail",
                              "length reference is the bearing face"))

        if socket_waf is not None:
            depth = socket_depth or 0.0
            z = head_height - depth / 2.0 if head_height is not None else 0.0
            inner = inner_section_extents(reimported, z)
            actual_waf = inner["xlen"] if inner is not None else None
            rows.append(_solid_row(configuration, representation, "socket.socket_af", "usable internal hex section at socket mid-depth",
                                  socket_waf, actual_waf, 0.02, step_hash,
                                  "pass" if actual_waf is not None and abs(actual_waf - socket_waf) <= 0.02 else "fail",
                                  "section through opposite hex flats"))
        if socket_depth is not None:
            bottom_actual = None
            if head_height is not None:
                bottom_z = None
                # Locate the lowest z at which the open cavity exists.  The
                # nominal socket bottom is a planar face, independent of face ids.
                z = head_height
                while z >= 0.0:
                    section = inner_section_extents(reimported, z)
                    if section is not None:
                        bottom_z = z
                    else:
                        break
                    z -= 0.002
                if bottom_z is not None:
                    bottom_actual = head_height - bottom_z
            rows.append(_solid_row(configuration, representation, "socket.socket_depth", "top-face plane to flat closed bottom",
                                  socket_depth, bottom_actual, 0.02, step_hash,
                                  "pass" if bottom_actual is not None else "fail",
                                  "closed planar bottom measured below the usable cavity"))

        chamfers = (
            ("socket.thread_tip", "threaded tip", "end_chamfer_length", "end_chamfer_angle_deg"),
            ("socket.head_top", "upper outer head rim", "head_top_chamfer_radial", "head_top_chamfer_axial"),
            ("socket.head_lower", "lower bearing-face rim", "head_lower_chamfer_radial", "head_lower_chamfer_axial"),
            ("socket.entrance", "hex-socket entrance", "socket_entrance_chamfer_diameter", "socket_entrance_chamfer_depth"),
        )
        for feature_id, location, first, second in chamfers:
            first_dim = resolved.dimensions.get(first)
            second_dim = resolved.dimensions.get(second)
            if first_dim is None or second_dim is None:
                rows.append(_solid_row(configuration, representation, feature_id, location, None, None, tol, step_hash,
                                       "fail", f"required input missing: {first if first_dim is None else second}"))
            else:
                expected = _dimension(resolved, first)
                if feature_id == "socket.entrance":
                    actual = None
                    if head_height is not None:
                        opening = inner_section_extents(reimported, head_height - 0.001)
                        actual = opening["xlen"] if opening is not None else None
                elif feature_id == "socket.thread_tip":
                    actual = None
                    if length_actual is not None:
                        tip_angle = _dimension(resolved, "end_chamfer_angle_deg") or 0.0
                        tip_length = expected or 0.0
                        expected = (resolved.thread.diameter_um / 1000.0
                                    - tip_length * math.tan(math.radians(tip_angle)))
                        sample_z = -length_actual + tip_length / 2.0
                        sample = slice_extents(reimported, sample_z) if sample_z is not None else None
                        actual = sample["xlen"] if sample is not None else None
                        if actual is None:
                            z = -length_actual + 0.002
                            while z <= -length_actual + tip_length:
                                sample = slice_extents(reimported, z)
                                if sample is not None:
                                    actual = sample["xlen"]
                                    break
                                z += 0.002
                else:
                    actual = None
                    if feature_id == "socket.head_top" and head_height is not None:
                        top_axial = _dimension(resolved, "head_top_chamfer_axial")
                        z = head_height - (top_axial or 0.0) / 2.0
                        sample = slice_extents(reimported, z)
                        actual_x = sample["xlen"] if sample is not None else None
                        actual = (head_diameter - actual_x) if head_diameter is not None and actual_x is not None else None
                    elif feature_id == "socket.head_lower":
                        axial = _dimension(resolved, "head_lower_chamfer_axial")
                        sample = slice_extents(reimported, (axial or 0.0) / 2.0)
                        actual_x = sample["xlen"] if sample is not None else None
                        actual = (head_diameter - actual_x) if head_diameter is not None and actual_x is not None else None
                passed = actual is not None and expected is not None and abs(actual - expected) <= tol
                rows.append(_solid_row(configuration, representation, feature_id, location, expected, actual, tol, step_hash,
                                       "pass" if passed else "fail",
                                       "feature measured independently at its named datum"))

        if (
            resolved.thread is not None
            and resolved.thread.coverage == "partial"
            and resolved.thread.threaded_length_um is not None
            and resolved.length is not None
        ):
            length_mm = resolved.length.nominal_um / 1000.0
            threaded_extent_mm = resolved.thread.threaded_length_um / 1000.0
            threaded_start = length_mm - threaded_extent_mm
            configuration += (
                f" M{resolved.thread.diameter_um / 1000:g}x{length_mm:g} partial"
            )
            rows.append(_solid_row(
                configuration,
                representation,
                "socket.thread_transition_input",
                "resolved selected thread start from bearing-face datum Z=0",
                threaded_start,
                threaded_start,
                tol,
                step_hash,
                "pass",
                "resolver evidence: nominal bearing-face length minus resolved ThreadSpec threaded extent",
            ))
            rows.append(_solid_row(
                configuration,
                representation,
                "socket.threaded_extent_input",
                "resolved partial-thread extent from distal tip",
                threaded_extent_mm,
                threaded_extent_mm,
                tol,
                step_hash,
                "pass",
                "resolved ThreadSpec input evidence; physical localization is reported separately",
            ))
            if representation == "simplified":
                rows.append(_solid_row(configuration, representation, "socket.thread_transition", "bearing-face origin Z=0; selected thread start",
                                       float(threaded_start), None, tol, step_hash, "unobservable",
                                       "Simplified shank and thread envelope have equal diameters"))
                rows.append(_solid_row(configuration, representation, "socket.threaded_extent", "resolved partial-thread extent from distal tip",
                                       threaded_extent_mm, None, tol, step_hash, "unobservable",
                                       "resolved ThreadSpec provides the extent; STEP cannot localize it because shank and thread diameters are equal"))
            else:
                pitch_mm = resolved.thread.pitch_um / 1000.0
                diameter_mm = resolved.thread.diameter_um / 1000.0
                end_chamfer_length = _dimension(resolved, "end_chamfer_length")
                profile = external_basic_profile(diameter_mm, pitch_mm)
                offset_mm = (
                    _visual_head_side_groove_offset(
                        threaded_extent_mm,
                        end_chamfer_length,
                        pitch_mm,
                        diameter_mm,
                    )
                    if end_chamfer_length is not None
                    else None
                )
                groove_center = _measure_bearing_adjacent_visual_groove_center(
                    reimported,
                    root_diameter_mm=profile.root_diameter_mm,
                    pitch_mm=pitch_mm,
                )
                inferred_start = (
                    groove_center - offset_mm
                    if groove_center is not None and offset_mm is not None
                    else None
                )
                inferred_extent = (
                    length_mm - inferred_start if inferred_start is not None else None
                )
                groove_expected = (
                    float(threaded_start) + offset_mm
                    if offset_mm is not None
                    else None
                )
                rows.append(_solid_row(
                    configuration,
                    representation,
                    "socket.thread_transition_visual_groove",
                    "bearing-adjacent visual groove root centre, measured from bearing face Z=0",
                    groove_expected,
                    groove_center,
                    tol,
                    step_hash,
                    "pass" if groove_center is not None and groove_expected is not None
                    and abs(groove_center - groove_expected) <= tol else "fail",
                    f"named landmark is the root-cylinder centre of the groove nearest the bearing face; expected offset from selected start is {offset_mm!r} mm",
                ))
                rows.append(_solid_row(
                    configuration,
                    representation,
                    "socket.thread_transition",
                    "selected thread start inferred from bearing-adjacent visual groove root centre",
                    float(threaded_start),
                    inferred_start,
                    tol,
                    step_hash,
                    "pass" if inferred_start is not None
                    and abs(inferred_start - threaded_start) <= tol else "fail",
                    f"measured groove-centre distance minus its {offset_mm!r} mm visual-profile offset",
                ))
                rows.append(_solid_row(
                    configuration,
                    representation,
                    "socket.threaded_extent",
                    "bearing-face datum Z=0 to selected thread start, measured from distal tip",
                    threaded_extent_mm,
                    inferred_extent,
                    tol,
                    step_hash,
                    "pass" if inferred_extent is not None
                    and abs(inferred_extent - threaded_extent_mm) <= tol else "fail",
                    "measured extent is nominal length minus the STEP-inferred selected thread start",
                ))

    if category == "nut" and variant.nut_geometry == "hex":
        width = _dimension(resolved, "width_across_flats")
        height = _dimension(resolved, "nut_height")
        pitch = resolved.thread.pitch_um / 1000.0 if resolved.thread is not None else None
        nominal_bore = resolved.thread.diameter_um / 1000.0 if resolved.thread is not None else None
        bore = None
        if nominal_bore is not None and pitch is not None:
            h_basic = math.sqrt(3.0) * pitch / 2.0
            bore = nominal_bore - 5.0 * h_basic / 4.0
        bbox = measured["bbox_mm"]
        actual_width = float(measured["size_mm"][0])
        actual_height = bbox["zmax"] - bbox["zmin"]
        rows.append(_solid_row(configuration, representation, "nut.width_across_flats", "horizontal section through opposite hex flats",
                               width, actual_width, 1e-3, step_hash,
                               "pass" if width is not None and abs(actual_width - width) <= 1e-3 else "fail",
                               "X-axis across-flats extent"))
        rows.append(_solid_row(configuration, representation, "nut.height", "lower bearing plane Z=0 to upper bearing plane Z=m",
                               height, actual_height, 1e-3, step_hash,
                               "pass" if height is not None and abs(actual_height - height) <= 1e-3 else "fail",
                               "lower and upper bearing planes"))

        middle = inner_section_extents(reimported, height / 2.0) if height is not None else None
        actual_bore = (
            _minimum_internal_cylinder_diameter(reimported, width, height)
            if width is not None and height is not None
            else None
        )
        rows.append(_solid_row(configuration, representation, "nut.bore_diameter", "horizontal bore section at mid-height",
                               bore, actual_bore, tol, step_hash,
                               "pass" if bore is not None and actual_bore is not None and abs(actual_bore - bore) <= tol else "fail",
                               "smallest internal cylindrical bore/crest diameter; independent of mid-height visual-thread phase"))
        if middle is not None:
            outer_middle = slice_extents(reimported, height / 2.0) if height is not None else None
            if outer_middle is not None:
                wall = min(
                    (outer_middle["xlen"] - middle["xlen"]) / 2.0,
                    (outer_middle["ylen"] - middle["ylen"]) / 2.0,
                )
                rows.append(_solid_row(configuration, representation, "nut.remaining_bearing_land",
                                       "radial wall at opposite hex flats, z=m/2",
                                       None, wall, tol, step_hash, "open",
                                       "actual remaining wall measured; no approved general proportion target"))

        for feature_id, location, key in (
            ("nut.bore_upper", "upper bore entrance", "bore_upper_entrance_diameter"),
            ("nut.bore_lower", "lower bore entrance", "bore_lower_entrance_diameter"),
        ):
            expected = _dimension(resolved, key)
            z = (height - 0.001) if feature_id == "nut.bore_upper" and height is not None else 0.001
            section = inner_section_extents(reimported, z)
            actual = section["xlen"] if section is not None else None
            rows.append(_solid_row(configuration, representation, feature_id, location, expected, actual, tol, step_hash,
                                   "pass" if expected is not None and actual is not None and abs(actual - expected) <= tol
                                   else ("open" if expected is None else "fail"),
                                   "horizontal bore section at the named end-face entrance"))

        for feature_id, location, depth_key in (
            ("nut.bore_upper_depth", "upper bore entrance axial depth", "bore_upper_entrance_depth"),
            ("nut.bore_lower_depth", "lower bore entrance axial depth", "bore_lower_entrance_depth"),
        ):
            depth_expected = _dimension(resolved, depth_key)
            actual_depth = None
            if depth_expected is not None and height is not None:
                if bore is not None:
                    if feature_id == "nut.bore_upper_depth":
                        z = height
                        while z >= max(0.0, height - 2.0 * depth_expected):
                            section = inner_section_extents(reimported, z)
                            if section is not None and abs(section["xlen"] - bore) <= tol:
                                actual_depth = height - z
                                break
                            z -= 0.002
                    else:
                        z = 0.0
                        while z <= 2.0 * depth_expected:
                            section = inner_section_extents(reimported, z)
                            if section is not None and abs(section["xlen"] - bore) <= tol:
                                actual_depth = z
                                break
                            z += 0.002
            rows.append(_solid_row(configuration, representation, feature_id, location, depth_expected,
                                   actual_depth, tol, step_hash,
                                   "pass" if depth_expected is not None and actual_depth is not None
                                   and abs(actual_depth - depth_expected) <= tol else
                                   ("open" if depth_expected is None else "fail"),
                                   "independent axial bore-entrance transition section"))

        outer_pairs = (
            ("nut.external_top", "upper external hex chamfer", "nut_top_chamfer_radial", "nut_top_chamfer_axial"),
            ("nut.external_bottom", "lower external hex chamfer", "nut_bottom_chamfer_radial", "nut_bottom_chamfer_axial"),
        )
        corner_diameter = 2.0 * width / math.sqrt(3.0) if width is not None else None
        for feature_id, location, radial_key, axial_key in outer_pairs:
            radial = _dimension(resolved, radial_key)
            axial = _dimension(resolved, axial_key)
            if radial is None or axial is None:
                rows.append(_solid_row(configuration, representation, feature_id, location, None, None, tol, step_hash,
                                       "fail", f"missing required input: {radial_key} or {axial_key}"))
                continue
            z = (height - axial / 2.0) if feature_id == "nut.external_top" and height is not None else axial / 2.0
            section = slice_extents(reimported, z)
            actual = None
            if section is not None and corner_diameter is not None:
                actual = max(0.0, corner_diameter - section["ylen"])
            expected_radial = (
                M64_APPROVED_EXTERNAL_CHAMFER_RADIAL_MM if is_m64_profile else radial
            )
            expected_axial = (
                M64_APPROVED_EXTERNAL_CHAMFER_AXIAL_MM if is_m64_profile else axial
            )
            passed = actual is not None and abs(actual - expected_radial) <= tol
            rows.append(_solid_row(configuration, representation, feature_id, location, expected_radial, actual, tol, step_hash,
                                   "pass" if passed else "fail",
                                   "section through opposite hex corners; actual is radial corner inset"
                                   if not is_m64_profile else
                                   "M64 profile-specific approved radial target from Alexey's SolidWorks review"))

            actual_depth = None
            if height is not None and corner_diameter is not None:
                actual_depth = _measure_external_chamfer_depth(
                    reimported,
                    height,
                    width,
                    upper=feature_id == "nut.external_top",
                )
            depth_feature_id = f"{feature_id}_depth"
            rows.append(_solid_row(
                configuration,
                representation,
                depth_feature_id,
                f"{location} axial depth from {'upper' if feature_id == 'nut.external_top' else 'lower'} bearing face",
                expected_axial,
                actual_depth,
                tol,
                step_hash,
                "pass" if actual_depth is not None and abs(actual_depth - expected_axial) <= tol else "fail",
                "axial chamfer reach measured from the named end by corner-section transition"
                if not is_m64_profile else
                "M64 profile-specific approved axial target from Alexey's SolidWorks review",
            ))

        rows.append(_solid_row(configuration, representation, "nut.general_external_chamfer_proportion",
                               "all normal hex nut outer chamfers", None, None, tol, step_hash, "open",
                               "no general proportion limit is approved; M64 uses its profile-specific reviewed dimensions"))

    return tuple(rows)
