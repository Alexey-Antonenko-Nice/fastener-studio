"""Domain layer: classification, datasets, standard identity and resolution.

Nothing in this package imports CadQuery, OCP, Flask or the CAD worker, and no
module starts a subprocess. Resolution is pure computation over validated data.
"""

from .catalogue import Catalogue, load_catalogue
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
    selection_to_mapping,
)
from .dataset import (
    SCHEMA_VERSION,
    Dataset,
    dataset_from_mapping,
    load_dataset_file,
)
from .resolver import (
    available_diameters,
    available_lengths,
    available_pitches,
    available_standards,
    resolve,
)
from .resolved import ResolvedFastener
from .standards import StandardIdentity, StandardPreference
from .units import format_mm, parse_angle_mdeg, parse_length_um

__all__ = [
    "SCHEMA_VERSION",
    "Catalogue",
    "ComponentCategory",
    "Dataset",
    "DriveType",
    "HeadGeometry",
    "HeadedSelection",
    "LengthReference",
    "NutGeometry",
    "NutSelection",
    "PointGeometry",
    "ResolvedFastener",
    "SetScrewSelection",
    "StandardIdentity",
    "StandardPreference",
    "ThreadCoverage",
    "WasherGeometry",
    "WasherSelection",
    "available_diameters",
    "available_lengths",
    "available_pitches",
    "available_standards",
    "dataset_from_mapping",
    "format_mm",
    "load_catalogue",
    "load_dataset_file",
    "parse_angle_mdeg",
    "parse_length_um",
    "resolve",
    "selection_to_mapping",
]
