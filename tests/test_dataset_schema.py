"""Dataset schema validation: every refusal names the dataset and the field."""

from __future__ import annotations

import json

import pytest

from fastener_studio.domain.dataset import dataset_from_mapping, load_dataset_file
from fastener_studio.domain.errors import DatasetValidationError
from support.domain_fixtures import dataset_dict, parse, production_eligible


def assert_invalid(document, field_prefix: str) -> DatasetValidationError:
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    error = caught.value
    assert error.field is not None, error
    assert error.field.startswith(field_prefix), (error.field, field_prefix)
    return error


def washer_document() -> dict:
    document = dataset_dict()
    document["category"] = "washer"
    document["variants"] = [{"geometry": "flat"}]
    document["sizes"] = [
        {
            "diameter": "8.0",
            "dimensions": {
                "hole_diameter": {"nominal": "8.4"},
                "external_diameter": {"nominal": "16.0"},
                "thickness": {"nominal": "1.6"},
            },
        }
    ]
    document.pop("thread")
    document.pop("rules")
    return document


def nut_document() -> dict:
    document = dataset_dict()
    document["category"] = "nut"
    document["variants"] = [{"geometry": "hex"}]
    document["sizes"] = [
        {
            "diameter": "8.0",
            "pitch": "1.25",
            "dimensions": {
                "width_across_flats": {"nominal": "13.0"},
                "nut_height": {"nominal": "6.5"},
            },
        }
    ]
    document.pop("rules")
    return document


# --------------------------------------------------------------------------- #
# Valid documents
# --------------------------------------------------------------------------- #


def test_valid_dataset_parses_and_records_identity() -> None:
    dataset = parse(dataset_dict())
    assert dataset.standard.designation == "SYNTH 9000:2020"
    assert dataset.standard.dataset_id == "synth-test-9000"
    assert dataset.standard.dataset_revision == "2026-11-27.1"
    assert dataset.standard.schema_version == "1.2"
    assert dataset.category.value == "headed_fastener"
    assert dataset.diameters_um == (6000,)
    assert dataset.pitches_um(6000) == (1000,)


def test_dimension_sources_are_preserved() -> None:
    dataset = parse(dataset_dict())
    size = dataset.size(6000, 1000)
    assert size is not None
    assert size.dimensions["width_across_flats"].nominal == 10000
    assert size.dimensions["width_across_flats"].minimum == 9780
    assert size.dimensions["width_across_flats"].maximum == 10000
    assert size.dimensions["width_across_flats"].nominal == 10000
    assert size.dimensions["width_across_flats"].minimum == 9780
    assert size.dimensions["width_across_flats"].maximum == 10000
    assert size.dimensions["head_height"].nominal == 4000
    assert size.dimensions["head_height"].cad is None


def test_partial_thread_lengths_are_explicit_data() -> None:
    dataset = parse(dataset_dict())
    size = dataset.size(6000, 1000)
    assert size is not None
    option = size.length_option(30000)
    assert option is not None
    assert option.partial_thread_length_um == 15000


def test_synthetic_dataset_is_not_production_eligible() -> None:
    dataset = parse(dataset_dict())
    assert dataset.production_supported is False
    assert dataset.production_blockers


def test_verified_and_permitted_dataset_is_production_eligible() -> None:
    dataset = parse(production_eligible(dataset_dict()))
    assert dataset.production_supported is True
    assert dataset.production_blockers == ()


# --------------------------------------------------------------------------- #
# Structural failures
# --------------------------------------------------------------------------- #


def test_non_object_document_is_rejected() -> None:
    with pytest.raises(DatasetValidationError):
        dataset_from_mapping([], origin="<test>")  # type: ignore[arg-type]


def test_unsupported_schema_version_is_rejected() -> None:
    document = dataset_dict()
    document["schema_version"] = "2.0"
    assert_invalid(document, "schema_version")


def test_missing_schema_version_is_rejected() -> None:
    document = dataset_dict()
    del document["schema_version"]
    assert_invalid(document, "schema_version")


