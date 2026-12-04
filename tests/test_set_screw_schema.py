"""Non-CAD set screw schema tests."""
from pathlib import Path
from fastener_studio.domain.catalogue import load_catalogue
from fastener_studio.domain.classification import SetScrewSelection,PointGeometry,DriveType,ThreadCoverage
from fastener_studio.domain.dataset import SCHEMA_VERSION
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um
from support.domain_fixtures import FIXTURE_DIR
def test_set_screw_schema_and_dimensions():
 c=load_catalogue(FIXTURE_DIR); d=next(x for x in c.datasets if x.standard.dataset_id=="synth-set-screw-9080"); assert d.standard.schema_version=="1.7"; assert SCHEMA_VERSION=="1.7"; assert {v.point for v in d.variants}=={PointGeometry.FLAT,PointGeometry.CONE,PointGeometry.DOG,PointGeometry.CUP}; assert d.provenance.verification_status=="synthetic"
 keys={k for size in d.sizes for k in size.dimensions}; assert {"drive_recess_across_flats","drive_recess_depth","drive_end_chamfer_length"}.issubset(keys)
def test_set_screw_resolution():
 c=load_catalogue(FIXTURE_DIR)
 r=resolve(c,SetScrewSelection(point=PointGeometry.CONE,drive=DriveType.INTERNAL_HEX,diameter_um=parse_length_um("6"),pitch_um=parse_length_um("1"),length_um=parse_length_um("12"),standard_preference=StandardPreference("SYNTH","9080")))
 assert r.thread is not None and r.length is not None and r.length.nominal_um==12000
 assert r.dimensions["point_angle_deg"].value_mdeg==90000
