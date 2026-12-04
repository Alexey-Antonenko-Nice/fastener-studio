"""Wire serializer tests for the trusted worker boundary."""
from pathlib import Path
import pytest
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import HeadedSelection,HeadGeometry,DriveType,ThreadCoverage
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from fastener_studio.domain.wire import resolved_from_wire,resolved_to_wire
from support.domain_fixtures import FIXTURE_DIR

def test_resolved_wire_roundtrip():
 c=load_catalogue(FIXTURE_DIR); M=parse_length_um
 r=resolve(c,HeadedSelection(head=HeadGeometry.HEX,drive=DriveType.EXTERNAL_HEX,diameter_um=M("6"),pitch_um=M("1"),length_um=M("20"),thread_coverage=ThreadCoverage("full"),standard_preference=StandardPreference("SYNTH","9060")))
 r2=resolved_from_wire(resolved_to_wire(r))
 assert r2.category==r.category and r2.standard==r.standard and r2.dimensions==r.dimensions and r2.thread==r.thread and r2.provenance==r.provenance

def test_malformed_wire_is_rejected():
 with pytest.raises(ValueError): resolved_from_wire({})
 with pytest.raises(ValueError): resolved_from_wire({"category":"headed_fastener","unknown":1})
