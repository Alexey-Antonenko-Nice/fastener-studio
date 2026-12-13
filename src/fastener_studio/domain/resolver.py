"""Pure standard resolution over validated datasets.

Resolution never starts a CAD worker, never imports CadQuery or OCP and never
invents a dimension. It selects a dataset, checks the requested combination
against declared data, resolves dimensions through an explicit modelling policy,
and returns a typed :class:`ResolvedFastener` that records the exact variant, the
dataset, every dimension source and the production eligibility.

Preference rules:

- An explicit preference is matched on the fields provided. Multiple matching
  datasets (different editions, forms or datasets) are reported as ambiguous;
  a single match is used even if it is not production-eligible, so an explicit
  request never falls back to a different standard.
- Without an explicit preference, ISO datasets are considered first, but two
  datasets with the same system/number/part that could both serve the request
  are ambiguous instead of being ordered by edition. Deterministic ordering is
  only a tie-break; it is not a claim about which edition is current.
"""

from __future__ import annotations

from typing import Any

from .catalogue import Catalogue
from .classification import (
    ComponentCategory,
    DriveType,
    HeadGeometry,
    HeadedSelection,
    LengthReference,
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
from .dataset import (
    Dataset,
    Dimension,
    SizeSpec,
    Variant,
    required_dimension_keys,
)
from .units import format_mm
from .errors import (
    AmbiguousStandard,
    DatasetNotProductionEligible,
    InvalidCombination,
    MissingDimension,
    MissingModellingDecision,
    NoMatchingDataset,
    StandardNotAvailable,
)
from .resolved import (
    LengthSpec,
    ResolutionTrace,
    ResolvedDimension,
    ResolvedFastener,
    ResolvedProvenance,
    ResolvedVariant,
    ThreadSpec,
)
from .standards import StandardIdentity, preference_sort_key


def _selection_filters(selection: Any) -> dict[str, Any]:
    if isinstance(selection, HeadedSelection):
        return {"head": selection.head, "drive": selection.drive}
    if isinstance(selection, SetScrewSelection):
        return {"point": selection.point, "drive": selection.drive}
    if isinstance(selection, NutSelection):
        return {"nut_geometry": selection.geometry}
    if isinstance(selection, WasherSelection):
        return {"washer_geometry": selection.geometry, "form": selection.form}
    raise TypeError(f"Unsupported selection type: {type(selection).__name__}")


def _variant_matches(variant: Variant, selection: Any) -> bool:
    if isinstance(selection, HeadedSelection):
        return variant.head == selection.head and variant.drive == selection.drive
    if isinstance(selection, SetScrewSelection):
        return variant.point == selection.point and variant.drive == selection.drive
    if isinstance(selection, NutSelection):
        return variant.nut_geometry == selection.geometry
    if isinstance(selection, WasherSelection):
        if variant.washer_geometry != selection.geometry:
            return False
        return selection.form is None or variant.form == selection.form
    raise TypeError(f"Unsupported selection type: {type(selection).__name__}")


def _variant_label(variant: Variant) -> str:
    return variant.label


def matching_datasets(
    catalogue: Catalogue,
    *,
    category: ComponentCategory,
    head: HeadGeometry | None = None,
    drive: DriveType | None = None,
    point: PointGeometry | None = None,
    nut_geometry: NutGeometry | None = None,
    washer_geometry: WasherGeometry | None = None,
    form: str | None = None,
) -> tuple[Dataset, ...]:
    """Datasets of one category that declare the requested classification."""

    return catalogue.find(
        category=ComponentCategory(category),
        head=head,
        drive=drive,
        point=point,
        nut_geometry=nut_geometry,
        washer_geometry=washer_geometry,
        form=form,
    )


def available_diameters(
    catalogue: Catalogue, *, category: ComponentCategory, **variant: Any
) -> tuple[int, ...]:
    datasets = matching_datasets(catalogue, category=category, **variant)
    return tuple(sorted({size.diameter_um for dataset in datasets for size in dataset.sizes}))


def available_pitches(
    catalogue: Catalogue, *, category: ComponentCategory, diameter_um: int, **variant: Any
) -> tuple[int, ...]:
    datasets = matching_datasets(catalogue, category=category, **variant)
    return tuple(
        sorted(
            {
                size.pitch_um
                for dataset in datasets
                for size in dataset.sizes
                if size.diameter_um == diameter_um and size.pitch_um is not None
            }
        )
    )


def available_lengths(
    catalogue: Catalogue,
    *,
    category: ComponentCategory,
    diameter_um: int,
    pitch_um: int | None,
    coverage: ThreadCoverage | None = None,
    **variant: Any,
) -> tuple[int, ...]:
    datasets = matching_datasets(catalogue, category=category, **variant)
    lengths: set[int] = set()
    for dataset in datasets:
        size = dataset.size(diameter_um, pitch_um)
        if size is None:
            continue
        for option in size.lengths:
            if coverage is None or coverage in option.coverages:
                lengths.add(option.length_um)
    return tuple(sorted(lengths))


def available_standards(
    catalogue: Catalogue, *, category: ComponentCategory, **variant: Any
) -> tuple[StandardIdentity, ...]:
    datasets = matching_datasets(catalogue, category=category, **variant)
    return tuple(
        sorted({dataset.standard for dataset in datasets}, key=preference_sort_key)
    )


def resolve(
    catalogue: Catalogue,
    selection: Any,
    *,
    require_production: bool = False,
    require_unique_identity: bool = False,
) -> ResolvedFastener:
    """Resolve one user selection into a typed geometry definition.

    ``require_unique_identity`` is an API-boundary policy: without an explicit
    standard preference, multiple compatible dataset identities raise structured
    ambiguity instead of selecting the first preference-ordered candidate.
    Default internal callers retain their established deterministic default.
    """

    category = selection_category(selection)
    filters = _selection_filters(selection)
    candidates = matching_datasets(catalogue, category=category, **filters)
    preference = selection.standard_preference

    if preference is not None:
        exact = tuple(dataset for dataset in candidates if dataset.standard.matches(preference))
        if not exact:
            raise StandardNotAvailable(
                f"The requested standard {preference.designation} is not available "
                "for this selection.",
                field="standard_preference",
                details={
                    "requested": preference.designation,
                    "available": [
                        standard.designation
                        for standard in available_standards(
                            catalogue, category=category, **filters
                        )
                    ],
                },
            )
        if len(exact) > 1:
            resolutions: dict[str, ResolvedFastener] = {}
            attempts: list[tuple[Dataset, InvalidCombination]] = []
            for dataset in exact:
                try:
                    resolutions[dataset.dataset_id] = _resolve_with_dataset(
                        dataset,
                        selection,
                        category,
                        basis="explicit_standard",
                        considered=(dataset.dataset_id,),
                    )
                except InvalidCombination as exc:
                    attempts.append((dataset, exc))
            if len(resolutions) > 1:
                ordered = sorted(
                    resolutions.values(), key=lambda item: preference_sort_key(item.standard)
                )
                ordered_datasets = tuple(
                    dataset
                    for dataset in exact
                    if dataset.dataset_id
                    in {item.standard.dataset_id for item in ordered}
                )
                raise _ambiguity(
                    f"More than one dataset matches the requested standard "
                    f"{preference.designation}.",
                    ordered_datasets,
                    preference.designation,
                    resolutions=resolutions,
                )
            if len(resolutions) == 1:
                return next(iter(resolutions.values()))
            if attempts:
                # If a dataset actually declares the requested diameter/pitch,
                # surface its specific combination failure (for example an
                # undeclared length).  If none declares the size at all, retain
                # the historical standard-identity ambiguity signal.
                diameter = getattr(selection, "diameter_um", None)
                pitch = getattr(selection, "pitch_um", None)
                matching_size = any(
                    diameter is not None and dataset.size(diameter, pitch) is not None
                    for dataset in exact
                )
                if matching_size:
                    raise attempts[-1][1]
            raise _ambiguity(
                f"More than one dataset matches the requested standard "
                f"{preference.designation}.",
                exact,
                preference.designation,
            )
        dataset = exact[0]
        if require_production and not dataset.production_supported:
            raise DatasetNotProductionEligible(
                f"Dataset {dataset.dataset_id} is explicitly requested but is not eligible "
                "for production use.",
                dataset_id=dataset.dataset_id,
                details={"blockers": list(dataset.production_blockers)},
            )
        return _resolve_with_dataset(
            dataset,
            selection,
            category,
            basis="explicit_standard",
            considered=(dataset.dataset_id,),
        )

    if require_production:
        blocked = tuple(dataset for dataset in candidates if not dataset.production_supported)
        candidates = tuple(dataset for dataset in candidates if dataset.production_supported)
        if candidates == () and blocked:
            raise NoMatchingDataset(
                "No production-eligible dataset matches this selection.",
                details={
                    "blocked_datasets": [
                        {
                            "dataset_id": dataset.dataset_id,
                            "blockers": list(dataset.production_blockers),
                        }
                        for dataset in blocked
                    ]
                },
            )

    if not candidates:
        raise NoMatchingDataset(
            "No dataset declares this component classification.",
            details={
                "category": category.value,
                "filters": {
                    key: value.value if hasattr(value, "value") else value
                    for key, value in filters.items()
                    if value is not None
                },
            },
        )

    considered: list[str] = []
    resolutions: dict[str, ResolvedFastener] = {}
    attempts: list[tuple[Dataset, InvalidCombination]] = []
    for dataset in candidates:
        considered.append(dataset.dataset_id)
        try:
            resolutions[dataset.dataset_id] = _resolve_with_dataset(
                dataset,
                selection,
                category,
                basis="default_preference",
                considered=tuple(considered),
            )
        except InvalidCombination as exc:
            attempts.append((dataset, exc))

    if not resolutions:
        if len(attempts) == 1:
            # A single attempted dataset already produced precise details; keep them.
            raise attempts[0][1]
        raise InvalidCombination(
            "No matching dataset supports the requested combination.",
            details={
                "requested": selection_to_mapping(selection),
                "attempts": [
                    {
                        "dataset_id": dataset.dataset_id,
                        "code": failure.code,
                        "message": failure.message,
                    }
                    for dataset, failure in attempts
                ],
                "available": {
                    "diameters_um": available_diameters(
                        catalogue, category=category, **filters
                    ),
                    "pitches_um": available_pitches(
                        catalogue,
                        category=category,
                        diameter_um=selection.diameter_um,
                        **filters,
                    ),
                    "lengths_um": (
                        available_lengths(
                            catalogue,
                            category=category,
                            diameter_um=selection.diameter_um,
                            pitch_um=getattr(selection, "pitch_um", None),
                            coverage=getattr(selection, "thread_coverage", None),
                            **filters,
                        )
                        if category
                        in (ComponentCategory.HEADED_FASTENER, ComponentCategory.SET_SCREW)
                        else []
                    ),
                },
            },
        )

    dataset_by_id = {dataset.dataset_id: dataset for dataset in candidates}
    requested_threaded = getattr(selection, "threaded_length_um", None)
    if (
        isinstance(selection, HeadedSelection)
        and selection.thread_coverage is ThreadCoverage.PARTIAL
        and requested_threaded is None
    ):
        threaded_values = {
            candidate.thread.threaded_length_um
            for candidate in resolutions.values()
            if candidate.thread is not None
            and candidate.thread.threaded_length_um is not None
        }
        if len(threaded_values) > 1:
            candidates_with_lengths = tuple(
                dataset_by_id[dataset_id] for dataset_id in resolutions
            )
            raise _ambiguity(
                "Multiple partial threaded lengths can serve this selection; "
                "specify threaded_length_mm.",
                candidates_with_lengths,
                " or ".join(str(value) for value in sorted(threaded_values)),
                resolutions=resolutions,
                field="threaded_length_mm",
                kind="threaded_length",
            )

    # Ambiguity: two datasets with the same system/number/part that can both serve
    # the request must be disambiguated by edition, form or dataset id.
    by_key: dict[tuple[str, str, str | None], list[Dataset]] = {}
    for dataset_id in resolutions:
        dataset = dataset_by_id[dataset_id]
        by_key.setdefault(dataset.standard.key, []).append(dataset)
    for key, group in by_key.items():
        if len(group) > 1 and not require_unique_identity:
            raise _ambiguity(
                "Multiple datasets with the same standard number can serve this "
                "selection; specify the edition, form or dataset.",
                tuple(group),
                " or ".join(dataset.standard.designation for dataset in group),
                resolutions=resolutions,
            )

    ordered = sorted(resolutions.values(), key=lambda item: preference_sort_key(item.standard))
    if require_unique_identity and len(ordered) > 1:
        ordered_datasets = tuple(dataset_by_id[item.standard.dataset_id] for item in ordered)
        raise _ambiguity(
            "Multiple compatible standard or dataset identities can serve this "
            "selection; specify the standard or dataset.",
            ordered_datasets,
            "explicit standard or dataset identity required",
            resolutions=resolutions,
        )
    return ordered[0]


def _ambiguity(
    message: str,
    datasets: tuple[Dataset, ...],
    requested: str,
    *,
    resolutions: dict[str, ResolvedFastener] | None = None,
    field: str = "standard_preference",
    kind: str = "standard_identity",
) -> AmbiguousStandard:
    candidates = []
    for dataset in datasets:
        candidate = {
            "designation": dataset.standard.designation,
            "system": dataset.standard.system,
            "number": dataset.standard.number,
            "part": dataset.standard.part,
            "edition": dataset.standard.edition,
            "form": dataset.standard.form,
            "dataset_id": dataset.dataset_id,
            "dataset_revision": dataset.standard.dataset_revision,
        }
        resolved = resolutions.get(dataset.dataset_id) if resolutions else None
        if resolved is not None:
            discriminator_keys = (
                "width_across_flats",
                "drive_recess_across_flats",
                "head_height",
                "head_diameter",
                "flange_diameter",
                "nut_height",
                "external_diameter",
            )
            candidate["dimensions"] = {
                key: format_mm(resolved.dimensions[key].value_um)
                for key in discriminator_keys
                if key in resolved.dimensions
                and resolved.dimensions[key].value_um is not None
            }
            if resolved.thread is not None:
                candidate["thread_coverage"] = resolved.thread.coverage
                candidate["nominal"] = {
                    "diameter_mm": format_mm(resolved.thread.diameter_um),
                    "pitch_mm": format_mm(resolved.thread.pitch_um),
                    "length_mm": (
                        format_mm(resolved.length.nominal_um)
                        if resolved.length is not None
                        else None
                    ),
                }
                if resolved.thread.threaded_length_um is not None:
                    candidate["threaded_length_mm"] = format_mm(
                        resolved.thread.threaded_length_um
                    )
        candidates.append(candidate)
    return AmbiguousStandard(
        message,
        field=field,
        details={
            "requested": requested,
            "ambiguity_kind": kind,
            "candidates": candidates,
        },
    )


def _resolve_with_dataset(
    dataset: Dataset,
    selection: Any,
    category: ComponentCategory,
    *,
    basis: str,
    considered: tuple[str, ...],
) -> ResolvedFastener:
    matching_variants = [item for item in dataset.variants if _variant_matches(item, selection)]
    if not matching_variants:
        raise InvalidCombination(
            f"Dataset {dataset.dataset_id} does not declare the requested variant.",
            field="variant",
            dataset_id=dataset.dataset_id,
            details={"available_variants": [item.label for item in dataset.variants]},
        )
    if len(matching_variants) > 1:
        raise AmbiguousStandard(
            f"Dataset {dataset.dataset_id} offers several variants for this selection; "
            "specify the form or variant.",
            field="variant",
            dataset_id=dataset.dataset_id,
            details={"candidates": [item.label for item in matching_variants]},
        )
    variant = matching_variants[0]

    pitch_um = None if isinstance(selection, WasherSelection) else selection.pitch_um
    size = dataset.size(selection.diameter_um, pitch_um)
    if size is None:
        raise InvalidCombination(
            f"Dataset {dataset.dataset_id} does not declare "
            f"{_size_label(selection.diameter_um, pitch_um)}.",
            dataset_id=dataset.dataset_id,
            details={
                "available_diameters_um": list(dataset.diameters_um),
                "available_pitches_um": list(dataset.pitches_um(selection.diameter_um)),
            },
        )
    if not size.applies_to(variant):
        raise InvalidCombination(
            f"Dataset {dataset.dataset_id} does not offer variant {variant.label!r} at "
            f"{_size_label(selection.diameter_um, pitch_um)}.",
            dataset_id=dataset.dataset_id,
            details={
                "available_variants": [
                    item.label for item in (size.variants or frozenset(dataset.variants))
                ]
            },
        )

    length_um = getattr(selection, "length_um", None)
    if length_um is not None:
        option = size.length_option(length_um)
        if option is None:
            raise InvalidCombination(
                f"Dataset {dataset.dataset_id} does not declare nominal length "
                f"{length_um} µm for this size.",
                field="length_um",
                dataset_id=dataset.dataset_id,
                details={"available_lengths_um": [entry.length_um for entry in size.lengths]},
            )
        requested_threaded = getattr(selection, "threaded_length_um", None)
        if requested_threaded is not None and option.partial_thread_length_um != requested_threaded:
            raise InvalidCombination(
                f"Dataset {dataset.dataset_id} does not declare threaded length "
                f"{requested_threaded} um at nominal length {length_um} um.",
                field="threaded_length_um",
                dataset_id=dataset.dataset_id,
                details={
                    "available_threaded_lengths_um": (
                        [option.partial_thread_length_um]
                        if option.partial_thread_length_um is not None
                        else []
                    )
                },
            )
        if option.variants is not None and variant not in option.variants:
            raise InvalidCombination(
                f"Dataset {dataset.dataset_id} does not offer variant {variant.label!r} "
                f"at length {length_um} µm.",
                field="length_um",
                dataset_id=dataset.dataset_id,
                details={
                    "available_variants": [item.label for item in option.variants]
                },
            )

    dimensions = dataset.effective_dimensions(size, variant, length_um)
    missing = sorted(required_dimension_keys(category, variant) - set(dimensions))
    if missing:
        raise MissingDimension(
            f"Dataset {dataset.dataset_id} does not provide required dimension(s) for "
            f"variant {variant.label!r}: {', '.join(missing)}.",
            field="dimensions",
            dataset_id=dataset.dataset_id,
            details={"missing": missing, "variant": variant.label},
        )

    resolved_dimensions = _select_dimensions(dataset, dimensions)
    thread = _thread_spec(dataset, selection, size, category, resolved_dimensions)
    length = _length_spec(dataset, selection, size, resolved_dimensions)

    warnings: list[str] = []
    if not dataset.production_supported:
        warnings.append(
            f"Dataset {dataset.dataset_id} is not production-eligible: "
            + "; ".join(dataset.production_blockers)
            + "."
        )
    if length is not None and length.reference == LengthReference.STANDARD_DEFINED.value:
        warnings.append(
            "Nominal length follows a standard-specific convention; "
            "overall length is not derived."
        )

    return ResolvedFastener(
        category=category,
        variant=ResolvedVariant(
            head=variant.head.value if variant.head else None,
            drive=variant.drive.value if variant.drive else None,
            point=variant.point.value if variant.point else None,
            nut_geometry=variant.nut_geometry.value if variant.nut_geometry else None,
            washer_geometry=variant.washer_geometry.value if variant.washer_geometry else None,
            form=variant.form,
        ),
        selection=selection_to_mapping(selection),
        standard=dataset.standard,
        product_grade=size.grade or dataset.product_grade,
        dimensions=resolved_dimensions,
        thread=thread,
        length=length,
        provenance=ResolvedProvenance(
            source_id=dataset.provenance.source_id,
            verification_status=dataset.provenance.verification_status,
            verification_date=dataset.provenance.verification_date,
            verifier=dataset.provenance.verifier,
            reuse_status=dataset.provenance.reuse_status,
            reuse_notes=dataset.provenance.reuse_notes,
        ),
        production_supported=dataset.production_supported,
        production_blockers=dataset.production_blockers,
        warnings=tuple(warnings),
        trace=ResolutionTrace(basis=basis, considered_dataset_ids=considered),
    )


def _size_label(diameter_um: int, pitch_um: int | None) -> str:
    text = f"diameter {diameter_um} µm"
    if pitch_um is not None:
        text += f" / pitch {pitch_um} µm"
    return text


def _select_dimensions(
    dataset: Dataset, dimensions: dict[str, Dimension]
) -> dict[str, ResolvedDimension]:
    return {
        key: _select_dimension(dataset, dimensions[key])
        for key in sorted(dimensions)
    }


def _select_dimension(dataset: Dataset, dimension: Dimension) -> ResolvedDimension:
    def build(value: int, source: str, modelling: str | None) -> ResolvedDimension:
        if dimension.unit == "deg":
            return ResolvedDimension(
                key=dimension.key,
                kind="angle",
                value_um=None,
                value_mdeg=value,
                source=source,
                modelling=modelling,
            )
        return ResolvedDimension(
            key=dimension.key,
            kind="length",
            value_um=value,
            value_mdeg=None,
            source=source,
            modelling=modelling,
        )

    if dimension.cad is not None:
        _validate_within_limits(dataset, dimension, dimension.cad)
        return build(dimension.cad, "cad", None)
    if dimension.nominal is not None:
        _validate_within_limits(dataset, dimension, dimension.nominal)
        return build(dimension.nominal, "nominal", None)

    policy = dimension.cad_policy or dataset.modelling_limit_policy
    limits = {
        "min": dimension.minimum,
        "max": dimension.maximum,
    }
    if policy is None:
        raise MissingModellingDecision(
            f"Dataset {dataset.dataset_id} provides only limits for dimension "
            f"{dimension.key!r}; declare a 'cad' value or a documented cad_policy.",
            field=f"dimensions.{dimension.key}",
            dataset_id=dataset.dataset_id,
            details={"dimension": dimension.key, "limits": limits},
        )

    if policy == "midpoint":
        if dimension.minimum is None or dimension.maximum is None:
            raise MissingModellingDecision(
                f"Dataset {dataset.dataset_id} declares midpoint for {dimension.key!r} "
                "without both limits.",
                field=f"dimensions.{dimension.key}",
                dataset_id=dataset.dataset_id,
            )
        value = (dimension.minimum + dimension.maximum) // 2
    elif policy == "minimum":
        if dimension.minimum is None:
            raise MissingModellingDecision(
                f"Dataset {dataset.dataset_id} declares minimum for {dimension.key!r} "
                "without a minimum limit.",
                field=f"dimensions.{dimension.key}",
                dataset_id=dataset.dataset_id,
            )
        value = dimension.minimum
    else:
        if dimension.maximum is None:
            raise MissingModellingDecision(
                f"Dataset {dataset.dataset_id} declares maximum for {dimension.key!r} "
                "without a maximum limit.",
                field=f"dimensions.{dimension.key}",
                dataset_id=dataset.dataset_id,
            )
        value = dimension.maximum
    _validate_within_limits(dataset, dimension, value)
    return build(value, "policy", policy)


def _validate_within_limits(dataset: Dataset, dimension: Dimension, value: int) -> None:
    if dimension.minimum is not None and value < dimension.minimum:
        raise InvalidCombination(
            f"Selected value for {dimension.key!r} is below the dataset minimum.",
            dataset_id=dataset.dataset_id,
            details={"dimension": dimension.key, "value": value},
        )
    if dimension.maximum is not None and value > dimension.maximum:
        raise InvalidCombination(
            f"Selected value for {dimension.key!r} is above the dataset maximum.",
            dataset_id=dataset.dataset_id,
            details={"dimension": dimension.key, "value": value},
        )


def _thread_spec(
    dataset: Dataset,
    selection: Any,
    size: SizeSpec,
    category: ComponentCategory,
    dimensions: dict[str, ResolvedDimension],
) -> ThreadSpec | None:
    if category is ComponentCategory.WASHER:
        return None
    if category is ComponentCategory.NUT:
        assert size.pitch_um is not None
        return ThreadSpec(
            series=dataset.thread_series or "metric",
            direction=(dataset.thread_direction.value if dataset.thread_direction else "right"),
            tolerance_class=dataset.thread_tolerance_class,
            diameter_um=size.diameter_um,
            pitch_um=size.pitch_um,
            coverage=ThreadCoverage.FULL.value,
            threaded_length_um=None,
        )

    coverage = (
        selection.thread_coverage
        if isinstance(selection, HeadedSelection)
        else ThreadCoverage.FULL
    )
    option = size.length_option(selection.length_um)
    if option is None:  # pragma: no cover - checked earlier
        raise MissingDimension(
            f"Dataset {dataset.dataset_id} does not declare length {selection.length_um} µm.",
            dataset_id=dataset.dataset_id,
        )
    if coverage not in option.coverages:
        raise InvalidCombination(
            f"Dataset {dataset.dataset_id} does not support {coverage.value} threading "
            f"at length {selection.length_um} µm.",
            field="thread_coverage",
            dataset_id=dataset.dataset_id,
            details={
                "available_coverages": sorted(value.value for value in option.coverages)
            },
        )

    threaded_length: int | None
    if coverage is ThreadCoverage.PARTIAL:
        requested_threaded = getattr(selection, "threaded_length_um", None)
        threaded_length = (
            requested_threaded if requested_threaded is not None else option.partial_thread_length_um
        )
        if threaded_length is None:
            raise MissingDimension(
                f"Dataset {dataset.dataset_id} does not provide a partial thread length "
                "for the selected length.",
                field="threaded_length",
                dataset_id=dataset.dataset_id,
            )
    elif dataset.rules.length_reference in (
        LengthReference.FROM_BEARING_FACE,
        LengthReference.OVERALL,
    ):
        threaded_length = selection.length_um
    else:
        threaded_length = None

    assert size.pitch_um is not None
    return ThreadSpec(
        series=dataset.thread_series or "metric",
        direction=(dataset.thread_direction.value if dataset.thread_direction else "right"),
        tolerance_class=dataset.thread_tolerance_class,
        diameter_um=size.diameter_um,
        pitch_um=size.pitch_um,
        coverage=coverage.value,
        threaded_length_um=threaded_length,
    )


def _length_spec(
    dataset: Dataset,
    selection: Any,
    size: SizeSpec,
    dimensions: dict[str, ResolvedDimension],
) -> LengthSpec | None:
    if dataset.category not in (
        ComponentCategory.HEADED_FASTENER,
        ComponentCategory.SET_SCREW,
    ):
        return None
    reference = dataset.rules.length_reference
    if reference is None:
        raise MissingDimension(
            f"Dataset {dataset.dataset_id} declares no length reference convention.",
            field="rules.length_reference",
            dataset_id=dataset.dataset_id,
        )
    nominal = selection.length_um
    overall: int | None = None
    overall_source: str | None = None
    if reference is LengthReference.INCLUDING_HEAD:
        overall = nominal
        overall_source = "nominal_includes_head"
    elif reference is LengthReference.FROM_BEARING_FACE:
        head_height = dimensions.get("head_height")
        if head_height is not None:
            assert head_height.value_um is not None
            overall = nominal + head_height.value_um
            overall_source = "derived_bearing_face_plus_head_height"
    elif reference is LengthReference.OVERALL:
        overall = nominal
        overall_source = "nominal_is_overall"
    return LengthSpec(
        nominal_um=nominal,
        reference=reference.value,
        overall_um=overall,
        overall_source=overall_source,
    )