def test_unknown_top_level_field_is_rejected() -> None:
    document = dataset_dict()
    document["geometry"] = "hex"
    assert_invalid(document, "dataset")


def test_unknown_standard_field_is_rejected() -> None:
    document = dataset_dict()
    document["standard"]["revision"] = "x"
    assert_invalid(document, "standard")


def test_invalid_standard_number_is_rejected() -> None:
    document = dataset_dict()
    document["standard"]["number"] = "abc"
    assert_invalid(document, "standard")


def test_upper_case_dataset_id_is_rejected() -> None:
    document = dataset_dict()
    document["dataset_id"] = "Synth-Test-9000"
    assert_invalid(document, "dataset_id")


def test_unsupported_units_are_rejected() -> None:
    document = dataset_dict()
    document["units"] = "cm"
    assert_invalid(document, "units")


def test_missing_provenance_is_rejected() -> None:
    document = dataset_dict()
    del document["provenance"]
    assert_invalid(document, "dataset")


def test_provenance_notes_must_be_text_array() -> None:
    document = dataset_dict()
    document["provenance"]["notes"] = "a note"
    assert_invalid(document, "provenance.notes")


# --------------------------------------------------------------------------- #
# Numeric failures
# --------------------------------------------------------------------------- #


def test_non_finite_dimension_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"]["nominal"] = float("nan")
    assert_invalid(document, "sizes[0].dimensions.head_height")


@pytest.mark.parametrize("bad", ["1.2345", "abc", -1, 0])
def test_invalid_dimension_values_are_rejected(bad) -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"]["nominal"] = bad
    assert_invalid(document, "sizes[0].dimensions.head_height")


def test_contradictory_min_and_max_are_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {"min": "5.0", "max": "4.0"}
    assert_invalid(document, "sizes[0].dimensions.head_height")


def test_nominal_outside_min_max_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["head_height"] = {"nominal": "9.0", "max": "4.0"}
    assert_invalid(document, "sizes[0].dimensions.head_height")


# --------------------------------------------------------------------------- #
# Classification-specific failures
# --------------------------------------------------------------------------- #


def test_invalid_head_drive_variant_is_rejected() -> None:
    document = dataset_dict()
    document["variants"] = [{"head": "cheese", "drive": "internal_hex"}]
    assert_invalid(document, "variants[0]")


def test_duplicate_variants_are_rejected() -> None:
    document = dataset_dict()
    document["variants"] = [
        {"head": "hex", "drive": "external_hex"},
        {"head": "hex", "drive": "external_hex"},
    ]
    assert_invalid(document, "variants")


def test_unknown_variant_field_is_rejected() -> None:
    document = dataset_dict()
    document["variants"] = [{"head": "hex", "drive": "external_hex", "point": "flat"}]
    assert_invalid(document, "variants[0]")


def test_set_screw_with_external_hex_drive_is_rejected() -> None:
    document = dataset_dict()
    document["category"] = "set_screw"
    document["variants"] = [{"point": "flat", "drive": "external_hex"}]
    assert_invalid(document, "variants[0]")


def test_nut_with_lengths_is_rejected() -> None:
    document = nut_document()
    document["sizes"][0]["lengths"] = [{"length": "20", "thread_coverage": ["full"]}]
    assert_invalid(document, "sizes[0]")


def test_nut_with_head_variant_is_rejected() -> None:
    document = nut_document()
    document["variants"] = [{"head": "hex"}]
    assert_invalid(document, "variants[0]")


def test_washer_with_pitch_is_rejected() -> None:
    document = washer_document()
    document["sizes"][0]["pitch"] = "1.25"
    assert_invalid(document, "sizes[0]")


def test_washer_with_thread_block_is_rejected() -> None:
    document = washer_document()
    document["thread"] = {"series": "metric", "direction": "right"}
    assert_invalid(document, "thread")


def test_washer_hole_not_smaller_than_external_diameter_is_rejected() -> None:
    document = washer_document()
    document["sizes"][0]["dimensions"]["hole_diameter"] = {"nominal": "16.0"}
    assert_invalid(document, "sizes[0]")


