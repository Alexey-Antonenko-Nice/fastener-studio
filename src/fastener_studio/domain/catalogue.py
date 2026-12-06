"""Deterministic dataset catalogue loading.

A catalogue is an ordered collection of validated datasets. Duplicate dataset
identifiers are rejected at load time and at construction time. Ordering is by
dataset identifier so resolution does not depend on filesystem enumeration order.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from .classification import ComponentCategory
from .dataset import Dataset, load_dataset_file
from .errors import DatasetValidationError


@dataclass(frozen=True, slots=True)
class Catalogue:
    datasets: tuple[Dataset, ...]

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for dataset in self.datasets:
            if dataset.dataset_id in seen:
                raise DatasetValidationError(
                    f"Duplicate dataset_id {dataset.dataset_id!r}.",
                    dataset_id=dataset.dataset_id,
                    field="dataset_id",
                )
            seen.add(dataset.dataset_id)

    def __len__(self) -> int:
        return len(self.datasets)

    def __iter__(self) -> Iterator[Dataset]:
        return iter(self.datasets)

    @property
    def dataset_ids(self) -> tuple[str, ...]:
        return tuple(dataset.dataset_id for dataset in self.datasets)

    def by_category(self, category: ComponentCategory) -> tuple[Dataset, ...]:
        return tuple(dataset for dataset in self.datasets if dataset.category is category)

    def production_datasets(self) -> tuple[Dataset, ...]:
        """Mechanically production-eligible datasets, independent of exposure scope."""
        return tuple(dataset for dataset in self.datasets if dataset.production_supported)

    def exposed_for(self, *, development: bool) -> "Catalogue":
        """Catalogue subset exposed by the active API environment.

        Exposure is an access-policy filter. Production eligibility remains the
        independent `Dataset.production_supported` gate.
        """

        if development:
            datasets = tuple(
                dataset
                for dataset in self.datasets
                if dataset.catalogue_scope in {"development", "production"}
            )
        else:
            datasets = tuple(
                dataset
                for dataset in self.datasets
                if dataset.catalogue_scope == "production" and dataset.production_supported
            )
        return Catalogue(datasets)

    def find(
        self,
        *,
        category: ComponentCategory | None = None,
        **filters: object,
    ) -> tuple[Dataset, ...]:
        """Datasets matching a category and declared classification filters."""

        result: list[Dataset] = []
        for dataset in self.datasets:
            if category is not None and dataset.category is not category:
                continue
            if dataset.matches(**filters):  # type: ignore[arg-type]
                result.append(dataset)
        return tuple(result)

    @classmethod
    def from_iterable(cls, datasets: Iterable[Dataset]) -> "Catalogue":
        return cls(tuple(sorted(datasets, key=lambda dataset: dataset.dataset_id)))


def load_catalogue(directory: Path | str, *, production: bool = False) -> Catalogue:
    """Load every ``*.json`` dataset in ``directory`` in a deterministic order.

    ``production=True`` structurally excludes synthetic identities: a SYNTH
    dataset can never enter a production catalogue, whatever its provenance says.
    """

    root = Path(directory)
    if not root.is_dir():
        raise DatasetValidationError(
            f"Catalogue directory not found: {root}.",
            field="catalogue",
            details={"directory": str(root)},
        )
    files = sorted(root.glob("*.json"))
    datasets: list[Dataset] = []
    origins: dict[str, Path] = {}
    for path in files:
        dataset = load_dataset_file(path)
        if production and dataset.standard.system == "SYNTH":
            raise DatasetValidationError(
                f"Synthetic dataset {dataset.dataset_id!r} cannot be loaded into a "
                "production catalogue.",
                dataset_id=dataset.dataset_id,
                field="standard.system",
                details={"origin": str(path)},
            )
        previous = origins.get(dataset.dataset_id)
        if previous is not None:
            raise DatasetValidationError(
                f"Duplicate dataset_id {dataset.dataset_id!r} in "
                f"{previous.name!r} and {path.name!r}.",
                dataset_id=dataset.dataset_id,
                field="dataset_id",
                details={"files": [str(previous), str(path)]},
            )
        origins[dataset.dataset_id] = path
        datasets.append(dataset)
    datasets.sort(key=lambda dataset: dataset.dataset_id)
    return Catalogue(tuple(datasets))
