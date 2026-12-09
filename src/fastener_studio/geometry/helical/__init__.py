"""Reusable isolated external helical-thread geometry.

The module is independent of catalogue/API/Flask concerns. It provides the
validated refined Direct-surface (Method D) and five-pitch block (Method E5)
constructions only. Detailed is not exposed through the application API.
"""
from .construction import build_helical_thread
from .complete_bolt import DetailedHexBolt, build_detailed_hex_head_fastener
from .countersunk_bolt import DetailedCountersunkScrew, build_detailed_countersunk_screw
from .flanged_bolt import DetailedFlangedBolt, build_detailed_flanged_hex_head_fastener
from .set_screw import DetailedSetScrew, build_detailed_set_screw
from .socket_bolt import DetailedSocketScrew, build_detailed_socket_screw
from .diagnostics import HelicalDiagnostics, HelicalThreadResult
from .errors import HelicalConstructionError
from .parameters import HelicalParameterError
from .parameters import (
    VALIDATED_REGION,
    ConstructionParameters,
    ConstructionStrategy,
    HelicalProfile,
    HelicalThreadParameters,
    resolve_profile,
)
from .validation import validate_helical_solid
from .metrology import LeadMeasurement, fit_lead_from_phase_samples, measure_brep_lead

__all__ = [
    "VALIDATED_REGION",
    "ConstructionParameters",
    "ConstructionStrategy",
    "HelicalConstructionError",
    "HelicalDiagnostics",
    "HelicalParameterError",
    "HelicalProfile",
    "HelicalThreadParameters",
    "HelicalThreadResult",
    "DetailedHexBolt",
    "DetailedFlangedBolt",
    "DetailedSocketScrew",
    "DetailedCountersunkScrew",
    "DetailedSetScrew",
    "build_detailed_hex_head_fastener",
    "build_detailed_flanged_hex_head_fastener",
    "build_detailed_socket_screw",
    "build_detailed_countersunk_screw",
    "build_detailed_set_screw",
    "build_helical_thread",
    "LeadMeasurement",
    "fit_lead_from_phase_samples",
    "measure_brep_lead",
    "resolve_profile",
    "validate_helical_solid",
]