def test_washer_hole_not_larger_than_associated_diameter_is_rejected() -> None:
    document = washer_document()
    document["sizes"][0]["dimensions"]["hole_diameter"] = {"nominal": "7.9"}
    assert_invalid(document, "sizes[0]")


# --------------------------------------------------------------------------- #
# Dimensions and required data
# --------------------------------------------------------------------------- #


def test_missing_required_dimension_is_rejected() -> None:
    document = dataset_dict()
    del document["sizes"][0]["dimensions"]["head_height"]
    assert_invalid(document, "sizes[0]")


def test_inapplicable_dimension_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["countersink_angle_deg"] = {"nominal": "90"}
    assert_invalid(document, "sizes[0]")


def test_countersunk_head_requires_countersink_angle() -> None:
    document = dataset_dict()
    document["variants"] = [{"head": "countersunk", "drive": "phillips"}]
    document["sizes"][0]["dimensions"] = {
        "head_diameter": {"nominal": "12.0"},
        "head_height": {"nominal": "3.0"},
    }
    assert_invalid(document, "sizes[0]")


def test_unknown_dimension_field_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"]["thread_length_b"] = {"nominal": "12"}
    assert_invalid(document, "sizes[0].dimensions")


def test_duplicate_size_combinations_are_rejected() -> None:
    document = dataset_dict()
    document["sizes"].append(json.loads(json.dumps(document["sizes"][0])))
    assert_invalid(document, "sizes")


# --------------------------------------------------------------------------- #
# Length rules
# --------------------------------------------------------------------------- #


def test_duplicate_lengths_are_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["lengths"].append({"length": "20", "thread_coverage": ["full"]})
    assert_invalid(document, "lengths[2]")


def test_partial_coverage_without_thread_length_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["lengths"][1].pop("threaded_length")
    assert_invalid(document, "lengths[1]")


def test_threaded_length_not_shorter_than_nominal_length_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["lengths"][1]["threaded_length"] = "30"
    assert_invalid(document, "lengths[1]")


def test_threaded_length_without_partial_coverage_is_rejected() -> None:
    document = dataset_dict()
    document["sizes"][0]["lengths"][0]["threaded_length"] = "10"
    assert_invalid(document, "lengths[0]")


def test_rules_coverage_must_match_lengths() -> None:
    document = dataset_dict()
    document["rules"]["thread_coverage"] = ["full"]
    assert_invalid(document, "rules.thread_coverage")


def test_unknown_length_reference_is_rejected() -> None:
    document = dataset_dict()
    document["rules"]["length_reference"] = "guess"
    assert_invalid(document, "rules.length_reference")


# --------------------------------------------------------------------------- #
# Provenance and publication
# --------------------------------------------------------------------------- #


def test_verified_dataset_requires_date_and_verifier() -> None:
    document = dataset_dict()
    document["provenance"]["verification"] = {"status": "verified"}
    assert_invalid(document, "provenance.verification")


def test_unverified_dataset_must_not_claim_verification_date() -> None:
    document = dataset_dict()
    document["provenance"]["verification"] = {
        "status": "unverified",
        "date": "2026-11-27",
        "verifier": "someone",
    }
    assert_invalid(document, "provenance.verification")


def test_invalid_verification_date_is_rejected() -> None:
    document = dataset_dict()
    document["provenance"]["verification"] = {
        "status": "verified",
        "date": "27/11/2026",
        "verifier": "someone",
    }
    assert_invalid(document, "provenance.verification.date")


def test_invalid_reuse_status_is_rejected() -> None:
    document = dataset_dict()
    document["provenance"]["publication"] = {"reuse_status": "public"}
    assert_invalid(document, "provenance.publication.reuse_status")


# --------------------------------------------------------------------------- #
# File loading
# --------------------------------------------------------------------------- #


