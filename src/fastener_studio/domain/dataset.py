"""Versioned dimensional dataset format, parsing and strict validation.

Schema version 1.2 (M1.4.1). Parsing is deterministic, side-effect free and
independent of CadQuery, OCP, Flask and the CAD worker. Every refusal is a
:class:`DatasetValidationError` naming the dataset and the failing field path.

Version 1.2 is an additive extension of 1.1: it adds optional geometric
dimensions needed by the first independent generator (bearing face, head
chamfer, unthreaded shank, transition envelope and end chamfer). Version 1.1
was never used for production data and is no longer accepted.

A dataset describes exactly one standard edition and one component category. It
never contains executable expressions: rules are enumerated values and all
dimensions are explicit numbers.

Dimensions compose in three levels for a size:

1. ``dimensions`` — common to every variant the size applies to;
2. ``variant_dimensions`` — overrides for one exact variant identity;
3. each length entry's ``dimensions`` — overrides for that length.

A key may be overridden, but a key that appears in both a variant override and a
length override for the same variant is rejected as ambiguous. Dimensions are
validated against the exact variant: a drive-specific recess dimension may not
sit in the common level when another variant cannot use it, and it may not leak
into a different variant's resolved set.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Mapping, NoReturn

from .classification import (
    HEAD_DRIVE_COMPATIBILITY,
    SET_SCREW_DRIVES,
    ComponentCategory,
    DriveType,
    HeadGeometry,
    LengthReference,
    NutGeometry,
    PointGeometry,
    ThreadCoverage,
    ThreadDirection,
    WasherGeometry,
)
from .errors import DatasetValidationError
from .standards import StandardIdentity, StandardIdentityError
from .units import QuantityError, parse_angle_mdeg, parse_length_um

SCHEMA_VERSION = "1.8"
SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"})

VERIFICATION_STATUSES = frozenset({"synthetic", "unverified", "verified"})
REUSE_STATUSES = frozenset({"internal_only", "restricted", "permitted"})
CATALOGUE_SCOPES = frozenset({"test_only", "development", "production"})
THREAD_SERIES = frozenset({"metric"})
SUPPORTED_UNITS = frozenset({"mm"})
CAD_POLICIES = frozenset({"midpoint", "minimum", "maximum"})
LENGTH_REFERENCE_VALUES = frozenset(member.value for member in LengthReference)

GRADE_RE = re.compile(r"^[A-Z][A-Za-z]?$")
TOLERANCE_CLASS_RE = re.compile(r"^(?=.*[0-9])(?=.*[A-Za-z])[0-9A-Za-z]{2,8}$")

HEX_HEADS = frozenset({HeadGeometry.HEX, HeadGeometry.FLANGED_HEX})
COUNTERSUNK_HEADS = frozenset({HeadGeometry.COUNTERSUNK, HeadGeometry.RAISED_COUNTERSUNK})

#: Optional geometric dimensions modelled by the independent hexagonal-head
#: generator (M1.4.1). They are recorded in the dataset because they are
#: modelling inputs, not derived values; the generator still owns all geometric
#: consistency checks that depend on resolved values.
HEX_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "bearing_face_diameter",
        "bearing_face_height",
        "flange_diameter",
        "flange_thickness",
        "flange_upper_angle_deg",
        "head_chamfer_angle_deg",
        "head_top_chamfer_radial",
        "head_top_chamfer_axial",
        "head_lower_chamfer_radial",
        "head_lower_chamfer_axial",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
        "nut_top_chamfer_radial",
        "nut_top_chamfer_axial",
        "nut_bottom_chamfer_radial",
        "nut_bottom_chamfer_axial",
        "bore_upper_entrance_diameter",
        "bore_upper_entrance_depth",
        "bore_lower_entrance_diameter",
        "bore_lower_entrance_depth",
        "shank_diameter",
        "transition_envelope_diameter",
        "end_chamfer_length",
        "end_chamfer_angle_deg",
        "drive_end_chamfer_angle_deg",
        "cup_angle_deg",
    }
)

#: Socket-head-specific dimensions (schema 1.3). Chamfers are explicit radial and
#: axial extents because a cylindrical head chamfer cannot be determined from an
#: angle alone. The entrance chamfer is an explicit opening diameter plus depth.
#: Nut-specific chamfer/entrance dimensions (schema 1.4); explicit radial/axial
#: extents and explicit bore-opening diameters avoid ambiguous angle-only fields.
NUT_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "nut_top_chamfer_radial",
        "nut_top_chamfer_axial",
        "nut_bottom_chamfer_radial",
        "nut_bottom_chamfer_axial",
        "bore_upper_entrance_diameter",
        "bore_upper_entrance_depth",
        "bore_lower_entrance_diameter",
        "bore_lower_entrance_depth",
    }
)

SET_SCREW_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "drive_end_chamfer_length",
        "drive_end_chamfer_angle_deg",
        "point_base_diameter",
        "cup_opening_diameter",
        "cup_depth",
        "cup_angle_deg",
        "drive_recess_across_flats",
        "drive_end_chamfer_length",
        "drive_end_chamfer_angle_deg",
        "point_base_diameter",
        "cup_opening_diameter",
        "cup_depth",
        "cup_angle_deg",
        "drive_recess_depth",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
    }
)

COUNTERSUNK_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "head_junction_diameter",
        "head_rim_height",
        "head_top_chamfer",
        "drive_slot_width",
        "drive_slot_length",
        "drive_arm_width",
        "drive_bottom_diameter",
        "drive_taper_angle_deg",
        "drive_secondary_width",
        "drive_secondary_depth",
        "drive_secondary_span",
        "drive_lobe_major_diameter",
        "drive_lobe_minor_diameter",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
    }
)

SOCKET_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "head_top_chamfer_radial",
        "head_top_chamfer_axial",
        "head_lower_chamfer_radial",
        "head_lower_chamfer_axial",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
    }
)

BUTTON_GEOMETRY_DIMENSION_KEYS = frozenset(
    {
        "button_rim_height",
        "head_top_plateau_diameter",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
    }
)

THREAD_DIMENSION_KEYS = frozenset(
    {"thread_pitch_diameter", "thread_minor_diameter", "thread_runout"}
)
DRIVE_RECESS_KEYS: dict[DriveType, frozenset[str]] = {
    DriveType.EXTERNAL_HEX: frozenset(),
    DriveType.INTERNAL_HEX: frozenset({"drive_recess_across_flats", "drive_recess_depth"}),
    DriveType.HEXALOBULAR: frozenset({"drive_recess_across_flats", "drive_recess_depth"}),
    DriveType.SLOTTED: frozenset({"drive_recess_width", "drive_recess_depth"}),
    DriveType.PHILLIPS: frozenset({"drive_recess_diameter", "drive_recess_depth"}),
    DriveType.POZIDRIV: frozenset({"drive_recess_diameter", "drive_recess_depth"}),
}
POINT_DIMENSION_KEYS: dict[PointGeometry, frozenset[str]] = {
    PointGeometry.FLAT: frozenset({"point_diameter"}),
    PointGeometry.CONE: frozenset({"point_angle_deg", "point_diameter", "point_base_diameter"}),
    PointGeometry.DOG: frozenset({"point_diameter", "point_length", "point_base_diameter"}),
    PointGeometry.CUP: frozenset({"point_diameter", "point_base_diameter", "point_length", "point_angle_deg", "cup_opening_diameter", "cup_depth", "cup_angle_deg"}),
}

ALL_DIMENSION_KEYS = frozenset(
    {
        "width_across_flats",
        "head_height",
        "head_diameter",
        "transition_radius",
        "countersink_angle_deg",
        "bearing_face_diameter",
        "bearing_face_height",
        "head_chamfer_angle_deg",
        "head_top_chamfer_radial",
        "head_top_chamfer_axial",
        "button_rim_height",
        "head_top_plateau_diameter",
        "head_lower_chamfer_radial",
        "head_lower_chamfer_axial",
        "socket_entrance_chamfer_diameter",
        "socket_entrance_chamfer_depth",
        "nut_top_chamfer_radial",
        "nut_top_chamfer_axial",
        "nut_bottom_chamfer_radial",
        "nut_bottom_chamfer_axial",
        "bore_upper_entrance_diameter",
        "bore_upper_entrance_depth",
        "bore_lower_entrance_diameter",
        "bore_lower_entrance_depth",
        "shank_diameter",
        "transition_envelope_diameter",
        "end_chamfer_length",
        "end_chamfer_angle_deg",
        "drive_end_chamfer_angle_deg",
        "cup_angle_deg",
        "drive_recess_across_flats",
        "drive_end_chamfer_length",
        "drive_end_chamfer_angle_deg",
        "point_base_diameter",
        "cup_opening_diameter",
        "cup_depth",
        "cup_angle_deg",
        "drive_slot_width",
        "drive_slot_length",
        "drive_arm_width",
        "drive_bottom_diameter",
        "drive_taper_angle_deg",
        "drive_secondary_width",
        "drive_secondary_depth",
        "drive_secondary_span",
        "drive_lobe_major_diameter",
        "drive_lobe_minor_diameter",
        "head_junction_diameter",
        "head_rim_height",
        "head_top_chamfer",
        "drive_recess_width",
        "drive_recess_diameter",
        "drive_recess_depth",
        "point_diameter",
        "point_length",
        "point_angle_deg",
        "nut_height",
        "flange_diameter",
        "flange_thickness",
        "flange_upper_angle_deg",
        "locking_insert_height",
        "hole_diameter",
        "external_diameter",
        "thickness",
        "tooth_height",
        "cone_height",
        "thread_pitch_diameter",
        "thread_minor_diameter",
        "thread_runout",
    }
)

ANGLE_KEYS = frozenset(
    {
        "countersink_angle_deg",
        "point_angle_deg",
        "head_chamfer_angle_deg",
        "flange_upper_angle_deg",
        "end_chamfer_angle_deg",
        "drive_end_chamfer_angle_deg",
        "cup_angle_deg",
    }
)


def dimension_unit(key: str) -> str:
    return "deg" if key in ANGLE_KEYS else "mm"


def allowed_dimension_keys(category: ComponentCategory, variant: "Variant") -> frozenset[str]:
    """Every dimension key that may be supplied for this exact variant."""

    if category is ComponentCategory.HEADED_FASTENER:
        assert variant.head is not None and variant.drive is not None
        keys = {"head_height", "transition_radius"} | set(THREAD_DIMENSION_KEYS)
        keys |= {"width_across_flats"} if variant.head in HEX_HEADS else {"head_diameter"}
        if variant.head in HEX_HEADS:
            keys |= set(HEX_GEOMETRY_DIMENSION_KEYS)
        else:
            # Common external body features are head-agnostic. The hexagonal
            # generator historically declared them only for hex heads; socket
            # heads use the same reusable body builder.
            keys |= {
                "shank_diameter",
                "transition_envelope_diameter",
                "end_chamfer_length",
                "end_chamfer_angle_deg",
        "drive_end_chamfer_angle_deg",
        "cup_angle_deg",
            }
            if variant.head in {HeadGeometry.CYLINDRICAL, HeadGeometry.LOW_CYLINDRICAL}:
                keys |= set(SOCKET_GEOMETRY_DIMENSION_KEYS)
            if variant.head in {HeadGeometry.BUTTON, HeadGeometry.FLANGED_BUTTON}:
                keys |= set(BUTTON_GEOMETRY_DIMENSION_KEYS)
            if variant.head is HeadGeometry.FLANGED_BUTTON:
                keys |= {"flange_diameter", "flange_thickness"}
        if variant.head in COUNTERSUNK_HEADS:
            keys.add("countersink_angle_deg")
            keys |= set(COUNTERSUNK_GEOMETRY_DIMENSION_KEYS)
        keys |= DRIVE_RECESS_KEYS[variant.drive]
        return frozenset(keys)
    if category is ComponentCategory.SET_SCREW:
        assert variant.point is not None
        keys = set(THREAD_DIMENSION_KEYS | POINT_DIMENSION_KEYS[variant.point])
        if variant.drive is DriveType.INTERNAL_HEX:
            keys |= set(SET_SCREW_GEOMETRY_DIMENSION_KEYS)
        elif variant.drive is DriveType.SLOTTED:
            keys |= {"drive_recess_width", "drive_recess_depth", "drive_end_chamfer_length", "drive_end_chamfer_angle_deg"}
        return frozenset(keys)
    if category is ComponentCategory.NUT:
        assert variant.nut_geometry is not None
        keys = {"width_across_flats", "nut_height", "thread_pitch_diameter", "thread_minor_diameter"}
        if variant.nut_geometry in {NutGeometry.HEX, NutGeometry.THIN_HEX}:
            keys |= set(NUT_GEOMETRY_DIMENSION_KEYS)
        if variant.nut_geometry is NutGeometry.FLANGED:
            keys |= set(NUT_GEOMETRY_DIMENSION_KEYS)
            keys |= {"flange_diameter", "flange_thickness", "flange_upper_angle_deg"}
        if variant.nut_geometry is NutGeometry.NYLON_INSERT_LOCK:
            keys.add("locking_insert_height")
        return frozenset(keys)
    assert variant.washer_geometry is not None
    keys = {"hole_diameter", "external_diameter", "thickness"}
    if variant.washer_geometry is WasherGeometry.TOOTHED:
        keys.add("tooth_height")
    if variant.washer_geometry is WasherGeometry.CONICAL_SPRING:
        keys.add("cone_height")
    return frozenset(keys)


def required_dimension_keys(category: ComponentCategory, variant: "Variant") -> frozenset[str]:
    """Dimensions that must be present for this exact variant."""

    if category is ComponentCategory.HEADED_FASTENER:
        assert variant.head is not None
        keys = {"head_height"}
        keys |= {"width_across_flats"} if variant.head in HEX_HEADS else {"head_diameter"}
        if variant.head is HeadGeometry.FLANGED_HEX:
            keys |= {"flange_diameter", "flange_thickness", "flange_upper_angle_deg"}
        if variant.head in {HeadGeometry.BUTTON, HeadGeometry.FLANGED_BUTTON}:
            keys |= {"button_rim_height", "head_top_plateau_diameter"}
        if variant.head is HeadGeometry.FLANGED_BUTTON:
            keys |= {"flange_diameter", "flange_thickness"}
        if variant.head in COUNTERSUNK_HEADS:
            keys.add("countersink_angle_deg")
        return frozenset(keys)
    if category is ComponentCategory.SET_SCREW:
        return frozenset()
    if category is ComponentCategory.NUT:
        assert variant.nut_geometry is not None
        keys = {"width_across_flats", "nut_height"}
        if variant.nut_geometry is NutGeometry.FLANGED:
            keys |= {"flange_diameter", "flange_thickness", "flange_upper_angle_deg"}
        if variant.nut_geometry is NutGeometry.NYLON_INSERT_LOCK:
            keys.add("locking_insert_height")
        return frozenset(keys)
    assert variant.washer_geometry is not None
    keys = {"hole_diameter", "external_diameter", "thickness"}
    if variant.washer_geometry is WasherGeometry.TOOTHED:
        keys.add("tooth_height")
    if variant.washer_geometry is WasherGeometry.CONICAL_SPRING:
        keys.add("cone_height")
    return frozenset(keys)


@dataclass(frozen=True, slots=True)
class Dimension:
    """One standard-specific dimension with its declared values and policy."""

    key: str
    unit: str  # "mm" or "deg"
    nominal: int | None = None  # micrometres or millidegrees
    minimum: int | None = None
    maximum: int | None = None
    cad: int | None = None
    cad_policy: str | None = None  # "midpoint", "minimum" or "maximum"


@dataclass(frozen=True, slots=True)
class Variant:
    """A classification combination declared by the dataset."""

    head: HeadGeometry | None = None
    drive: DriveType | None = None
    point: PointGeometry | None = None
    nut_geometry: NutGeometry | None = None
    washer_geometry: WasherGeometry | None = None
    form: str | None = None

    @property
    def identity(self) -> tuple[tuple[str, str], ...]:
        """Canonical, category-independent identity used for override matching."""

        items: list[tuple[str, str]] = []
        for name in ("head", "drive", "point", "nut_geometry", "washer_geometry"):
            value = getattr(self, name)
            if value is not None:
                items.append((name, value.value))
        if self.form is not None:
            items.append(("form", self.form))
        return tuple(items)

    @property
    def label(self) -> str:
        return "/".join(value for _, value in self.identity)


@dataclass(frozen=True, slots=True)
class VariantOverride:
    variant: Variant
    dimensions: Mapping[str, Dimension]


@dataclass(frozen=True, slots=True)
class LengthOption:
    """A permitted nominal length, its coverages and its optional overrides."""

    length_um: int
    coverages: frozenset[ThreadCoverage]
    partial_thread_length_um: int | None = None
    variants: frozenset[Variant] | None = None  # None = every variant of the size
    dimensions: Mapping[str, Dimension] | None = None


@dataclass(frozen=True, slots=True)
class SizeSpec:
    """One nominal diameter/pitch combination and everything that depends on it."""

    diameter_um: int
    pitch_um: int | None  # None only for washers
    dimensions: Mapping[str, Dimension]
    variant_overrides: tuple[VariantOverride, ...] = ()
    lengths: tuple[LengthOption, ...] = ()
    variants: frozenset[Variant] | None = None  # None = every dataset variant
    grade: str | None = None

    def length_option(self, length_um: int) -> LengthOption | None:
        for option in self.lengths:
            if option.length_um == length_um:
                return option
        return None

    def applies_to(self, variant: Variant) -> bool:
        return self.variants is None or variant in self.variants

    def override_for(self, variant: Variant) -> VariantOverride | None:
        for override in self.variant_overrides:
            if override.variant == variant:
                return override
        return None


@dataclass(frozen=True, slots=True)
class Rules:
    length_reference: LengthReference | None
    coverages: frozenset[ThreadCoverage]
    partial_thread_length_source: str | None
    length_availability_source: str | None


@dataclass(frozen=True, slots=True)
class Provenance:
    source_id: str
    source_description: str
    verification_status: str
    reuse_status: str
    catalogue_scope: str = "test_only"
    source_location: str | None = None
    verification_date: str | None = None
    verifier: str | None = None
    reuse_notes: str | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Dataset:
    standard: StandardIdentity
    category: ComponentCategory
    variants: tuple[Variant, ...]
    thread_series: str | None
    thread_direction: ThreadDirection | None
    thread_tolerance_class: str | None
    product_grade: str | None
    sizes: tuple[SizeSpec, ...]
    rules: Rules
    modelling_limit_policy: str | None
    provenance: Provenance

    @property
    def dataset_id(self) -> str:
        return self.standard.dataset_id

    @property
    def revision(self) -> str:
        return self.standard.dataset_revision

    @property
    def schema_version(self) -> str:
        return self.standard.schema_version

    @property
    def catalogue_scope(self) -> str:
        return self.provenance.catalogue_scope

    @property
    def production_supported(self) -> bool:
        # A synthetic identity is structurally excluded, whatever the metadata says.
        if self.standard.system == "SYNTH":
            return False
        return (
            self.provenance.verification_status == "verified"
            and self.provenance.reuse_status == "permitted"
        )

    @property
    def production_blockers(self) -> tuple[str, ...]:
        blockers: list[str] = []
        if self.standard.system == "SYNTH":
            blockers.append("standard system is SYNTH (synthetic identity)")
        if self.provenance.verification_status != "verified":
            blockers.append(f"verification status is {self.provenance.verification_status!r}")
        if self.provenance.reuse_status != "permitted":
            blockers.append(f"reuse status is {self.provenance.reuse_status!r}")
        return tuple(blockers)

    def matches(
        self,
        *,
        head: HeadGeometry | None = None,
        drive: DriveType | None = None,
        point: PointGeometry | None = None,
        nut_geometry: NutGeometry | None = None,
        washer_geometry: WasherGeometry | None = None,
        form: str | None = None,
    ) -> bool:
        for variant in self.variants:
            if head is not None and variant.head != head:
                continue
            if drive is not None and variant.drive != drive:
                continue
            if point is not None and variant.point != point:
                continue
            if nut_geometry is not None and variant.nut_geometry != nut_geometry:
                continue
            if washer_geometry is not None and variant.washer_geometry != washer_geometry:
                continue
            if form is not None and variant.form != form:
                continue
            return True
        return False

    def variant_for(
        self,
        *,
        head: HeadGeometry | None = None,
        drive: DriveType | None = None,
        point: PointGeometry | None = None,
        nut_geometry: NutGeometry | None = None,
        washer_geometry: WasherGeometry | None = None,
        form: str | None = None,
    ) -> Variant | None:
        for variant in self.variants:
            if (
                variant.head == head
                and variant.drive == drive
                and variant.point == point
                and variant.nut_geometry == nut_geometry
                and variant.washer_geometry == washer_geometry
                and variant.form == form
            ):
                return variant
        return None

    @property
    def diameters_um(self) -> tuple[int, ...]:
        return tuple(sorted({size.diameter_um for size in self.sizes}))

    def pitches_um(self, diameter_um: int) -> tuple[int, ...]:
        return tuple(
            sorted(
                {
                    size.pitch_um
                    for size in self.sizes
                    if size.diameter_um == diameter_um and size.pitch_um is not None
                }
            )
        )

    def size(self, diameter_um: int, pitch_um: int | None) -> SizeSpec | None:
        for size in self.sizes:
            if size.diameter_um == diameter_um and size.pitch_um == pitch_um:
                return size
        return None

    def effective_dimensions(
        self, size: SizeSpec, variant: Variant, length_um: int | None = None
    ) -> dict[str, Dimension]:
        """Compose common, variant-specific and length-specific dimensions."""

        dimensions = dict(size.dimensions)
        override = size.override_for(variant)
        if override is not None:
            dimensions.update(override.dimensions)
        if length_um is not None:
            option = size.length_option(length_um)
            if (
                option is not None
                and option.dimensions
                and (option.variants is None or variant in option.variants)
            ):
                dimensions.update(option.dimensions)
        return dimensions


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #


class _Parser:
    def __init__(self, data: Mapping[str, Any], origin: str) -> None:
        self.data = data
        self.origin = origin
        hint = data.get("dataset_id")
        self.dataset_id = hint if isinstance(hint, str) else None

    def fail(self, field: str, message: str) -> NoReturn:
        raise DatasetValidationError(
            message,
            dataset_id=self.dataset_id,
            field=field,
            details={"origin": self.origin},
        )

    # -- helpers ---------------------------------------------------------

    def mapping(
        self, value: Any, field: str, *, allowed: set[str], required: set[str]
    ) -> Mapping[str, Any]:
        if not isinstance(value, Mapping):
            self.fail(field, f"{field} must be a JSON object.")
        unknown = sorted(set(value) - allowed)
        if unknown:
            self.fail(field, f"{field} contains unsupported field(s): {', '.join(unknown)}.")
        missing = sorted(required - set(value))
        if missing:
            self.fail(field, f"{field} is missing required field(s): {', '.join(missing)}.")
        return value

    def text(self, value: Any, field: str, *, min_length: int = 1, max_length: int = 200) -> str:
        if not isinstance(value, str):
            self.fail(field, f"{field} must be a string.")
        text = value.strip()
        if not (min_length <= len(text) <= max_length):
            self.fail(field, f"{field} must be {min_length}-{max_length} characters long.")
        return text

    def enum(self, value: Any, enum_type: Any, field: str) -> Any:
        if not isinstance(value, str):
            self.fail(field, f"{field} must be a string identifier.")
        try:
            return enum_type(value)
        except ValueError:
            allowed = ", ".join(member.value for member in enum_type)
            self.fail(field, f"{field} must be one of: {allowed}.")
            raise AssertionError("unreachable")

    # -- dimensions -------------------------------------------------------

    def dimension(self, key: str, value: Any, field: str) -> Dimension:
        if not isinstance(value, Mapping):
            self.fail(field, f"{field} must be an object with nominal/min/max/cad values.")
        allowed = {"nominal", "min", "max", "cad", "cad_policy"}
        unknown = sorted(set(value) - allowed)
        if unknown:
            self.fail(field, f"{field} contains unsupported value(s): {', '.join(unknown)}.")
        if not value:
            self.fail(field, f"{field} must define at least one value or policy.")
        unit = dimension_unit(key)
        parsed: dict[str, int | None] = {}
        for name in ("nominal", "min", "max", "cad"):
            raw = value.get(name)
            if raw is None:
                parsed[name] = None
                continue
            try:
                parsed[name] = (
                    parse_angle_mdeg(
                        raw,
                        field=f"{field}.{name}",
                        allow_zero=key == "flange_upper_angle_deg",
                    )
                    if unit == "deg"
                    else parse_length_um(raw, field=f"{field}.{name}")
                )
            except QuantityError as exc:
                self.fail(f"{field}.{name}", str(exc))

        policy = value.get("cad_policy")
        if policy is not None:
            if policy not in CAD_POLICIES:
                self.fail(
                    f"{field}.cad_policy",
                    f"cad_policy must be one of: {', '.join(sorted(CAD_POLICIES))}.",
                )
            if parsed["cad"] is not None or parsed["nominal"] is not None:
                self.fail(
                    f"{field}.cad_policy",
                    "cad_policy is only allowed when neither cad nor nominal is provided.",
                )
            if policy == "midpoint" and (parsed["min"] is None or parsed["max"] is None):
                self.fail(
                    f"{field}.cad_policy",
                    "midpoint requires both min and max limits.",
                )
            if policy == "minimum" and parsed["min"] is None:
                self.fail(f"{field}.cad_policy", "minimum requires a min limit.")
            if policy == "maximum" and parsed["max"] is None:
                self.fail(f"{field}.cad_policy", "maximum requires a max limit.")

        minimum, maximum = parsed["min"], parsed["max"]
        if minimum is not None and maximum is not None and minimum > maximum:
            self.fail(field, f"{field} has min greater than max ({minimum} vs {maximum}).")
        for name in ("nominal", "cad"):
            value_here = parsed[name]
            if value_here is None:
                continue
            if minimum is not None and value_here < minimum:
                self.fail(field, f"{field}.{name} is below the declared minimum.")
            if maximum is not None and value_here > maximum:
                self.fail(field, f"{field}.{name} is above the declared maximum.")
        return Dimension(
            key=key,
            unit=unit,
            nominal=parsed["nominal"],
            minimum=parsed["min"],
            maximum=parsed["max"],
            cad=parsed["cad"],
            cad_policy=policy,
        )

    def dimensions(self, value: Any, field: str) -> Mapping[str, Dimension]:
        if not isinstance(value, Mapping):
            self.fail(field, f"{field} must be a JSON object.")
        unknown = sorted(set(value) - ALL_DIMENSION_KEYS)
        if unknown:
            self.fail(field, f"{field} contains unknown dimension(s): {', '.join(unknown)}.")
        return {
            key: self.dimension(key, value[key], f"{field}.{key}") for key in sorted(value)
        }

    def lengths(self, value: Any) -> tuple[LengthOption, ...]:
        if not isinstance(value, list) or not value:
            self.fail("lengths", "lengths must be a non-empty array.")
        options: list[LengthOption] = []
        seen: set[int] = set()
        for index, entry in enumerate(value):
            field = f"lengths[{index}]"
            entry = self.mapping(
                entry,
                field,
                allowed={
                    "length",
                    "thread_coverage",
                    "threaded_length",
                    "variants",
                    "dimensions",
                },
                required={"length", "thread_coverage"},
            )
            try:
                length_um = parse_length_um(entry["length"], field=f"{field}.length")
            except QuantityError as exc:
                self.fail(f"{field}.length", str(exc))
            if length_um in seen:
                self.fail(field, f"{field} duplicates the nominal length {length_um} µm.")
            seen.add(length_um)
            raw_coverages = entry["thread_coverage"]
            if not isinstance(raw_coverages, list) or not raw_coverages:
                self.fail(f"{field}.thread_coverage", "thread_coverage must be a non-empty array.")
            coverages = frozenset(
                self.enum(raw, ThreadCoverage, f"{field}.thread_coverage")
                for raw in raw_coverages
            )
            threaded = entry.get("threaded_length")
            if threaded is None:
                if ThreadCoverage.PARTIAL in coverages:
                    self.fail(
                        f"{field}.threaded_length",
                        "partial threading requires an explicit threaded_length from the dataset.",
                    )
                partial_um = None
            else:
                if ThreadCoverage.PARTIAL not in coverages:
                    self.fail(
                        f"{field}.threaded_length",
                        "threaded_length is only meaningful when 'partial' coverage is declared.",
                    )
                try:
                    partial_um = parse_length_um(threaded, field=f"{field}.threaded_length")
                except QuantityError as exc:
                    self.fail(f"{field}.threaded_length", str(exc))
                if partial_um >= length_um:
                    self.fail(
                        f"{field}.threaded_length",
                        "threaded_length must be shorter than the nominal length.",
                    )
            variants = None
            if "variants" in entry:
                variants = frozenset(
                    self.variant_reference(raw, f"{field}.variants[{position}]")
                    for position, raw in enumerate(entry["variants"])
                )
                if not variants:
                    self.fail(f"{field}.variants", "variants must not be empty.")
            dimensions = None
            if "dimensions" in entry:
                dimensions = self.dimensions(entry["dimensions"], f"{field}.dimensions")
                if not dimensions:
                    self.fail(f"{field}.dimensions", "dimensions must not be empty.")
            options.append(
                LengthOption(
                    length_um=length_um,
                    coverages=coverages,
                    partial_thread_length_um=partial_um,
                    variants=variants,
                    dimensions=dimensions,
                )
            )
        return tuple(options)

    # -- variants ---------------------------------------------------------

    def variant(self, value: Any, field: str) -> Variant:
        if not isinstance(value, Mapping):
            self.fail(field, f"{field} must be a JSON object.")
        if self.category is ComponentCategory.HEADED_FASTENER:
            value = self.mapping(value, field, allowed={"head", "drive"}, required={"head", "drive"})
            head = self.enum(value["head"], HeadGeometry, f"{field}.head")
            drive = self.enum(value["drive"], DriveType, f"{field}.drive")
            if drive not in HEAD_DRIVE_COMPATIBILITY[head]:
                self.fail(field, f"head {head.value!r} cannot carry drive {drive.value!r}.")
            return Variant(head=head, drive=drive)
        if self.category is ComponentCategory.SET_SCREW:
            value = self.mapping(value, field, allowed={"point", "drive"}, required={"point", "drive"})
            point = self.enum(value["point"], PointGeometry, f"{field}.point")
            drive = self.enum(value["drive"], DriveType, f"{field}.drive")
            if drive not in SET_SCREW_DRIVES:
                self.fail(field, f"drive {drive.value!r} is not supported for set screws.")
            return Variant(point=point, drive=drive)
        if self.category is ComponentCategory.NUT:
            value = self.mapping(value, field, allowed={"geometry"}, required={"geometry"})
            return Variant(
                nut_geometry=self.enum(value["geometry"], NutGeometry, f"{field}.geometry")
            )
        value = self.mapping(value, field, allowed={"geometry", "form"}, required={"geometry"})
        form = value.get("form")
        if form is not None:
            form = self.text(form, f"{field}.form", max_length=8)
            if not form.isalnum():
                self.fail(f"{field}.form", "form must be a short alphanumeric identifier.")
        return Variant(
            washer_geometry=self.enum(value["geometry"], WasherGeometry, f"{field}.geometry"),
            form=form,
        )

    def variant_reference(self, value: Any, field: str) -> Variant:
        variant = self.variant(value, field)
        if variant not in self.variants:
            self.fail(field, f"{field} references a variant the dataset does not declare.")
        return variant

    # -- other sections ---------------------------------------------------

    def rules(self, value: Any | None) -> Rules:
        requires_length = self.category in (
            ComponentCategory.HEADED_FASTENER,
            ComponentCategory.SET_SCREW,
        )
        if value is None:
            if requires_length:
                self.fail("rules", "rules are required for this category.")
            return Rules(None, frozenset(), None, None)
        value = self.mapping(
            value,
            "rules",
            allowed={
                "length_reference",
                "thread_coverage",
                "partial_thread_length_source",
                "length_availability_source",
            },
            required=(
                {
                    "length_reference",
                    "thread_coverage",
                    "partial_thread_length_source",
                    "length_availability_source",
                }
                if requires_length
                else set()
            ),
        )
        if not requires_length:
            if value:
                self.fail("rules", "nuts and washers have no length or thread-coverage rules.")
            return Rules(None, frozenset(), None, None)

        raw_reference = value["length_reference"]
        if raw_reference not in LENGTH_REFERENCE_VALUES:
            self.fail(
                "rules.length_reference",
                f"rules.length_reference must be one of: {', '.join(sorted(LENGTH_REFERENCE_VALUES))}.",
            )
        reference = LengthReference(raw_reference)

        raw_coverages = value["thread_coverage"]
        if not isinstance(raw_coverages, list) or not raw_coverages:
            self.fail("rules.thread_coverage", "rules.thread_coverage must be a non-empty array.")
        coverages = frozenset(
            self.enum(raw, ThreadCoverage, "rules.thread_coverage") for raw in raw_coverages
        )
        if coverages != frozenset(self.declared_coverages):
            self.fail(
                "rules.thread_coverage",
                "rules.thread_coverage must match the coverages declared on the length entries "
                f"({sorted(c.value for c in self.declared_coverages)}).",
            )
        if value["partial_thread_length_source"] != "dataset":
            self.fail(
                "rules.partial_thread_length_source",
                "the only supported partial-thread source is 'dataset'.",
            )
        if value["length_availability_source"] != "dataset":
            self.fail(
                "rules.length_availability_source",
                "the only supported length source is 'dataset'.",
            )
        return Rules(reference, coverages, "dataset", "dataset")

    def provenance(self, value: Any) -> Provenance:
        value = self.mapping(
            value,
            "provenance",
            allowed={"source", "verification", "publication", "notes"},
            required={"source", "verification", "publication"},
        )
        source = self.mapping(
            value["source"],
            "provenance.source",
            allowed={"id", "description", "location"},
            required={"id", "description"},
        )
        source_id = self.text(source["id"], "provenance.source.id", max_length=100)
        source_description = self.text(
            source["description"], "provenance.source.description", max_length=500
        )
        location = source.get("location")
        if location is not None:
            location = self.text(location, "provenance.source.location", max_length=300)

        verification = self.mapping(
            value["verification"],
            "provenance.verification",
            allowed={"status", "date", "verifier"},
            required={"status"},
        )
        status = verification["status"]
        if status not in VERIFICATION_STATUSES:
            self.fail(
                "provenance.verification.status",
                f"verification status must be one of: {', '.join(sorted(VERIFICATION_STATUSES))}.",
            )
        verified_date = verification.get("date")
        verifier = verification.get("verifier")
        if verified_date is not None:
            verified_date = self.text(verified_date, "provenance.verification.date", max_length=10)
            try:
                date.fromisoformat(verified_date)
            except ValueError:
                self.fail(
                    "provenance.verification.date",
                    "verification date must be an ISO date (YYYY-MM-DD).",
                )
        if verifier is not None:
            verifier = self.text(verifier, "provenance.verification.verifier", max_length=100)
        if status == "verified" and (verified_date is None or verifier is None):
            self.fail(
                "provenance.verification",
                "a verified dataset must record both a verification date and a verifier.",
            )
        if status != "verified" and (verified_date is not None or verifier is not None):
            self.fail(
                "provenance.verification",
                "only a verified dataset may record a verification date and verifier.",
            )

        publication = self.mapping(
            value["publication"],
            "provenance.publication",
            allowed={"reuse_status", "notes", "catalogue_scope"},
            required={"reuse_status"},
        )
        reuse_status = publication["reuse_status"]
        if reuse_status not in REUSE_STATUSES:
            self.fail(
                "provenance.publication.reuse_status",
                f"reuse status must be one of: {', '.join(sorted(REUSE_STATUSES))}.",
            )
        catalogue_scope = publication.get("catalogue_scope", "test_only")
        if catalogue_scope not in CATALOGUE_SCOPES:
            self.fail(
                "provenance.publication.catalogue_scope",
                f"catalogue scope must be one of: {', '.join(sorted(CATALOGUE_SCOPES))}.",
            )
        reuse_notes = publication.get("notes")
        if reuse_notes is not None:
            reuse_notes = self.text(reuse_notes, "provenance.publication.notes", max_length=500)

        notes = value.get("notes", [])
        if not isinstance(notes, list) or any(not isinstance(note, str) for note in notes):
            self.fail("provenance.notes", "provenance.notes must be an array of strings.")
        return Provenance(
            source_id=source_id,
            source_description=source_description,
            verification_status=status,
            reuse_status=reuse_status,
            catalogue_scope=catalogue_scope,
            source_location=location,
            verification_date=verified_date,
            verifier=verifier,
            reuse_notes=reuse_notes,
            notes=tuple(note.strip() for note in notes),
        )

    # -- sizes ------------------------------------------------------------

    def size(self, value: Any, index: int) -> SizeSpec:
        field = f"sizes[{index}]"
        is_washer = self.category is ComponentCategory.WASHER
        has_lengths = self.category in (
            ComponentCategory.HEADED_FASTENER,
            ComponentCategory.SET_SCREW,
        )
        allowed = {"diameter", "dimensions", "variants", "variant_dimensions", "grade"}
        required = {"diameter", "dimensions"}
        if has_lengths:
            allowed.add("lengths")
            required.add("lengths")
        if not is_washer:
            allowed.add("pitch")
            required.add("pitch")
        value = self.mapping(value, field, allowed=allowed, required=required)

        try:
            diameter_um = parse_length_um(value["diameter"], field=f"{field}.diameter")
        except QuantityError as exc:
            self.fail(f"{field}.diameter", str(exc))
        pitch_um: int | None = None
        if not is_washer:
            try:
                pitch_um = parse_length_um(value["pitch"], field=f"{field}.pitch")
            except QuantityError as exc:
                self.fail(f"{field}.pitch", str(exc))
            if pitch_um >= diameter_um:
                self.fail(f"{field}.pitch", "pitch must be smaller than the nominal diameter.")

        common = self.dimensions(value["dimensions"], f"{field}.dimensions")

        variants: frozenset[Variant] | None = None
        if "variants" in value:
            variants = frozenset(
                self.variant_reference(raw, f"{field}.variants[{position}]")
                for position, raw in enumerate(value["variants"])
            )
            if not variants:
                self.fail(f"{field}.variants", "variants must not be empty.")

        grade = value.get("grade")
        if grade is not None:
            grade = self.text(grade, f"{field}.grade", max_length=4)
            if not GRADE_RE.fullmatch(grade):
                self.fail(f"{field}.grade", "grade must be a short product-grade identifier.")

        overrides: list[VariantOverride] = []
        seen_variants: set[tuple[tuple[str, str], ...]] = set()
        if "variant_dimensions" in value:
            if not isinstance(value["variant_dimensions"], list) or not value["variant_dimensions"]:
                self.fail(f"{field}.variant_dimensions", "variant_dimensions must be non-empty.")
            for position, raw in enumerate(value["variant_dimensions"]):
                entry_field = f"{field}.variant_dimensions[{position}]"
                entry = self.mapping(
                    raw, entry_field, allowed={"variant", "dimensions"}, required={"variant", "dimensions"}
                )
                variant = self.variant_reference(entry["variant"], f"{entry_field}.variant")
                if variant.identity in seen_variants:
                    self.fail(entry_field, "duplicate variant override.")
                seen_variants.add(variant.identity)
                dimensions = self.dimensions(entry["dimensions"], f"{entry_field}.dimensions")
                if not dimensions:
                    self.fail(f"{entry_field}.dimensions", "dimensions must not be empty.")
                overrides.append(VariantOverride(variant=variant, dimensions=dimensions))

        lengths: tuple[LengthOption, ...] = ()
        if has_lengths:
            lengths = self.lengths(value["lengths"])
            for option in lengths:
                self.declared_coverages.update(option.coverages)

        applicable = variants if variants is not None else frozenset(self.variants)
        self.validate_composition(field, common, overrides, lengths, applicable)

        if is_washer:
            hole = self.select_for_validation(common["hole_diameter"], self.limit_policy)
            external = self.select_for_validation(common["external_diameter"], self.limit_policy)
            if hole is not None and external is not None:
                if hole >= external:
                    self.fail(
                        field,
                        "washer hole diameter must be smaller than the external diameter.",
                    )
                if hole <= diameter_um:
                    self.fail(
                        field,
                        "washer hole diameter must be larger than the associated fastener diameter.",
                    )
        if self.category is ComponentCategory.NUT:
            if any(v.nut_geometry is NutGeometry.FLANGED for v in applicable):
                flange = common.get("flange_diameter")
                thickness = common.get("flange_thickness")
                angle = common.get("flange_upper_angle_deg")
                across_flats = common.get("width_across_flats")
                nut_height = common.get("nut_height")
                if flange is not None and across_flats is not None:
                    flange_value = self.select_for_validation(flange, self.limit_policy)
                    flats_value = self.select_for_validation(across_flats, self.limit_policy)
                    if (
                        flange_value is not None
                        and flats_value is not None
                        and flange_value <= 2.0 * flats_value / math.sqrt(3.0)
                    ):
                        self.fail(field, "flange_diameter must enclose the ideal hexagon corners.")
                if thickness is None or angle is None:
                    self.fail(field, "flanged nuts require flange_thickness and flange_upper_angle_deg.")
                else:
                    thickness_value = self.select_for_validation(thickness, self.limit_policy)
                    angle_value = self.select_for_validation(angle, self.limit_policy)
                    height_value = (
                        self.select_for_validation(nut_height, self.limit_policy)
                        if nut_height is not None
                        else None
                    )
                    if (
                        thickness_value is not None
                        and height_value is not None
                        and not (0 < thickness_value < height_value)
                    ):
                        self.fail(field, "flange_thickness must be positive and smaller than nut_height.")
                    if angle_value is not None and not (0 <= angle_value <= 80_000):
                        self.fail(field, "flange_upper_angle_deg must be between 0 and 80 degrees.")

        if self.category is ComponentCategory.HEADED_FASTENER:
            self.validate_hex_geometry(field, diameter_um, common, overrides, lengths, applicable)

        return SizeSpec(
            diameter_um=diameter_um,
            pitch_um=pitch_um,
            dimensions=common,
            variant_overrides=tuple(overrides),
            lengths=lengths,
            variants=variants,
            grade=grade,
        )

    def select_for_validation(
        self, dimension: Dimension, dataset_policy: str | None
    ) -> int | None:
        """Best-effort value for structural checks; resolution applies the real policy.

        Returns ``None`` when no value is determinable; resolution then fails with
        ``missing_modelling_decision`` instead of inventing one.
        """

        if dimension.cad is not None:
            return dimension.cad
        if dimension.nominal is not None:
            return dimension.nominal
        policy = dimension.cad_policy or dataset_policy
        if (
            policy == "midpoint"
            and dimension.minimum is not None
            and dimension.maximum is not None
        ):
            return (dimension.minimum + dimension.maximum) // 2
        if policy == "minimum" and dimension.minimum is not None:
            return dimension.minimum
        if policy == "maximum" and dimension.maximum is not None:
            return dimension.maximum
        if dimension.minimum is not None:
            return dimension.minimum
        if dimension.maximum is not None:
            return dimension.maximum
        return None

    def validate_composition(
        self,
        size_field: str,
        common: Mapping[str, Dimension],
        overrides: list[VariantOverride],
        lengths: tuple[LengthOption, ...],
        applicable: frozenset[Variant],
    ) -> None:
        override_by_variant = {override.variant: override for override in overrides}

        for variant in sorted(applicable, key=lambda item: item.identity):
            label = variant.label
            allowed = allowed_dimension_keys(self.category, variant)
            forbidden = sorted(set(common) - allowed)
            if forbidden:
                self.fail(
                    size_field,
                    f"dimension(s) {', '.join(forbidden)} do not apply to variant {label!r} "
                    "and must move to variant_dimensions.",
                )
            override = override_by_variant.get(variant)
            if override is not None:
                forbidden_override = sorted(set(override.dimensions) - allowed)
                if forbidden_override:
                    self.fail(
                        size_field,
                        f"variant override for {label!r} contains dimension(s) that do not "
                        f"apply: {', '.join(forbidden_override)}.",
                    )
            effective = dict(common)
            if override is not None:
                effective.update(override.dimensions)
            missing = sorted(required_dimension_keys(self.category, variant) - set(effective))
            if missing:
                self.fail(
                    size_field,
                    f"variant {label!r} is missing required dimension(s): {', '.join(missing)}.",
                )

        for override in overrides:
            if override.variant not in applicable:
                self.fail(
                    size_field,
                    f"variant override {override.variant.label!r} applies to a variant this "
                    "size does not declare.",
                )

        for option in lengths:
            length_variants = option.variants if option.variants is not None else applicable
            outside = sorted(
                variant.label for variant in length_variants if variant not in applicable
            )
            if outside:
                self.fail(
                    size_field,
                    f"length {option.length_um} declares variant(s) outside this size: "
                    f"{', '.join(outside)}.",
                )
            if option.dimensions:
                for variant in sorted(length_variants, key=lambda item: item.identity):
                    override = override_by_variant.get(variant)
                    if override is not None:
                        duplicate = sorted(
                            set(override.dimensions) & set(option.dimensions)
                        )
                        if duplicate:
                            self.fail(
                                size_field,
                                "ambiguous override: dimension(s) "
                                f"{', '.join(duplicate)} are defined at both variant and length "
                                f"level for {variant.label!r}.",
                            )
                    allowed = allowed_dimension_keys(self.category, variant)
                    forbidden = sorted(set(option.dimensions) - allowed)
                    if forbidden:
                        self.fail(
                            size_field,
                            f"length {option.length_um} override contains dimension(s) that do "
                            f"not apply to variant {variant.label!r}: {', '.join(forbidden)}.",
                        )
                    effective = dict(common)
                    if override is not None:
                        effective.update(override.dimensions)
                    effective.update(option.dimensions)
                    missing = sorted(
                        required_dimension_keys(self.category, variant) - set(effective)
                    )
                    if missing:
                        self.fail(
                            size_field,
                            f"variant {variant.label!r} at length {option.length_um} is missing "
                            f"required dimension(s): {', '.join(missing)}.",
                        )

    def validate_hex_geometry(
        self,
        size_field: str,
        diameter_um: int,
        common: Mapping[str, Dimension],
        overrides: list[VariantOverride],
        lengths: tuple[LengthOption, ...],
        applicable: frozenset[Variant],
    ) -> None:
        """Structural checks for the hexagonal-head geometric dimensions (1.2).

        These checks are deliberately limited to relationships that are
        unambiguous from the declared numbers. Value selection (nominal, CAD
        override or limit policy) is still performed by the resolver; when a
        declared range has no modelling decision yet, the dependent check is
        skipped and resolution fails later with ``missing_modelling_decision``
        instead of the parser inventing a value.
        """

        override_by_variant = {override.variant: override for override in overrides}
        for variant in sorted(applicable, key=lambda item: item.identity):
            if variant.head not in HEX_HEADS:
                continue
            base = dict(common)
            override = override_by_variant.get(variant)
            if override is not None:
                base.update(override.dimensions)
            options = [
                option
                for option in lengths
                if option.variants is None or variant in option.variants
            ]
            requires_shank = any(
                ThreadCoverage.PARTIAL in option.coverages for option in options
            )
            combinations: list[tuple[LengthOption | None, dict[str, Dimension]]] = [
                (None, base)
            ]
            for option in options:
                effective = dict(base)
                if option.dimensions:
                    effective.update(option.dimensions)
                combinations.append((option, effective))
            for option, effective in combinations:
                self._validate_hex_dimensions(
                    size_field,
                    diameter_um,
                    variant,
                    effective,
                    option,
                    requires_shank,
                    min((entry.length_um for entry in options), default=None),
                )

    def _selected_dimension(
        self, dimensions: Mapping[str, Dimension], key: str
    ) -> int | None:
        dimension = dimensions.get(key)
        if dimension is None:
            return None
        return self.select_for_validation(dimension, self.limit_policy)

    def _validate_hex_dimensions(
        self,
        size_field: str,
        diameter_um: int,
        variant: Variant,
        dimensions: Mapping[str, Dimension],
        option: LengthOption | None,
        requires_shank: bool,
        minimum_length_um: int | None,
    ) -> None:
        label = variant.label
        where = f"variant {label!r}"
        if option is not None:
            where += f" at length {option.length_um} Âµm"

        def fail(key: str, message: str) -> NoReturn:
            self.fail(f"{size_field}.dimensions.{key}", f"{where}: {message}")

        across_flats = self._selected_dimension(dimensions, "width_across_flats")
        head_height = self._selected_dimension(dimensions, "head_height")
        if across_flats is None or head_height is None:
            # Required-dimension checks run separately; a declared range without
            # a determinable value is a resolution-time decision, not a syntax
            # error.
            return

        flange_diameter = self._selected_dimension(dimensions, "flange_diameter")
        flange_thickness = self._selected_dimension(dimensions, "flange_thickness")
        flange_upper_angle = self._selected_dimension(dimensions, "flange_upper_angle_deg")
        if variant.head is HeadGeometry.FLANGED_HEX:
            if flange_diameter is None or flange_thickness is None:
                fail(
                    "flange_diameter",
                    "flanged_hex requires flange_diameter and flange_thickness.",
                )
            else:
                ideal_corner = 2.0 * across_flats / math.sqrt(3.0)
                if flange_diameter <= ideal_corner:
                    fail(
                        "flange_diameter",
                        "the flange must enclose the ideal hexagon corner diameter.",
                    )
                if (
                    flange_diameter <= diameter_um
                    or flange_thickness <= 0
                    or flange_thickness >= head_height
                ):
                    fail(
                        "flange_thickness",
                        "flange dimensions must be positive and flange_thickness must be smaller than head_height.",
                    )
                if flange_upper_angle is None:
                    fail(
                        "flange_upper_angle_deg",
                        "flanged_hex requires an explicit flange_upper_angle_deg.",
                    )
                elif not (0 <= flange_upper_angle <= 80_000):
                    fail(
                        "flange_upper_angle_deg",
                        "flange_upper_angle_deg must be between 0 and 80 degrees.",
                    )
        elif flange_diameter is not None or flange_thickness is not None:
            fail(
                "flange_diameter",
                "flange dimensions are valid only for flanged_hex heads.",
            )

        bearing_diameter = self._selected_dimension(dimensions, "bearing_face_diameter")
        bearing_height = self._selected_dimension(dimensions, "bearing_face_height")
        if (bearing_diameter is None) != (bearing_height is None):
            fail(
                "bearing_face_diameter",
                "bearing_face_diameter and bearing_face_height must be declared together.",
            )
        if bearing_diameter is not None and bearing_height is not None:
            if bearing_diameter >= across_flats:
                fail(
                    "bearing_face_diameter",
                    "the circular bearing face must be smaller than width_across_flats.",
                )
            if bearing_diameter <= diameter_um:
                fail(
                    "bearing_face_diameter",
                    "the bearing face must be larger than the nominal body diameter.",
                )
            if bearing_height >= head_height:
                fail(
                    "bearing_face_height",
                    "the bearing feature height must be smaller than head_height.",
                )

        shank = self._selected_dimension(dimensions, "shank_diameter")
        if requires_shank and shank is None:
            fail(
                "shank_diameter",
                "partial threading requires an explicit unthreaded shank diameter.",
            )
        if shank is not None and shank <= 0:
            fail(
                "shank_diameter",
                "shank_diameter must be positive.",
            )
        if shank is not None:
            shank_fit_limit = (
                bearing_diameter if bearing_diameter is not None else across_flats
            )
            if shank > shank_fit_limit:
                fail(
                    "shank_diameter",
                    "the unthreaded shank must fit inside the bearing face or head width.",
                )

        if option is not None:
            declared_length = option.length_um
        else:
            declared_length = minimum_length_um

        transition_radius = self._selected_dimension(dimensions, "transition_radius")
        envelope = self._selected_dimension(dimensions, "transition_envelope_diameter")
        if envelope is not None and transition_radius is None:
            fail(
                "transition_envelope_diameter",
                "a transition envelope requires a transition_radius.",
            )
        if transition_radius is not None:
            outer_um = max(diameter_um, shank or diameter_um) + 2 * transition_radius
            limit = bearing_diameter if bearing_diameter is not None else across_flats
            if declared_length is not None and transition_radius >= declared_length:
                fail(
                    "transition_radius",
                    "the transition radius must be shorter than the nominal length.",
                )
            if (
                option is not None
                and ThreadCoverage.PARTIAL in option.coverages
                and option.partial_thread_length_um is not None
                and option.partial_thread_length_um
                > option.length_um - transition_radius
            ):
                fail(
                    "transition_radius",
                    "the unthreaded shank is shorter than the under-head transition radius.",
                )
            if outer_um > limit:
                fail(
                    "transition_radius",
                    "the under-head transition would exceed the bearing face or head width.",
                )
            if envelope is not None:
                base_diameter = max(diameter_um, shank or diameter_um)
                if envelope < base_diameter:
                    fail(
                        "transition_envelope_diameter",
                        "the transition envelope must not be smaller than the body diameter.",
                    )
                if envelope > limit:
                    fail(
                        "transition_envelope_diameter",
                        "the transition envelope must not exceed the bearing face or head width.",
                    )
                if outer_um > envelope:
                    fail(
                        "transition_radius",
                        "the under-head transition exceeds the declared transition envelope.",
                    )

        chamfer_mdeg = self._selected_dimension(dimensions, "head_chamfer_angle_deg")
        if chamfer_mdeg is not None:
            angle_deg = chamfer_mdeg / 1000.0
            if not (0 < angle_deg < 90):
                fail(
                    "head_chamfer_angle_deg",
                    "the head chamfer angle must be strictly between 0 and 90 degrees "
                    "from the head top plane.",
                )
            ideal_corner_um = 2 * across_flats / math.sqrt(3)
            depth_um = (ideal_corner_um - across_flats) / 2 * math.tan(
                math.radians(angle_deg)
            )
            available_um = head_height - (bearing_height or 0)
            if depth_um <= 0 or depth_um >= available_um:
                fail(
                    "head_chamfer_angle_deg",
                    "the requested head chamfer does not fit the available head height.",
                )

        end_length = self._selected_dimension(dimensions, "end_chamfer_length")
        end_mdeg = self._selected_dimension(dimensions, "end_chamfer_angle_deg")
        if (end_length is None) != (end_mdeg is None):
            fail(
                "end_chamfer_length",
                "end_chamfer_length and end_chamfer_angle_deg must be declared together.",
            )
        if end_length is not None and end_mdeg is not None:
            angle_deg = end_mdeg / 1000.0
            if not (0 < angle_deg < 90):
                fail(
                    "end_chamfer_angle_deg",
        "drive_end_chamfer_angle_deg",
        "cup_angle_deg",
                    "the end chamfer angle must be strictly between 0 and 90 degrees "
                    "from the fastener axis.",
                )
            if declared_length is None or end_length >= declared_length:
                fail(
                    "end_chamfer_length",
                    "the end chamfer must be shorter than every declared nominal length.",
                )
            if (
                option is not None
                and ThreadCoverage.PARTIAL in option.coverages
                and option.partial_thread_length_um is not None
                and end_length >= option.partial_thread_length_um
            ):
                fail(
                    "end_chamfer_length",
                    "the end chamfer must fit inside the nominal threaded region.",
                )
            tip_um = diameter_um - 2 * end_length * math.tan(math.radians(angle_deg))
            if tip_um <= 0:
                fail(
                    "end_chamfer_length",
                    "the end chamfer removes the whole body diameter before the tip.",
                )

    # -- top level --------------------------------------------------------

    def parse(self) -> Dataset:
        version = self.data.get("schema_version")
        if version not in SUPPORTED_SCHEMA_VERSIONS:
            self.fail(
                "schema_version",
                f"unsupported schema_version {version!r}; supported: "
                f"{', '.join(sorted(SUPPORTED_SCHEMA_VERSIONS))} "
                "(versions 1.0 and 1.1 were never used for production data and are not accepted).",
            )
        data = self.mapping(
            self.data,
            "dataset",
            allowed={
                "schema_version",
                "dataset_id",
                "dataset_revision",
                "standard",
                "category",
                "units",
                "thread",
                "product_grade",
                "variants",
                "sizes",
                "rules",
                "modelling",
                "provenance",
            },
            required={
                "schema_version",
                "dataset_id",
                "dataset_revision",
                "standard",
                "category",
                "units",
                "variants",
                "sizes",
                "provenance",
            },
        )

        dataset_id = self.text(data["dataset_id"], "dataset_id", max_length=64)
        if not dataset_id.isascii() or dataset_id != dataset_id.lower():
            self.fail("dataset_id", "dataset_id must be lower-case ASCII.")
        self.dataset_id = dataset_id
        revision = self.text(data["dataset_revision"], "dataset_revision", max_length=32)

        self.category = self.enum(data["category"], ComponentCategory, "category")

        units = data["units"]
        if units not in SUPPORTED_UNITS:
            self.fail("units", f"units must be 'mm'; got {units!r}.")

        product_grade = data.get("product_grade")
        if product_grade is not None:
            product_grade = self.text(product_grade, "product_grade", max_length=4)
            if not GRADE_RE.fullmatch(product_grade):
                self.fail("product_grade", "product_grade must be a short product-grade identifier.")

        modelling = data.get("modelling")
        limit_policy = None
        if modelling is not None:
            modelling = self.mapping(
                modelling, "modelling", allowed={"limit_policy"}, required={"limit_policy"}
            )
            limit_policy = modelling["limit_policy"]
            if limit_policy not in CAD_POLICIES:
                self.fail(
                    "modelling.limit_policy",
                    f"limit_policy must be one of: {', '.join(sorted(CAD_POLICIES))}.",
                )
        self.limit_policy = limit_policy

        variants_raw = data["variants"]
        if not isinstance(variants_raw, list) or not variants_raw:
            self.fail("variants", "variants must be a non-empty array.")
        variants = tuple(self.variant(raw, f"variants[{index}]") for index, raw in enumerate(variants_raw))
        identities = [variant.identity for variant in variants]
        if len(set(identities)) != len(identities):
            self.fail("variants", "variants must not repeat the same classification combination.")
        self.variants = variants

        thread = data.get("thread")
        if self.category is ComponentCategory.WASHER:
            if thread is not None:
                self.fail("thread", "washers carry no thread; remove the thread object.")
            thread_series = None
            thread_direction = None
            tolerance_class = None
        else:
            thread = self.mapping(
                thread,
                "thread",
                allowed={"series", "direction", "tolerance_class"},
                required={"series", "direction"},
            )
            if thread["series"] not in THREAD_SERIES:
                self.fail("thread.series", "only metric threads are supported.")
            thread_series = "metric"
            if thread["direction"] != ThreadDirection.RIGHT.value:
                self.fail("thread.direction", "only right-hand threads are supported.")
            thread_direction = ThreadDirection.RIGHT
            tolerance_class = thread.get("tolerance_class")
            if tolerance_class is not None:
                tolerance_class = self.text(
                    tolerance_class, "thread.tolerance_class", max_length=8
                )
                if not TOLERANCE_CLASS_RE.fullmatch(tolerance_class):
                    self.fail(
                        "thread.tolerance_class",
                        "tolerance_class must be 2-8 alphanumeric characters containing a digit "
                        "and a letter (for example '6g' or '6H').",
                    )

        self.declared_coverages: set[ThreadCoverage] = set()
        sizes_raw = data["sizes"]
        if not isinstance(sizes_raw, list) or not sizes_raw:
            self.fail("sizes", "sizes must be a non-empty array.")
        sizes = tuple(self.size(raw, index) for index, raw in enumerate(sizes_raw))
        counts: dict[tuple[int, int | None], int] = {}
        for size in sizes:
            counts[(size.diameter_um, size.pitch_um)] = (
                counts.get((size.diameter_um, size.pitch_um), 0) + 1
            )
        duplicates = [
            f"{diameter} µm / {pitch} µm"
            for (diameter, pitch), count in counts.items()
            if count > 1
        ]
        if duplicates:
            self.fail("sizes", "duplicate nominal size combinations: " + "; ".join(duplicates) + ".")

        rules = self.rules(data.get("rules"))
        provenance = self.provenance(data["provenance"])

        standard_raw = self.mapping(
            data["standard"],
            "standard",
            allowed={"system", "number", "part", "edition", "form"},
            required={"system", "number", "edition"},
        )
        try:
            standard = StandardIdentity(
                system=standard_raw["system"],
                number=standard_raw["number"],
                part=standard_raw.get("part"),
                edition=standard_raw["edition"],
                form=standard_raw.get("form"),
                dataset_id=dataset_id,
                schema_version=version,
                dataset_revision=revision,
            )
        except (StandardIdentityError, TypeError) as exc:
            self.fail("standard", f"standard identity is invalid: {exc}")

        dataset = Dataset(
            standard=standard,
            category=self.category,
            variants=variants,
            thread_series=thread_series,
            thread_direction=thread_direction,
            thread_tolerance_class=tolerance_class,
            product_grade=product_grade,
            sizes=sizes,
            rules=rules,
            modelling_limit_policy=limit_policy,
            provenance=provenance,
        )
        if dataset.catalogue_scope == "production" and not dataset.production_supported:
            self.fail(
                "provenance.publication.catalogue_scope",
                "catalogue_scope 'production' requires an independently production-eligible dataset.",
            )
        return dataset


def dataset_from_mapping(data: Mapping[str, Any], *, origin: str = "<memory>") -> Dataset:
    """Parse and validate one dataset mapping."""

    if not isinstance(data, Mapping):
        raise DatasetValidationError(
            "A dataset must be a JSON object.", field="dataset", details={"origin": origin}
        )
    return _Parser(data, origin).parse()


def load_dataset_file(path: Path | str) -> Dataset:
    """Load one dataset file, reporting JSON syntax errors with the file path."""

    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise DatasetValidationError(
            f"Dataset file could not be read: {exc.strerror or exc}.",
            details={"origin": str(source)},
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetValidationError(
            f"Dataset file is not valid JSON (line {exc.lineno}, column {exc.colno}).",
            details={"origin": str(source)},
        ) from exc
    return dataset_from_mapping(data, origin=str(source))
