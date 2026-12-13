"""Catalogue discovery, dependent options and public selection validation.

The API layer deals only in selections and availability. It never resolves
geometry itself and never imports CadQuery/OCP.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Iterable, Mapping

from ..domain.catalogue import Catalogue
from ..domain.classification import (
    ComponentCategory,
    DriveType,
    HeadGeometry,
    HeadedSelection,
    NutGeometry,
    NutSelection,
    PointGeometry,
    SetScrewSelection,
    ThreadCoverage,
    WasherGeometry,
    WasherSelection,
    selection_category,
    selection_to_mapping,
)
from ..domain.dataset import Dataset, SizeSpec, Variant
from ..domain.errors import ApiError, SelectionError
from ..domain.standards import StandardIdentity, StandardPreference, preference_sort_key
from ..domain.units import QuantityError, format_mm, parse_length_um

HEAD_DRIVE_SUPPORT: dict[HeadGeometry, frozenset[DriveType]] = {
    HeadGeometry.HEX: frozenset({DriveType.EXTERNAL_HEX}),
    HeadGeometry.FLANGED_HEX: frozenset({DriveType.EXTERNAL_HEX}),
    HeadGeometry.CYLINDRICAL: frozenset({DriveType.INTERNAL_HEX}),
    HeadGeometry.BUTTON: frozenset({DriveType.INTERNAL_HEX}),
    HeadGeometry.FLANGED_BUTTON: frozenset({DriveType.INTERNAL_HEX}),
    HeadGeometry.COUNTERSUNK: frozenset(
        {
            DriveType.SLOTTED,
            DriveType.PHILLIPS,
            DriveType.POZIDRIV,
            DriveType.INTERNAL_HEX,
            DriveType.HEXALOBULAR,
        }
    ),
}
SET_SCREW_SUPPORT: dict[PointGeometry, frozenset[DriveType]] = {
    point: frozenset({DriveType.INTERNAL_HEX, DriveType.SLOTTED})
    for point in PointGeometry
}
NUT_SUPPORT = frozenset({NutGeometry.HEX, NutGeometry.THIN_HEX, NutGeometry.FLANGED})
WASHER_SUPPORT = frozenset({WasherGeometry.FLAT, WasherGeometry.LARGE_FLAT})
THREAD_OPTIONS = ("simplified", "visual")
WASHER_OPTIONS = ("not_applicable",)


def _enum(value: Any, enum_type: type, field: str) -> Any:
    if isinstance(value, enum_type):
        return value
    if isinstance(value, str):
        try:
            return enum_type(value)
        except ValueError as exc:
            allowed = ", ".join(item.value for item in enum_type)
            raise ApiError(
                f"{field} is not supported; choose one of: {allowed}.",
                code="invalid_request",
                status=400,
                fields=[field],
            ) from exc
    raise ApiError(
        f"{field} must be a string identifier.",
        code="invalid_request",
        status=400,
        fields=[field],
    )


def _mm(value: Any, field: str) -> int:
    try:
        return parse_length_um(value, field=field)
    except QuantityError as exc:
        raise ApiError(str(exc), code="invalid_request", status=400, fields=[field]) from exc


def _standard_mapping(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ApiError("standard must be an object.", code="invalid_request", status=400, fields=["standard"])
    allowed = {"system", "number", "part", "edition", "form", "dataset_id"}
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ApiError(
            "Unknown standard field(s).",
            code="invalid_request",
            status=400,
            fields=[f"standard.{name}" for name in unknown],
        )
    if "system" not in value or "number" not in value:
        raise ApiError(
            "standard requires system and number.",
            code="invalid_request",
            status=400,
            fields=["standard"],
        )
    return dict(value)


def _preference(value: Any) -> StandardPreference | None:
    data = _standard_mapping(value)
    if data is None:
        return None
    try:
        return StandardPreference(**data)
    except (TypeError, ValueError) as exc:
        raise ApiError(str(exc), code="invalid_request", status=400, fields=["standard"]) from exc


def supported_variant(category: ComponentCategory, variant: Variant) -> bool:
    if category is ComponentCategory.HEADED_FASTENER:
        return (
            variant.head is not None
            and variant.drive is not None
            and variant.head in HEAD_DRIVE_SUPPORT
            and variant.drive in HEAD_DRIVE_SUPPORT[variant.head]
        )
    if category is ComponentCategory.SET_SCREW:
        return (
            variant.point is not None
            and variant.drive is not None
            and variant.point in SET_SCREW_SUPPORT
            and variant.drive in SET_SCREW_SUPPORT[variant.point]
        )
    if category is ComponentCategory.NUT:
        return variant.nut_geometry in NUT_SUPPORT
    if category is ComponentCategory.WASHER:
        return variant.washer_geometry in WASHER_SUPPORT
    return False


def _variant_fields(category: ComponentCategory, variant: Variant) -> dict[str, Any]:
    fields: dict[str, Any] = {"category": category.value}
    if category is ComponentCategory.HEADED_FASTENER:
        fields.update(head=variant.head.value, drive=variant.drive.value)
    elif category is ComponentCategory.SET_SCREW:
        fields.update(point=variant.point.value, drive=variant.drive.value)
    elif category is ComponentCategory.NUT:
        fields.update(nut_geometry=variant.nut_geometry.value)
    elif category is ComponentCategory.WASHER:
        fields.update(washer_geometry=variant.washer_geometry.value)
        if variant.form is not None:
            fields["form"] = variant.form
    return fields


def _family_key(category: ComponentCategory, variant: Variant) -> tuple[Any, ...]:
    return (
        category.value,
        variant.head.value if variant.head else None,
        variant.drive.value if variant.drive else None,
        variant.point.value if variant.point else None,
        variant.nut_geometry.value if variant.nut_geometry else None,
        variant.washer_geometry.value if variant.washer_geometry else None,
        variant.form,
    )


def _standard_payload(standard: StandardIdentity) -> dict[str, Any]:
    return {
        "designation": standard.designation,
        "system": standard.system,
        "number": standard.number,
        "part": standard.part,
        "edition": standard.edition,
        "form": standard.form,
        "dataset_id": standard.dataset_id,
        "dataset_revision": standard.dataset_revision,
    }


def _sizes_for(dataset: Dataset, variant: Variant) -> Iterable[SizeSpec]:
    for size in dataset.sizes:
        if size.applies_to(variant):
            yield size


def _lengths_for(size: SizeSpec, variant: Variant) -> Iterable[Any]:
    for length in size.lengths:
        if length.variants is None or variant in length.variants:
            yield length


def _eligible_datasets(catalogue: Catalogue, development: bool) -> tuple[Dataset, ...]:
    """Apply production eligibility to an already exposure-scoped catalogue.

    The public API supplies a catalogue already filtered by `Catalogue.exposed_for`.
    Direct internal/test callers may pass the full fixture catalogue for research.
    """

    if development:
        return tuple(catalogue)
    return tuple(dataset for dataset in catalogue if dataset.production_supported)


def _supported_datasets(catalogue: Catalogue, development: bool) -> tuple[Dataset, ...]:
    return tuple(
        dataset
        for dataset in _eligible_datasets(catalogue, development)
        if any(supported_variant(dataset.category, variant) for variant in dataset.variants)
    )


def _families(catalogue: Catalogue, development: bool) -> dict[tuple[Any, ...], dict[str, Any]]:
    families: dict[tuple[Any, ...], dict[str, Any]] = {}
    for dataset in _eligible_datasets(catalogue, development):
        for variant in dataset.variants:
            if not supported_variant(dataset.category, variant):
                continue
            key = _family_key(dataset.category, variant)
            family = families.setdefault(
                key,
                {
                    **_variant_fields(dataset.category, variant),
                    "standards": [],
                    "diameters_mm": set(),
                    "pitches_mm": set(),
                    "lengths_mm": set(),
                    "coverages": set(),
                    "representations": list(WASHER_OPTIONS if dataset.category is ComponentCategory.WASHER else THREAD_OPTIONS),
                },
            )
            if dataset.standard not in [item["identity"] for item in family["standards"]]:
                family["standards"].append(
                    {"identity": dataset.standard, "payload": _standard_payload(dataset.standard)}
                )
            for size in _sizes_for(dataset, variant):
                family["diameters_mm"].add(format_mm(size.diameter_um))
                if size.pitch_um is not None:
                    family["pitches_mm"].add(format_mm(size.pitch_um))
                for length in _lengths_for(size, variant):
                    family["lengths_mm"].add(format_mm(length.length_um))
                    family["coverages"].update(item.value for item in length.coverages)
    for family in families.values():
        family["standards"] = sorted(
            (item["payload"] for item in family["standards"]),
            key=lambda item: (item["system"], item["number"], item["edition"], item["dataset_id"]),
        )
        for key in ("diameters_mm", "pitches_mm", "lengths_mm"):
            family[key] = sorted(family[key], key=parse_length_um)
        family["coverages"] = sorted(family["coverages"])
    return families


def catalogue_payload(catalogue: Catalogue, *, development: bool) -> dict[str, Any]:
    families = _families(catalogue, development)
    family_list = sorted(families.values(), key=lambda item: tuple(str(item.get(k, "")) for k in ("category", "head", "drive", "point", "nut_geometry", "washer_geometry", "form")))
    standards = sorted(
        {
            (dataset.standard.system, dataset.standard.number, dataset.standard.part, dataset.standard.edition, dataset.standard.form, dataset.standard.dataset_id): dataset.standard
            for dataset in _supported_datasets(catalogue, development)
        }.values(),
        key=lambda item: (item.system, item.number, item.edition, item.dataset_id),
    )
    categories = sorted({item["category"] for item in family_list})
    enums = {
        "categories": categories,
        "heads": sorted({item["head"] for item in family_list if item.get("head")}),
        "drives": sorted({item["drive"] for item in family_list if item.get("drive")}),
        "points": sorted({item["point"] for item in family_list if item.get("point")}),
        "nut_forms": sorted({item["nut_geometry"] for item in family_list if item.get("nut_geometry")}),
        "washer_forms": sorted({item["washer_geometry"] for item in family_list if item.get("washer_geometry")}),
        "thread_coverages": [],
        "representations": [],
    }
    enums["thread_coverages"] = sorted({coverage for item in family_list for coverage in item["coverages"]})
    enums["representations"] = sorted({repr for item in family_list for repr in item["representations"]})
    return {
        "mode": "development" if development else "production",
        "production": not development,
        "empty": not family_list,
        "families": family_list,
        "standards": [_standard_payload(standard) for standard in standards],
        "enumerations": enums,
    }


_OPTION_FIELDS = {
    "category",
    "head",
    "drive",
    "point",
    "nut_geometry",
    "washer_geometry",
    "form",
    "diameter_mm",
    "pitch_mm",
    "length_mm",
    "thread_coverage",
    "threaded_length_mm",
    "standard",
}


def _partial_filters(payload: Mapping[str, Any]) -> tuple[ComponentCategory, dict[str, Any], int | None, int | None, int | None, ThreadCoverage | None, int | None, StandardPreference | None]:
    unknown = sorted(set(payload) - _OPTION_FIELDS)
    if unknown:
        raise ApiError(
            "Unknown option field(s).",
            code="invalid_request",
            status=400,
            fields=unknown,
        )
    if "category" not in payload:
        raise ApiError("category is required.", code="invalid_request", status=400, fields=["category"])
    category = _enum(payload["category"], ComponentCategory, "category")
    filters: dict[str, Any] = {}
    for name, enum_type in (
        ("head", HeadGeometry),
        ("drive", DriveType),
        ("point", PointGeometry),
        ("nut_geometry", NutGeometry),
        ("washer_geometry", WasherGeometry),
    ):
        if name in payload:
            filters[name] = _enum(payload[name], enum_type, name)
    if "form" in payload:
        form = payload["form"]
        if not isinstance(form, str) or not form or len(form) > 8 or not form.isalnum():
            raise ApiError("form is invalid.", code="invalid_request", status=400, fields=["form"])
        filters["form"] = form
    diameter = _mm(payload["diameter_mm"], "diameter_mm") if "diameter_mm" in payload else None
    pitch = _mm(payload["pitch_mm"], "pitch_mm") if "pitch_mm" in payload else None
    length_um = _mm(payload["length_mm"], "length_mm") if "length_mm" in payload else None
    coverage = _enum(payload["thread_coverage"], ThreadCoverage, "thread_coverage") if "thread_coverage" in payload else None
    threaded = _mm(payload["threaded_length_mm"], "threaded_length_mm") if "threaded_length_mm" in payload else None
    if threaded is not None:
        if coverage is ThreadCoverage.FULL:
            raise ApiError(
                "threaded_length_mm is only valid with partial thread coverage.",
                code="invalid_request",
                status=422,
                fields=["threaded_length_mm"],
            )
        if coverage is None:
            coverage = ThreadCoverage.PARTIAL
    preference = _preference(payload.get("standard"))
    return category, filters, diameter, pitch, length_um, coverage, threaded, preference


def options_payload(catalogue: Catalogue, payload: Mapping[str, Any], *, development: bool) -> dict[str, Any]:
    category, filters, diameter, pitch, length_um, coverage, threaded, preference = _partial_filters(payload)
    matched: list[tuple[Dataset, Variant]] = []
    for dataset in _eligible_datasets(catalogue, development):
        if dataset.category is not category:
            continue
        if preference is not None and not dataset.standard.matches(preference):
            continue
        for variant in dataset.variants:
            if not supported_variant(category, variant):
                continue
            if any(getattr(variant, name, None) != value for name, value in filters.items()):
                continue
            matched.append((dataset, variant))
    heads = sorted({variant.head.value for _, variant in matched if variant.head})
    drives = sorted({variant.drive.value for _, variant in matched if variant.drive})
    points = sorted({variant.point.value for _, variant in matched if variant.point})
    nut_forms = sorted({variant.nut_geometry.value for _, variant in matched if variant.nut_geometry})
    washer_forms = sorted({variant.washer_geometry.value for _, variant in matched if variant.washer_geometry})
    diameters: set[int] = set()
    pitches: set[int] = set()
    lengths: set[int] = set()
    coverages: set[str] = set()
    thread_length_options: list[dict[str, Any]] = []
    standards = {}
    for dataset, variant in matched:
        viable_standard = False
        for size in _sizes_for(dataset, variant):
            if diameter is not None and size.diameter_um != diameter:
                continue
            if pitch is not None and size.pitch_um != pitch:
                continue
            options_for_size = list(_lengths_for(size, variant))
            size_viable = not options_for_size and length_um is None
            for option in options_for_size:
                if coverage is not None and coverage not in option.coverages:
                    continue
                if length_um is not None and option.length_um != length_um:
                    continue
                if threaded is not None and option.partial_thread_length_um != threaded:
                    continue
                size_viable = True
                lengths.add(option.length_um)
                if threaded is not None:
                    coverages.add(ThreadCoverage.PARTIAL.value)
                elif coverage is not None:
                    coverages.add(coverage.value)
                else:
                    coverages.update(item.value for item in option.coverages)
                if length_um is not None and option.length_um == length_um:
                    if (
                        ThreadCoverage.FULL in option.coverages
                        and threaded is None
                        and (coverage is None or coverage is ThreadCoverage.FULL)
                    ):
                        thread_length_options.append({"thread_coverage": "full"})
                    if (
                        ThreadCoverage.PARTIAL in option.coverages
                        and option.partial_thread_length_um is not None
                        and (coverage is None or coverage is ThreadCoverage.PARTIAL)
                    ):
                        thread_length_options.append(
                            {
                                "thread_coverage": "partial",
                                "threaded_length_mm": format_mm(
                                    option.partial_thread_length_um
                                ),
                            }
                        )
            if size_viable:
                diameters.add(size.diameter_um)
                if size.pitch_um is not None:
                    pitches.add(size.pitch_um)
                viable_standard = True
        if viable_standard:
            standards[
                (
                    dataset.standard.system,
                    dataset.standard.number,
                    dataset.standard.edition,
                    dataset.standard.dataset_id,
                )
            ] = dataset.standard
    representations = list(WASHER_OPTIONS if category is ComponentCategory.WASHER else THREAD_OPTIONS)
    deduped_thread_options: dict[tuple[str, str | None], dict[str, Any]] = {}
    for item in thread_length_options:
        key = (item["thread_coverage"], item.get("threaded_length_mm"))
        deduped_thread_options[key] = item
    ordered_thread_options = sorted(
        deduped_thread_options.values(),
        key=lambda item: (
            0 if item["thread_coverage"] == "full" else 1,
            float(item.get("threaded_length_mm", "0")),
        ),
    )
    standard_payloads = [
        _standard_payload(item) for item in sorted(standards.values(), key=preference_sort_key)
    ]
    return {
        "mode": "development" if development else "production",
        "production": not development,
        "category": category.value,
        "available": bool(standards),
        "options": {
            "heads": heads,
            "drives": drives,
            "points": points,
            "nut_forms": nut_forms,
            "washer_forms": washer_forms,
            "diameters_mm": [format_mm(item) for item in sorted(diameters)],
            "pitches_mm": [format_mm(item) for item in sorted(pitches)],
            "lengths_mm": [format_mm(item) for item in sorted(lengths)],
            "thread_coverages": sorted(coverages),
            "thread_length_options": ordered_thread_options,
            "thread_length_options_require_length": length_um is None,
            "representations": representations,
        },
        "standards": standard_payloads,
        "standard_ambiguous": len(standard_payloads) > 1,
    }


_ALLOWED = {
    ComponentCategory.HEADED_FASTENER: {"category", "representation", "standard", "head", "drive", "diameter_mm", "pitch_mm", "length_mm", "thread_coverage", "threaded_length_mm"},
    ComponentCategory.SET_SCREW: {"category", "representation", "standard", "point", "drive", "diameter_mm", "pitch_mm", "length_mm"},
    ComponentCategory.NUT: {"category", "representation", "standard", "nut_geometry", "diameter_mm", "pitch_mm"},
    ComponentCategory.WASHER: {"category", "representation", "standard", "washer_geometry", "diameter_mm", "form"},
}


def selection_supported(selection: Any) -> bool:
    category = selection_category(selection)
    if category is ComponentCategory.HEADED_FASTENER:
        return supported_variant(
            category,
            Variant(head=selection.head, drive=selection.drive),
        )
    if category is ComponentCategory.SET_SCREW:
        return supported_variant(
            category,
            Variant(point=selection.point, drive=selection.drive),
        )
    if category is ComponentCategory.NUT:
        return supported_variant(category, Variant(nut_geometry=selection.geometry))
    return supported_variant(category, Variant(washer_geometry=selection.geometry, form=selection.form))


def selection_payload(payload: Mapping[str, Any]) -> tuple[Any, str]:
    if "category" not in payload:
        raise ApiError("category is required.", code="invalid_request", status=400, fields=["category"])
    category = _enum(payload["category"], ComponentCategory, "category")
    allowed = _ALLOWED[category]
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ApiError("Unknown request field(s).", code="invalid_request", status=400, fields=unknown)
    preference = _preference(payload.get("standard"))
    representation = payload.get("representation", "simplified")
    if category is ComponentCategory.WASHER:
        if representation not in {"simplified", "not_applicable"}:
            raise ApiError("Washer representation must be simplified or not_applicable.", code="unsupported_representation", status=422, fields=["representation"])
    elif representation not in {"simplified", "visual"}:
        raise ApiError("representation must be simplified or visual.", code="unsupported_representation", status=422, fields=["representation"])
    try:
        if category is ComponentCategory.HEADED_FASTENER:
            required = {"head", "drive", "diameter_mm", "pitch_mm", "length_mm", "thread_coverage"}
            missing = sorted(required - set(payload))
            if missing:
                raise ApiError("Missing required field(s).", code="invalid_request", status=400, fields=missing)
            selection = HeadedSelection(
                head=_enum(payload["head"], HeadGeometry, "head"),
                drive=_enum(payload["drive"], DriveType, "drive"),
                diameter_um=_mm(payload["diameter_mm"], "diameter_mm"),
                pitch_um=_mm(payload["pitch_mm"], "pitch_mm"),
                length_um=_mm(payload["length_mm"], "length_mm"),
                thread_coverage=_enum(payload["thread_coverage"], ThreadCoverage, "thread_coverage"),
                standard_preference=preference,
                threaded_length_um=_mm(payload["threaded_length_mm"], "threaded_length_mm") if "threaded_length_mm" in payload else None,
            )
        elif category is ComponentCategory.SET_SCREW:
            required = {"point", "drive", "diameter_mm", "pitch_mm", "length_mm"}
            missing = sorted(required - set(payload))
            if missing:
                raise ApiError("Missing required field(s).", code="invalid_request", status=400, fields=missing)
            selection = SetScrewSelection(
                point=_enum(payload["point"], PointGeometry, "point"),
                drive=_enum(payload["drive"], DriveType, "drive"),
                diameter_um=_mm(payload["diameter_mm"], "diameter_mm"),
                pitch_um=_mm(payload["pitch_mm"], "pitch_mm"),
                length_um=_mm(payload["length_mm"], "length_mm"),
                standard_preference=preference,
            )
        elif category is ComponentCategory.NUT:
            required = {"nut_geometry", "diameter_mm", "pitch_mm"}
            missing = sorted(required - set(payload))
            if missing:
                raise ApiError("Missing required field(s).", code="invalid_request", status=400, fields=missing)
            selection = NutSelection(
                geometry=_enum(payload["nut_geometry"], NutGeometry, "nut_geometry"),
                diameter_um=_mm(payload["diameter_mm"], "diameter_mm"),
                pitch_um=_mm(payload["pitch_mm"], "pitch_mm"),
                standard_preference=preference,
            )
        else:
            required = {"washer_geometry", "diameter_mm"}
            missing = sorted(required - set(payload))
            if missing:
                raise ApiError("Missing required field(s).", code="invalid_request", status=400, fields=missing)
            selection = WasherSelection(
                geometry=_enum(payload["washer_geometry"], WasherGeometry, "washer_geometry"),
                diameter_um=_mm(payload["diameter_mm"], "diameter_mm"),
                form=payload.get("form"),
                standard_preference=preference,
            )
    except SelectionError as exc:
        raise ApiError(str(exc), code="invalid_selection", status=422, fields=[exc.field] if exc.field else None) from exc
    if not selection_supported(selection):
        raise ApiError(
            "The selected classification is not supported by an accepted geometry generator.",
            code="unsupported_configuration",
            status=422,
            fields=["category"],
        )
    return selection, str(representation)


def selection_from_mapping(mapping: Mapping[str, Any]) -> Any:
    category = _enum(mapping["category"], ComponentCategory, "category")
    preference = mapping.get("standard_preference")
    if category is ComponentCategory.HEADED_FASTENER:
        return HeadedSelection(head=mapping["head"], drive=mapping["drive"], diameter_um=mapping["diameter_um"], pitch_um=mapping["pitch_um"], length_um=mapping["length_um"], thread_coverage=mapping["thread_coverage"], standard_preference=preference, threaded_length_um=mapping.get("threaded_length_um"))
    if category is ComponentCategory.SET_SCREW:
        return SetScrewSelection(point=mapping["point"], drive=mapping["drive"], diameter_um=mapping["diameter_um"], pitch_um=mapping["pitch_um"], length_um=mapping["length_um"], standard_preference=preference)
    if category is ComponentCategory.NUT:
        geometry = mapping.get("nut_geometry", mapping.get("geometry"))
        return NutSelection(geometry=geometry, diameter_um=mapping["diameter_um"], pitch_um=mapping["pitch_um"], standard_preference=preference)
    geometry = mapping.get("washer_geometry", mapping.get("geometry"))
    return WasherSelection(geometry=geometry, diameter_um=mapping["diameter_um"], form=mapping.get("form"), standard_preference=preference)


def representation_for(category: ComponentCategory, requested: str) -> str:
    return "not_applicable" if category is ComponentCategory.WASHER else requested


def supported_representations(category: ComponentCategory) -> list[str]:
    return ["not_applicable"] if category is ComponentCategory.WASHER else ["simplified", "visual"]


def selection_category_name(selection: Any) -> str:
    return selection_category(selection).value