def test_malformed_json_file_reports_the_origin(tmp_path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(DatasetValidationError) as caught:
        load_dataset_file(path)
    assert str(path) in caught.value.details["origin"]
    assert "JSON" in caught.value.message


def test_missing_file_is_reported(tmp_path) -> None:
    with pytest.raises(DatasetValidationError):
        load_dataset_file(tmp_path / "missing.json")


def test_error_identifies_dataset_and_field() -> None:
    document = dataset_dict()
    document["units"] = "inch"
    error = assert_invalid(document, "units")
    assert error.dataset_id == "synth-test-9000"
    assert error.details["origin"] == "<memory>"

# --------------------------------------------------------------------------- #
# Schema 1.2: hexagonal generator dimensions
# --------------------------------------------------------------------------- #


def hex_dimension_document(**dimensions) -> dict:
    document = dataset_dict()
    document["sizes"][0]["dimensions"].update(dimensions)
    return document


def test_schema_1_2_accepts_hexagonal_generator_dimensions() -> None:
    document = hex_dimension_document(
        transition_radius={"nominal": "0.25"},
        bearing_face_diameter={"nominal": "8.7"},
        bearing_face_height={"nominal": "0.5"},
        head_chamfer_angle_deg={"nominal": "30"},
        shank_diameter={"nominal": "6.0"},
        transition_envelope_diameter={"nominal": "8.7"},
        end_chamfer_length={"nominal": "0.8"},
        end_chamfer_angle_deg={"nominal": "40"},
    )
    dataset = parse(document)
    size = dataset.size(6000, 1000)
    assert size is not None
    assert size.dimensions["head_chamfer_angle_deg"].nominal == 30000
    assert size.dimensions["bearing_face_diameter"].nominal == 8700
    assert size.dimensions["end_chamfer_angle_deg"].nominal == 40000


def test_schema_1_1_is_no_longer_accepted() -> None:
    document = dataset_dict()
    document["schema_version"] = "1.1"
    assert_invalid(document, "schema_version")


def test_bearing_face_dimensions_must_be_declared_together() -> None:
    assert_invalid(
        hex_dimension_document(bearing_face_diameter={"nominal": "8.7"}),
        "sizes[0].dimensions.bearing_face_diameter",
    )
    assert_invalid(
        hex_dimension_document(bearing_face_height={"nominal": "0.5"}),
        "sizes[0].dimensions.bearing_face_diameter",
    )


def test_bearing_face_must_be_circular_and_larger_than_the_body() -> None:
    assert_invalid(
        hex_dimension_document(
            bearing_face_diameter={"nominal": "10.5"},
            bearing_face_height={"nominal": "0.5"},
        ),
        "sizes[0].dimensions.bearing_face_diameter",
    )
    assert_invalid(
        hex_dimension_document(
            bearing_face_diameter={"nominal": "5.5"},
            bearing_face_height={"nominal": "0.5"},
        ),
        "sizes[0].dimensions.bearing_face_diameter",
    )
    assert_invalid(
        hex_dimension_document(
            bearing_face_diameter={"nominal": "8.7"},
            bearing_face_height={"nominal": "4.0"},
        ),
        "sizes[0].dimensions.bearing_face_height",
    )


def test_partial_threading_requires_an_explicit_shank_diameter() -> None:
    document = dataset_dict()
    document["sizes"][0]["dimensions"].pop("shank_diameter")
    assert_invalid(document, "sizes[0].dimensions.shank_diameter")


def test_enlarged_shank_diameter_is_a_valid_geometric_input() -> None:
    document = hex_dimension_document(shank_diameter={"nominal": "7.0"})
    dataset = parse(document)
    size = dataset.size(6000, 1000)
    assert size is not None
    assert size.dimensions["shank_diameter"].nominal == 7000


def test_shank_diameter_must_fit_inside_the_head_or_bearing_face() -> None:
    assert_invalid(
        hex_dimension_document(shank_diameter={"nominal": "11.0"}),
        "sizes[0].dimensions.shank_diameter",
    )
    assert_invalid(
        hex_dimension_document(
            bearing_face_diameter={"nominal": "8.7"},
            bearing_face_height={"nominal": "0.5"},
            shank_diameter={"nominal": "9.0"},
        ),
        "sizes[0].dimensions.shank_diameter",
    )


def test_enlarged_shank_must_fit_the_transition_envelope() -> None:
    assert_invalid(
        hex_dimension_document(
            shank_diameter={"nominal": "7.0"},
            transition_radius={"nominal": "1.0"},
            transition_envelope_diameter={"nominal": "8.0"},
        ),
        "sizes[0].dimensions.transition_radius",
    )
    assert_invalid(
        hex_dimension_document(
            shank_diameter={"nominal": "7.0"},
            transition_radius={"nominal": "2.0"},
        ),
        "sizes[0].dimensions.transition_radius",
    )


def test_end_chamfer_must_fit_inside_the_nominal_threaded_region() -> None:
    document = hex_dimension_document(
        end_chamfer_length={"nominal": "16"},
        end_chamfer_angle_deg={"nominal": "40"},
    )
    assert_invalid(document, "sizes[0].dimensions.end_chamfer_length")


def test_transition_radius_must_leave_room_for_the_unthreaded_shank() -> None:
    document = dataset_dict()
    option = document["sizes"][0]["lengths"][1]
    option["threaded_length"] = "29.9"
    document["sizes"][0]["dimensions"]["transition_radius"] = {"nominal": "0.2"}
    assert_invalid(document, "sizes[0].dimensions.transition_radius")


def test_head_chamfer_must_fit_the_available_head_height() -> None:
    assert_invalid(
        hex_dimension_document(head_chamfer_angle_deg={"nominal": "80"}),
        "sizes[0].dimensions.head_chamfer_angle_deg",
    )
    assert_invalid(
        hex_dimension_document(
            head_chamfer_angle_deg={"nominal": "30"},
            bearing_face_diameter={"nominal": "8.7"},
            bearing_face_height={"nominal": "3.9"},
        ),
        "sizes[0].dimensions.head_chamfer_angle_deg",
    )


def test_head_chamfer_angle_must_be_geometrically_meaningful() -> None:
    assert_invalid(
        hex_dimension_document(head_chamfer_angle_deg={"nominal": "0"}),
        "sizes[0].dimensions.head_chamfer_angle_deg",
    )


def test_transition_envelope_requires_a_radius_and_must_bound_it() -> None:
    assert_invalid(
        hex_dimension_document(transition_envelope_diameter={"nominal": "8.0"}),
        "sizes[0].dimensions.transition_envelope_diameter",
    )
    assert_invalid(
        hex_dimension_document(
            transition_radius={"nominal": "1.0"},
            transition_envelope_diameter={"nominal": "6.5"},
        ),
        "sizes[0].dimensions.transition_radius",
    )
    assert_invalid(
        hex_dimension_document(
            transition_radius={"nominal": "0.25"},
            transition_envelope_diameter={"nominal": "5.0"},
        ),
        "sizes[0].dimensions.transition_envelope_diameter",
    )


def test_end_chamfer_dimensions_must_be_declared_together_and_fit_length() -> None:
    assert_invalid(
        hex_dimension_document(end_chamfer_length={"nominal": "0.8"}),
        "sizes[0].dimensions.end_chamfer_length",
    )
    assert_invalid(
        hex_dimension_document(
            end_chamfer_length={"nominal": "20"},
            end_chamfer_angle_deg={"nominal": "40"},
        ),
        "sizes[0].dimensions.end_chamfer_length",
    )
    assert_invalid(
        hex_dimension_document(
            end_chamfer_length={"nominal": "3.0"},
            end_chamfer_angle_deg={"nominal": "60"},
        ),
        "sizes[0].dimensions.end_chamfer_length",
    )


def test_hexagonal_generator_dimensions_are_not_accepted_on_other_heads() -> None:
    document = dataset_dict()
    document["variants"] = [{"head": "countersunk", "drive": "phillips"}]
    size = document["sizes"][0]
    size["dimensions"] = {
        "head_diameter": {"nominal": "12.0"},
        "head_height": {"nominal": "3.0"},
        "countersink_angle_deg": {"nominal": "90"},
        "head_chamfer_angle_deg": {"nominal": "30"},
    }
    assert_invalid(document, "sizes[0]")
