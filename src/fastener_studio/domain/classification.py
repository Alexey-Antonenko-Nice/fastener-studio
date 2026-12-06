"""Component classification and the user selection model.

Classification uses stable machine-readable identifiers (lower snake case) that
never depend on UI labels or localization. The selection model is what a user
asks for; it is deliberately independent of the resolved geometry model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Iterable, TypeVar

from .errors import SelectionError
from .standards import StandardIdentityError, StandardPreference
from .units import MAX_LENGTH_UM

_EnumT = TypeVar("_EnumT", bound=StrEnum)


class ComponentCategory(StrEnum):
    HEADED_FASTENER = "headed_fastener"
    SET_SCREW = "set_screw"
    NUT = "nut"
    WASHER = "washer"


class HeadGeometry(StrEnum):
    HEX = "hex"
    CYLINDRICAL = "cylindrical"
    CHEESE = "cheese"
    LOW_CYLINDRICAL = "low_cylindrical"
    COUNTERSUNK = "countersunk"
    RAISED_COUNTERSUNK = "raised_countersunk"
    FLANGED_HEX = "flanged_hex"
    BUTTON = "button"
    FLANGED_BUTTON = "flanged_button"
    PAN = "pan"


class DriveType(StrEnum):
    EXTERNAL_HEX = "external_hex"
    INTERNAL_HEX = "internal_hex"
    SLOTTED = "slotted"
    PHILLIPS = "phillips"
    POZIDRIV = "pozidriv"
    HEXALOBULAR = "hexalobular"


class PointGeometry(StrEnum):
    FLAT = "flat"
    CONE = "cone"
    DOG = "dog"
    CUP = "cup"


class NutGeometry(StrEnum):
    HEX = "hex"
    THIN_HEX = "thin_hex"
    NYLON_INSERT_LOCK = "nylon_insert_lock"
    ALL_METAL_LOCK = "all_metal_lock"
    FLANGED = "flanged"
    CAP = "cap"
    COUPLING = "coupling"
    WING = "wing"
    WELD = "weld"


class WasherGeometry(StrEnum):
    FLAT = "flat"
    SMALL_FLAT = "small_flat"
    LARGE_FLAT = "large_flat"
    SPLIT_SPRING = "split_spring"
    CONICAL_SPRING = "conical_spring"
    TOOTHED = "toothed"


class ThreadCoverage(StrEnum):
    FULL = "full"
    PARTIAL = "partial"


class ThreadDirection(StrEnum):
    RIGHT = "right"


class LengthReference(StrEnum):
    FROM_BEARING_FACE = "from_bearing_face"
    INCLUDING_HEAD = "including_head"
    OVERALL = "overall"
    STANDARD_DEFINED = "standard_defined"


#: Conservative engineering default: which drives are physically possible for a
#: head geometry. Datasets still declare their own pairs; a pair absent here is
#: rejected outright, and a pair present here is not a claim that a standard
#: exists. Cheese and cylindrical heads are separate geometries on purpose.
HEAD_DRIVE_COMPATIBILITY: dict[HeadGeometry, frozenset[DriveType]] = {
    HeadGeometry.HEX: frozenset({DriveType.EXTERNAL_HEX}),
    HeadGeometry.FLANGED_HEX: frozenset({DriveType.EXTERNAL_HEX}),
    HeadGeometry.CYLINDRICAL: frozenset({DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}),
    HeadGeometry.LOW_CYLINDRICAL: frozenset({DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}),
    HeadGeometry.CHEESE: frozenset({DriveType.SLOTTED}),
    HeadGeometry.COUNTERSUNK: frozenset(
        {
            DriveType.INTERNAL_HEX,
            DriveType.SLOTTED,
            DriveType.PHILLIPS,
            DriveType.POZIDRIV,
            DriveType.HEXALOBULAR,
        }
    ),
    HeadGeometry.RAISED_COUNTERSUNK: frozenset(
        {DriveType.SLOTTED, DriveType.PHILLIPS, DriveType.POZIDRIV}
    ),
    HeadGeometry.BUTTON: frozenset({DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}),
    HeadGeometry.FLANGED_BUTTON: frozenset({DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}),
    HeadGeometry.PAN: frozenset(
        {DriveType.SLOTTED, DriveType.PHILLIPS, DriveType.POZIDRIV, DriveType.HEXALOBULAR}
    ),
}

#: Set screws have no conventional head; these drives are possible for them.
SET_SCREW_DRIVES: frozenset[DriveType] = frozenset(
    {DriveType.SLOTTED, DriveType.INTERNAL_HEX, DriveType.HEXALOBULAR}
)


def _as_enum(value: Any, enum_type: type[_EnumT], field: str) -> _EnumT:
    if isinstance(value, enum_type):
        return value
    if isinstance(value, str):
        try:
            return enum_type(value)
        except ValueError as exc:
            allowed = ", ".join(member.value for member in enum_type)
            raise SelectionError(
                f"{field} is not a supported value: {value!r}. Allowed: {allowed}.",
                field=field,
            ) from exc
    raise SelectionError(f"{field} must be a string identifier.", field=field)


def _positive_um(value: Any, field: str) -> int:
    """Selection values are canonical integer micrometres, never floats."""

    if isinstance(value, bool) or not isinstance(value, int):
        raise SelectionError(
            f"{field} must be an integer number of micrometres "
            "(use units.parse_length_um for millimetre input).",
            field=field,
        )
    if value <= 0:
        raise SelectionError(f"{field} must be positive.", field=field)
    if value > MAX_LENGTH_UM:
        raise SelectionError(f"{field} exceeds the sanity bound of 100 m.", field=field)
    return value


def _preference(value: Any, field: str = "standard_preference") -> StandardPreference | None:
    if value is None:
        return None
    if isinstance(value, StandardPreference):
        return value
    if isinstance(value, dict):
        try:
            return StandardPreference(
                system=value["system"],
                number=value["number"],
                part=value.get("part"),
                edition=value.get("edition"),
                form=value.get("form"),
                dataset_id=value.get("dataset_id"),
            )
        except KeyError as exc:
            raise SelectionError(
                f"{field} requires 'system' and 'number'.", field=field
            ) from exc
        except StandardIdentityError as exc:
            raise SelectionError(str(exc), field=field) from exc
    raise SelectionError(
        f"{field} must be a StandardPreference, a mapping or None.", field=field
    )


def check_head_drive(head: HeadGeometry, drive: DriveType) -> None:
    allowed = HEAD_DRIVE_COMPATIBILITY[head]
    if drive not in allowed:
        raise SelectionError(
            f"Drive {drive.value!r} is not compatible with head {head.value!r}.",
            field="drive",
            details={"head": head.value, "allowed_drives": sorted(d.value for d in allowed)},
        )


def check_set_screw_drive(drive: DriveType) -> None:
    if drive not in SET_SCREW_DRIVES:
        raise SelectionError(
            f"Drive {drive.value!r} is not supported for set screws.",
            field="drive",
            details={"allowed_drives": sorted(d.value for d in SET_SCREW_DRIVES)},
        )


@dataclass(frozen=True, slots=True)
class HeadedSelection:
    """A user request for a bolt or screw."""

    head: HeadGeometry
    drive: DriveType
    diameter_um: int
    pitch_um: int
    length_um: int
    thread_coverage: ThreadCoverage
    standard_preference: StandardPreference | None = None
    threaded_length_um: int | None = None

    def __post_init__(self) -> None:
        head = _as_enum(self.head, HeadGeometry, "head")
        drive = _as_enum(self.drive, DriveType, "drive")
        coverage = _as_enum(self.thread_coverage, ThreadCoverage, "thread_coverage")
        object.__setattr__(self, "head", head)
        object.__setattr__(self, "drive", drive)
        object.__setattr__(self, "thread_coverage", coverage)
        object.__setattr__(self, "diameter_um", _positive_um(self.diameter_um, "diameter_um"))
        object.__setattr__(self, "pitch_um", _positive_um(self.pitch_um, "pitch_um"))
        object.__setattr__(self, "length_um", _positive_um(self.length_um, "length_um"))
        threaded_length = self.threaded_length_um
        if threaded_length is not None:
            threaded_length = _positive_um(threaded_length, "threaded_length_um")
            if coverage is not ThreadCoverage.PARTIAL:
                raise SelectionError(
                    "threaded_length_um is only valid with partial thread coverage.",
                    field="threaded_length_um",
                )
            if threaded_length >= self.length_um:
                raise SelectionError(
                    "threaded_length_um must be shorter than length_um.",
                    field="threaded_length_um",
                )
        object.__setattr__(self, "threaded_length_um", threaded_length)
        object.__setattr__(
            self, "standard_preference", _preference(self.standard_preference)
        )
        check_head_drive(head, drive)


@dataclass(frozen=True, slots=True)
class SetScrewSelection:
    """A user request for a set screw (no conventional head geometry)."""

    point: PointGeometry
    drive: DriveType
    diameter_um: int
    pitch_um: int
    length_um: int
    standard_preference: StandardPreference | None = None

    def __post_init__(self) -> None:
        point = _as_enum(self.point, PointGeometry, "point")
        drive = _as_enum(self.drive, DriveType, "drive")
        object.__setattr__(self, "point", point)
        object.__setattr__(self, "drive", drive)
        object.__setattr__(self, "diameter_um", _positive_um(self.diameter_um, "diameter_um"))
        object.__setattr__(self, "pitch_um", _positive_um(self.pitch_um, "pitch_um"))
        object.__setattr__(self, "length_um", _positive_um(self.length_um, "length_um"))
        object.__setattr__(
            self, "standard_preference", _preference(self.standard_preference)
        )
        check_set_screw_drive(drive)


@dataclass(frozen=True, slots=True)
class NutSelection:
    geometry: NutGeometry
    diameter_um: int
    pitch_um: int
    standard_preference: StandardPreference | None = None

    def __post_init__(self) -> None:
        geometry = _as_enum(self.geometry, NutGeometry, "geometry")
        object.__setattr__(self, "geometry", geometry)
        object.__setattr__(self, "diameter_um", _positive_um(self.diameter_um, "diameter_um"))
        object.__setattr__(self, "pitch_um", _positive_um(self.pitch_um, "pitch_um"))
        object.__setattr__(
            self, "standard_preference", _preference(self.standard_preference)
        )


@dataclass(frozen=True, slots=True)
class WasherSelection:
    """A washer request: associated fastener diameter, never a thread pitch."""

    geometry: WasherGeometry
    diameter_um: int
    form: str | None = None
    standard_preference: StandardPreference | None = None

    def __post_init__(self) -> None:
        geometry = _as_enum(self.geometry, WasherGeometry, "geometry")
        object.__setattr__(self, "geometry", geometry)
        object.__setattr__(self, "diameter_um", _positive_um(self.diameter_um, "diameter_um"))
        form = self.form.strip() if isinstance(self.form, str) else self.form
        if form is not None and (not form or len(form) > 8 or not form.isalnum()):
            raise SelectionError("form must be a short alphanumeric identifier.", field="form")
        object.__setattr__(self, "form", form)
        object.__setattr__(
            self, "standard_preference", _preference(self.standard_preference)
        )


AnySelection = HeadedSelection | SetScrewSelection | NutSelection | WasherSelection


def selection_category(selection: AnySelection) -> ComponentCategory:
    if isinstance(selection, HeadedSelection):
        return ComponentCategory.HEADED_FASTENER
    if isinstance(selection, SetScrewSelection):
        return ComponentCategory.SET_SCREW
    if isinstance(selection, NutSelection):
        return ComponentCategory.NUT
    if isinstance(selection, WasherSelection):
        return ComponentCategory.WASHER
    raise SelectionError(f"Unsupported selection type: {type(selection).__name__}.")


def selection_to_mapping(selection: AnySelection) -> dict[str, Any]:
    """Canonical JSON-safe view of a selection (integers and identifiers only)."""

    base: dict[str, Any] = {
        "category": selection_category(selection).value,
        "diameter_um": selection.diameter_um,
    }
    preference = selection.standard_preference
    if preference is not None:
        encoded = {"system": preference.system, "number": preference.number}
        if preference.part is not None:
            encoded["part"] = preference.part
        if preference.edition is not None:
            encoded["edition"] = preference.edition
        if preference.form is not None:
            encoded["form"] = preference.form
        if preference.dataset_id is not None:
            encoded["dataset_id"] = preference.dataset_id
        base["standard_preference"] = encoded
    if isinstance(selection, HeadedSelection):
        base.update(
            head=selection.head.value,
            drive=selection.drive.value,
            pitch_um=selection.pitch_um,
            length_um=selection.length_um,
            thread_coverage=selection.thread_coverage.value,
        )
        if selection.threaded_length_um is not None:
            base["threaded_length_um"] = selection.threaded_length_um
    elif isinstance(selection, SetScrewSelection):
        base.update(
            point=selection.point.value,
            drive=selection.drive.value,
            pitch_um=selection.pitch_um,
            length_um=selection.length_um,
        )
    elif isinstance(selection, NutSelection):
        base.update(
            geometry=selection.geometry.value,
            pitch_um=selection.pitch_um,
        )
    elif isinstance(selection, WasherSelection):
        base.update(geometry=selection.geometry.value, form=selection.form)
    return base


def all_categories() -> Iterable[ComponentCategory]:
    return tuple(ComponentCategory)
