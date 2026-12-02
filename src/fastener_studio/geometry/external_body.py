"""Reusable external body and thread geometry for headed fasteners.

The module is head-agnostic: it builds the lower body profile, external thread
envelope, shank, under-head transition, end chamfer and optional bearing cylinder.
It receives an explicit permitted radial envelope instead of knowing anything
about a hexagonal width across flats.

CadQuery is confined to this geometry layer; the domain model is not imported
here except for the already-resolved values supplied by the caller.
"""

from __future__ import annotations

import math
from typing import Any

import cadquery as cq

from .visual_thread import POINT_EPSILON_MM, VisualGroovePlan

#: Small axial overlap used only to make the lower/upper boolean robust. It is
#: hidden inside the head volume and does not change the finished envelope.
UNION_OVERLAP_MM = 1e-4


def vector(radius_mm: float, z_mm: float) -> cq.Vector:
    return cq.Vector(radius_mm, 0.0, z_mm)


def revolve_edges(edges: list[cq.Edge]) -> cq.Workplane:
    wire = cq.Wire.assembleEdges(edges)
    face = cq.Face.makeFromWires(wire)
    solid = cq.Solid.revolve(
        face, 360.0, cq.Vector(0.0, 0.0, 0.0), cq.Vector(0.0, 0.0, 1.0)
    )
    return cq.Workplane("XY").add(solid)


def revolve_segments(
    segments: list[tuple], start_point: tuple[float, float]
) -> cq.Workplane:
    """Revolve one profile wire built from straight segments and arcs."""

    edges: list[cq.Edge] = []
    current = start_point
    for segment in segments:
        if segment[0] == "line":
            endpoint = segment[1]
            if (
                abs(endpoint[0] - current[0]) <= POINT_EPSILON_MM
                and abs(endpoint[1] - current[1]) <= POINT_EPSILON_MM
            ):
                continue
            edges.append(
                cq.Edge.makeLine(vector(*current), vector(*endpoint))
            )
            current = endpoint
        else:
            _, arc_start, midpoint, endpoint = segment
            edges.append(
                cq.Edge.makeThreePointArc(
                    vector(*arc_start), vector(*midpoint), vector(*endpoint)
                )
            )
            current = endpoint
    if (
        abs(current[0] - start_point[0]) > POINT_EPSILON_MM
        or abs(current[1] - start_point[1]) > POINT_EPSILON_MM
    ):
        edges.append(cq.Edge.makeLine(vector(*current), vector(*start_point)))
    return revolve_edges(edges)


def revolve_points(points: list[tuple[float, float]]) -> cq.Workplane:
    edges: list[cq.Edge] = []
    for first, second in zip(points, points[1:]):
        edges.append(cq.Edge.makeLine(vector(*first), vector(*second)))
    if len(points) > 2 and (
        abs(points[-1][0] - points[0][0]) > POINT_EPSILON_MM
        or abs(points[-1][1] - points[0][1]) > POINT_EPSILON_MM
    ):
        edges.append(cq.Edge.makeLine(vector(*points[-1]), vector(*points[0])))
    return revolve_edges(edges)


def build_external_body(
    *,
    diameter_mm: float,
    length_mm: float,
    threaded_length_mm: float,
    shank_diameter_mm: float | None,
    partial: bool,
    transition_radius_mm: float | None,
    bearing_face_diameter_mm: float | None,
    bearing_face_height_mm: float | None,
    end_chamfer_length_mm: float | None,
    end_chamfer_angle_deg: float | None,
    radial_envelope_mm: float,
    visual_plan: VisualGroovePlan | None = None,
) -> cq.Workplane:
    """Build the lower body from explicit dimensions.

    ``radial_envelope_mm`` is the permitted radius of the head/bearing region.
    It is supplied by the head-specific generator (for a hex head, half the
    width across flats); the body module has no width-across-flats knowledge.
    """

    body_radius = diameter_mm / 2.0
    top_body_radius = (
        shank_diameter_mm / 2.0
        if partial and shank_diameter_mm is not None
        else body_radius
    )
    thread_top_z = -length_mm + threaded_length_mm
    segments: list[tuple] = []
    last_point = (0.0, -length_mm)

    def line_to(radius: float, z_mm: float) -> None:
        nonlocal last_point
        if (
            abs(radius - last_point[0]) <= POINT_EPSILON_MM
            and abs(z_mm - last_point[1]) <= POINT_EPSILON_MM
        ):
            return
        segments.append(("line", (radius, z_mm)))
        last_point = (radius, z_mm)

    def arc_to(midpoint: tuple[float, float], end_point: tuple[float, float]) -> None:
        nonlocal last_point
        segments.append(("arc", last_point, midpoint, end_point))
        last_point = end_point

    if end_chamfer_length_mm is not None and end_chamfer_angle_deg is not None:
        tip_radius = body_radius - end_chamfer_length_mm * math.tan(
            math.radians(end_chamfer_angle_deg)
        )
        line_to(tip_radius, -length_mm)
        line_to(body_radius, -length_mm + end_chamfer_length_mm)
    else:
        line_to(body_radius, -length_mm)

    if visual_plan is not None:
        from .visual_thread import append_visual_profile_points

        points = append_visual_profile_points([], visual_plan, body_radius)
        for radius, z_mm in points:
            line_to(radius, z_mm)
    else:
        line_to(body_radius, thread_top_z)

    if partial:
        if top_body_radius != body_radius:
            line_to(top_body_radius, thread_top_z)
        if transition_radius_mm is not None:
            radius = transition_radius_mm
            line_to(top_body_radius, -radius)
            midpoint = (
                top_body_radius + radius * (1.0 - math.sqrt(0.5)),
                -radius + radius * math.sqrt(0.5),
            )
            arc_to(midpoint, (top_body_radius + radius, 0.0))
        else:
            line_to(top_body_radius, 0.0)
    else:
        if transition_radius_mm is not None:
            radius = transition_radius_mm
            line_to(body_radius, -radius)
            midpoint = (
                body_radius + radius * (1.0 - math.sqrt(0.5)),
                -radius + radius * math.sqrt(0.5),
            )
            arc_to(midpoint, (body_radius + radius, 0.0))
        else:
            line_to(body_radius, 0.0)

    if bearing_face_diameter_mm is not None and bearing_face_height_mm is not None:
        line_to(bearing_face_diameter_mm / 2.0, 0.0)
        line_to(
            bearing_face_diameter_mm / 2.0,
            bearing_face_height_mm + UNION_OVERLAP_MM,
        )
        line_to(0.0, bearing_face_height_mm + UNION_OVERLAP_MM)
    else:
        # The upper head supplies the bearing-plane disk beyond the body radius.
        # Extend only a central cylinder strictly inside the permitted envelope
        # so the boolean has overlap without a tangent/flat degeneracy.
        overlap_radius = min(
            top_body_radius, radial_envelope_mm - UNION_OVERLAP_MM
        )
        line_to(overlap_radius, 0.0)
        line_to(overlap_radius, UNION_OVERLAP_MM)
        line_to(0.0, UNION_OVERLAP_MM)
    return revolve_segments(segments, (0.0, -length_mm))


__all__ = [
    "UNION_OVERLAP_MM",
    "build_external_body",
    "revolve_edges",
    "revolve_points",
    "revolve_segments",
    "vector",
]
