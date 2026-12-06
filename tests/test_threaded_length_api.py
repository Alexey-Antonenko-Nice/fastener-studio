"""Authoritative catalogue options and exact nominal threaded-length API tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from fastener_studio.api.catalogue_service import options_payload, selection_payload
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService, cache_identity
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import Catalogue, load_catalogue
from fastener_studio.domain.classification import HeadedSelection
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.export.step import import_step
from support.domain_fixtures import FIXTURE_DIR, dataset_dict, legacy_development_catalogue, parse


def app_for(tmp_path: Path, development: bool = True):
    settings = Settings(
        environment="test",
        catalogue_dir=FIXTURE_DIR,
        development_enabled=development,
        cache_root=tmp_path,
        cache_max_bytes=100_000_000,
        artifact_id_secret="test-secret-0123456789abcdef",
    )
    return create_app(settings, cache_service=CacheService(settings))


def payload(**overrides):
    base = {
        "category": "headed_fastener",
        "head": "hex",
        "drive": "external_hex",
        "diameter_mm": "8",
        "pitch_mm": "1.25",
        "length_mm": "30",
        "thread_coverage": "partial",
        "threaded_length_mm": "16",
        "representation": "simplified",
        "standard": {"system": "SYNTH", "number": "9001"},
    }
    base.update(overrides)
    return base


def test_options_expose_exact_thread_lengths_and_partial_only_lengths() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    hex_options = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "hex", "drive": "external_hex", "diameter_mm": "8", "pitch_mm": "1.25", "length_mm": "30"},
        development=True,
    )
    assert hex_options["options"]["thread_length_options"] == [
        {"thread_coverage": "full"},
        {"thread_coverage": "partial", "threaded_length_mm": "16.0"},
    ]
    button_options = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "button", "drive": "internal_hex", "diameter_mm": "6", "pitch_mm": "1.0", "length_mm": "30"},
        development=True,
    )
    assert button_options["options"]["thread_length_options"] == [
        {"thread_coverage": "partial", "threaded_length_mm": "20.0"}
    ]
    assert button_options["options"]["thread_coverages"] == ["partial"]
    exact = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "hex", "drive": "external_hex", "diameter_mm": "8", "pitch_mm": "1.25", "length_mm": "30", "threaded_length_mm": "16"},
        development=True,
    )
    assert exact["options"]["thread_coverages"] == ["partial"]
    assert exact["options"]["thread_length_options"] == [
        {"thread_coverage": "partial", "threaded_length_mm": "16.0"}
    ]
    partial_only = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "hex", "drive": "external_hex", "diameter_mm": "8", "pitch_mm": "1.25", "length_mm": "30", "thread_coverage": "partial"},
        development=True,
    )
    assert partial_only["options"]["thread_length_options"] == [
        {"thread_coverage": "partial", "threaded_length_mm": "16.0"}
    ]
    unavailable = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "hex", "drive": "external_hex", "diameter_mm": "8", "pitch_mm": "1.25", "length_mm": "30", "threaded_length_mm": "17"},
        development=True,
    )
    assert unavailable["options"]["thread_length_options"] == []
    assert unavailable["options"]["thread_coverages"] == []


def test_exact_selection_resolves_metadata_and_canonical_units() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    selection, representation = selection_payload(payload(threaded_length_mm="16.00"))
    assert isinstance(selection, HeadedSelection)
    assert selection.threaded_length_um == 16000
    assert representation == "simplified"
    resolved = resolve(catalogue, selection)
    assert resolved.thread is not None
    assert resolved.thread.coverage == "partial"
    assert resolved.thread.threaded_length_um == 16000
    assert resolved.selection["threaded_length_um"] == 16000


def test_contradictory_coverage_and_unavailable_exact_length_are_rejected() -> None:
    selection, _ = selection_payload(payload())
    catalogue = load_catalogue(FIXTURE_DIR)
    with pytest.raises(Exception):
        selection_payload(payload(thread_coverage="full"))
    with pytest.raises(Exception):
        resolve(catalogue, type(selection)(
            head=selection.head,
            drive=selection.drive,
            diameter_um=selection.diameter_um,
            pitch_um=selection.pitch_um,
            length_um=selection.length_um,
            thread_coverage="partial",
            threaded_length_um=17000,
            standard_preference=selection.standard_preference,
        ))


def test_pitch_options_are_filtered_by_length_and_thread_criteria() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    partial = options_payload(
        catalogue,
        {
            "category": "headed_fastener",
            "head": "hex",
            "drive": "external_hex",
            "diameter_mm": "8.0",
            "length_mm": "40.0",
            "thread_coverage": "partial",
            "threaded_length_mm": "22.0",
        },
        development=True,
    )
    assert partial["options"]["pitches_mm"] == ["1.25"]
    assert [item["number"] for item in partial["standards"]] == ["9001"]
    full = options_payload(
        catalogue,
        {
            "category": "headed_fastener",
            "head": "hex",
            "drive": "external_hex",
            "diameter_mm": "8.0",
            "length_mm": "40.0",
            "thread_coverage": "full",
        },
        development=True,
    )
    assert full["options"]["pitches_mm"] == ["1.25"]
    assert {item["number"] for item in full["standards"]} == {"9001", "9002"}
    nut = options_payload(
        catalogue,
        {"category": "nut", "nut_geometry": "flanged", "diameter_mm": "10.0"},
        development=True,
    )
    assert nut["options"]["pitches_mm"] == ["1.25", "1.5"]


def test_m16_wrench_series_options_and_explicit_resolution() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    options = options_payload(
        catalogue,
        {"category": "headed_fastener", "head": "flanged_hex", "drive": "external_hex", "diameter_mm": "16"},
        development=True,
    )
    numbers = {item["number"] for item in options["standards"]}
    assert {"9090", "9091", "9092"} <= numbers
    assert all(item.get("dataset_revision") for item in options["standards"])
    widths = {}
    for number in ("9090", "9091", "9092"):
        resolved = resolve(
            catalogue,
            HeadedSelection(
                head="flanged_hex",
                drive="external_hex",
                diameter_um=16000,
                pitch_um=2000,
                length_um=40000,
                thread_coverage="full",
                standard_preference=StandardPreference("SYNTH", number),
            ),
        )
        widths[number] = resolved.dimensions["width_across_flats"].value_um
    assert widths == {"9090": 24000, "9091": 21000, "9092": 22000}


def test_omitted_partial_length_is_ambiguous_when_candidates_differ(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = legacy_development_catalogue()
    client = app.test_client()
    response = client.post(
        "/api/v1/resolve",
        json={
            "category": "headed_fastener",
            "head": "hex",
            "drive": "external_hex",
            "diameter_mm": "8",
            "pitch_mm": "1.25",
            "length_mm": "40",
            "thread_coverage": "partial",
        },
    )
    assert response.status_code == 409
    error = response.get_json()["error"]
    assert error["fields"] == ["threaded_length_mm"]
    assert {candidate["threaded_length_mm"] for candidate in error["details"]["candidates"]} == {"22.0", "24.0"}
    assert all("width_across_flats" in candidate["dimensions"] for candidate in error["details"]["candidates"])


def test_unique_partial_length_still_resolves_for_backward_compatibility(tmp_path: Path) -> None:
    client = app_for(tmp_path).test_client()
    body = payload(
        head="button",
        drive="internal_hex",
        diameter_mm="6",
        pitch_mm="1.0",
        length_mm="30",
        standard={"system": "SYNTH", "number": "9095"},
    )
    body.pop("threaded_length_mm")
    response = client.post("/api/v1/resolve", json=body)
    assert response.status_code == 200
    assert response.get_json()["thread"]["nominal_threaded_length_mm"] == "20.0"


def test_resolve_and_generate_api_errors_for_invalid_threaded_lengths(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = legacy_development_catalogue()
    client = app.test_client()
    for value in ("0", "-1", "1e2", "many", True):
        response = client.post("/api/v1/resolve", json=payload(threaded_length_mm=value))
        assert response.status_code in {400, 422}, (value, response.get_json())
    response = client.post("/api/v1/resolve", json=payload(thread_coverage="full"))
    assert response.status_code == 422
    full_payload = payload(thread_coverage="full")
    full_payload.pop("threaded_length_mm")
    full = client.post("/api/v1/resolve", json=full_payload)
    assert full.status_code == 200
    assert full.get_json()["thread"]["threaded_length_status"] == "full_length"
    response = client.post("/api/v1/resolve", json=payload(threaded_length_mm="17"))
    assert response.status_code == 422
    resolved = client.post("/api/v1/resolve", json=payload(threaded_length_mm="16.00"))
    assert resolved.status_code == 200
    body = resolved.get_json()
    assert body["selection"]["threaded_length_um"] == 16000
    assert body["nominal"]["length_reference"] == "from_bearing_face"
    assert body["nominal"]["overall_length_mm"] == "35.3"
    assert body["thread"] == {
        "coverage": "partial",
        "nominal_threaded_length_mm": "16.0",
        "threaded_length_status": "exact_nominal",
    }
    assert body["requested_representation"] == "simplified"
    response = client.post(
        "/api/v1/resolve",
        json={
            "category": "set_screw",
            "point": "cup",
            "drive": "internal_hex",
            "diameter_mm": "6",
            "pitch_mm": "1",
            "length_mm": "8",
            "threaded_length_mm": "4",
        },
    )
    assert response.status_code == 400


def test_options_reject_exact_length_with_full_coverage(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = legacy_development_catalogue()
    client = app.test_client()
    response = client.post(
        "/api/v1/catalogue/options",
        json={
            "category": "headed_fastener",
            "head": "hex",
            "drive": "external_hex",
            "diameter_mm": "8",
            "pitch_mm": "1.25",
            "length_mm": "30",
            "thread_coverage": "full",
            "threaded_length_mm": "16",
        },
    )
    assert response.status_code == 422


def test_resolved_thread_status_for_nuts_set_screws_washers_and_countersunk(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = legacy_development_catalogue()
    client = app.test_client()
    nut = client.post("/api/v1/resolve", json={"category": "nut", "nut_geometry": "flanged", "diameter_mm": "8", "pitch_mm": "1.25"}).get_json()
    assert nut["thread"]["threaded_length_status"] == "not_applicable"
    assert nut["thread"]["nominal_threaded_length_mm"] is None
    set_screw = client.post("/api/v1/resolve", json={"category": "set_screw", "point": "cup", "drive": "internal_hex", "diameter_mm": "5", "pitch_mm": "0.8", "length_mm": "8", "standard": {"system": "SYNTH", "number": "9020"}}).get_json()
    assert set_screw["thread"]["threaded_length_status"] == "full_length"
    assert set_screw["thread"]["nominal_threaded_length_mm"] == "8.0"
    washer = client.post("/api/v1/resolve", json={"category": "washer", "washer_geometry": "large_flat", "diameter_mm": "8"}).get_json()
    assert washer["thread"] == {"coverage": None, "nominal_threaded_length_mm": None, "threaded_length_status": "not_applicable"}
    countersunk = client.post(
        "/api/v1/resolve",
        json={"category": "headed_fastener", "head": "countersunk", "drive": "phillips", "diameter_mm": "6", "pitch_mm": "1", "length_mm": "20", "thread_coverage": "full", "standard": {"system": "SYNTH", "number": "9077"}},
    ).get_json()
    assert countersunk["nominal"]["length_reference"] == "including_head"
    assert countersunk["thread"]["threaded_length_status"] == "not_established"


def test_m16_without_preference_returns_ordered_standard_ambiguity(tmp_path: Path) -> None:
    client = app_for(tmp_path).test_client()
    options = client.post(
        "/api/v1/catalogue/options",
        json={"category": "headed_fastener", "head": "flanged_hex", "drive": "external_hex", "diameter_mm": "16"},
    ).get_json()
    assert options["standard_ambiguous"] is True
    assert [item["number"] for item in options["standards"]] == ["9090", "9091", "9092"]
    request = {
        "category": "headed_fastener",
        "head": "flanged_hex",
        "drive": "external_hex",
        "diameter_mm": "16",
        "pitch_mm": "2",
        "length_mm": "40",
        "thread_coverage": "full",
    }
    response = client.post("/api/v1/resolve", json=request)
    assert response.status_code == 409
    error = response.get_json()["error"]
    assert error["code"] == "ambiguous_standard"
    assert error["details"]["ambiguity_kind"] == "standard_identity"
    candidates = error["details"]["candidates"]
    assert [candidate["number"] for candidate in candidates] == ["9090", "9091", "9092"]
    assert [candidate["dimensions"]["width_across_flats"] for candidate in candidates] == ["24.0", "21.0", "22.0"]
    assert all(candidate["dataset_revision"] for candidate in candidates)
    assert all(candidate["nominal"]["diameter_mm"] == "16.0" for candidate in candidates)
    explicit_dataset = client.post(
        "/api/v1/resolve",
        json={**request, "standard": {"system": "SYNTH", "number": "9091", "dataset_id": "synth-flange-hex-wrench-9091"}},
    )
    assert explicit_dataset.status_code == 200
    assert explicit_dataset.get_json()["standard"]["dataset_id"] == "synth-flange-hex-wrench-9091"


def test_options_do_not_advertise_standards_without_a_compatible_length(tmp_path: Path) -> None:
    client = app_for(tmp_path).test_client()
    response = client.post(
        "/api/v1/catalogue/options",
        json={
            "category": "headed_fastener",
            "head": "button",
            "drive": "internal_hex",
            "diameter_mm": "12",
            "length_mm": "8",
        },
    ).get_json()
    assert response["available"] is False
    assert response["standards"] == []
    assert response["options"]["lengths_mm"] == []


def test_iso_and_non_iso_candidates_are_ordered_and_ambiguous_at_api_boundary(tmp_path: Path) -> None:
    import copy

    iso = copy.deepcopy(dataset_dict())
    iso["dataset_id"] = "synth-iso-4017"
    iso["standard"] = {"system": "ISO", "number": "4017", "edition": "2022"}
    iso["provenance"]["publication"]["catalogue_scope"] = "development"
    din = copy.deepcopy(dataset_dict())
    din["dataset_id"] = "synth-din-933"
    din["standard"] = {"system": "DIN", "number": "933", "edition": "1987"}
    din["provenance"]["publication"]["catalogue_scope"] = "development"
    catalogue = Catalogue((parse(iso), parse(din)))
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = catalogue
    client = app.test_client()
    options = client.post(
        "/api/v1/catalogue/options",
        json={"category": "headed_fastener", "head": "hex", "drive": "external_hex"},
    ).get_json()
    assert options["standard_ambiguous"] is True
    assert [item["system"] for item in options["standards"]] == ["ISO", "DIN"]
    request = {
        "category": "headed_fastener",
        "head": "hex",
        "drive": "external_hex",
        "diameter_mm": "6",
        "pitch_mm": "1",
        "length_mm": "20",
        "thread_coverage": "full",
    }
    response = client.post("/api/v1/resolve", json=request)
    assert response.status_code == 409
    candidates = response.get_json()["error"]["details"]["candidates"]
    assert [candidate["system"] for candidate in candidates] == ["ISO", "DIN"]
    for number, dataset_id in (("4017", "synth-iso-4017"), ("933", "synth-din-933")):
        explicit = client.post(
            "/api/v1/resolve",
            json={**request, "standard": {"system": "ISO" if number == "4017" else "DIN", "number": number}},
        )
        assert explicit.status_code == 200, explicit.get_json()
        assert explicit.get_json()["standard"]["dataset_id"] == dataset_id


def test_ambiguous_m16_generation_is_rejected_before_worker(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    client = app.test_client()
    request = {
        "category": "headed_fastener",
        "head": "flanged_hex",
        "drive": "external_hex",
        "diameter_mm": "16",
        "pitch_mm": "2",
        "length_mm": "40",
        "thread_coverage": "full",
    }
    response = client.post("/api/v1/generate", json=request)
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "ambiguous_standard"
    assert not list(tmp_path.rglob("*.step"))
    assert app.extensions["fastener_studio.cache"]._client.last_process is None


def test_nut_and_washer_progressive_options_are_reachable() -> None:
    catalogue = load_catalogue(FIXTURE_DIR)
    nut_root = options_payload(catalogue, {"category": "nut"}, development=True)["options"]
    assert {"hex", "thin_hex", "flanged"} <= set(nut_root["nut_forms"])
    nut = options_payload(catalogue, {"category": "nut", "nut_geometry": "flanged"}, development=True)["options"]
    assert "8.0" in nut["diameters_mm"]
    nut_size = options_payload(catalogue, {"category": "nut", "nut_geometry": "flanged", "diameter_mm": "8"}, development=True)["options"]
    assert "1.25" in nut_size["pitches_mm"]
    washer_root = options_payload(catalogue, {"category": "washer"}, development=True)["options"]
    assert {"flat", "large_flat"} <= set(washer_root["washer_forms"])
    washer = options_payload(catalogue, {"category": "washer", "washer_geometry": "large_flat"}, development=True)["options"]
    assert "8.0" in washer["diameters_mm"]
    assert washer["thread_coverages"] == []


def test_production_rejects_exact_partial_selection(tmp_path: Path) -> None:
    client = app_for(tmp_path, development=False).test_client()
    assert client.post("/api/v1/resolve", json=payload()).status_code in {403, 404}
    assert client.post("/api/v1/generate", json=payload()).status_code in {403, 404}


@pytest.mark.cad
def test_real_exact_partial_generation_artifact_and_warm_cache(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    client = app.test_client()
    body = payload(
        head="button",
        drive="internal_hex",
        diameter_mm="6",
        pitch_mm="1.0",
        length_mm="30",
        threaded_length_mm="20",
        representation="visual",
        standard={"system": "SYNTH", "number": "9095"},
    )
    first = client.post("/api/v1/generate", json=body)
    assert first.status_code == 200, first.get_json()
    generated = first.get_json()
    assert generated["selection"]["threaded_length_um"] == 20000
    assert generated["cache"]["hit"] is False
    assert generated["standard"]["dataset_id"] == "synth-button-9095"
    download = client.get(generated["artifact"]["download_url"])
    assert download.status_code == 200
    target = tmp_path / "exact-button.step"
    target.write_bytes(download.data)
    imported = import_step(target)
    assert len(imported.Solids()) == 1
    assert imported.isValid()
    assert sum(1 for face in imported.Faces() if face.geomType() == "REVOLUTION") == 1
    metadata = client.get(generated["artifact"]["metadata_url"])
    assert metadata.status_code == 200
    assert metadata.get_json()["selection"]["threaded_length_um"] == 20000
    assert metadata.get_json()["artifact"]["sha256"] == generated["artifact"]["sha256"]
    second = client.post("/api/v1/generate", json=body)
    assert second.status_code == 200
    assert second.get_json()["cache"]["hit"] is True
    assert second.get_json()["artifact"]["sha256"] == generated["artifact"]["sha256"]


def test_cache_identity_separates_full_and_exact_partial() -> None:
    from fastener_studio.domain.policy import GenerationPolicy

    catalogue = load_catalogue(FIXTURE_DIR)
    exact, _ = selection_payload(payload())
    full_payload = payload(thread_coverage="full")
    full_payload.pop("threaded_length_mm")
    full, _ = selection_payload(full_payload)
    exact_resolved = resolve(catalogue, exact)
    full_resolved = resolve(catalogue, full)
    key = lambda value: cache_identity(
        value, {"thread_representation": "simplified"}, GenerationPolicy.DEVELOPMENT
    )[0]
    assert key(exact_resolved) != key(full_resolved)
    assert key(exact_resolved) != cache_identity(
        exact_resolved, {"thread_representation": "visual"}, GenerationPolicy.DEVELOPMENT
    )[0]
    omitted_payload = payload()
    omitted_payload.pop("threaded_length_mm")
    omitted, _ = selection_payload(omitted_payload)
    assert omitted.threaded_length_um is None
    assert key(exact_resolved) == key(resolve(catalogue, omitted))


@pytest.mark.cad
def test_exact_and_unqualified_unique_partial_share_cache_both_orders(tmp_path: Path) -> None:
    base = payload(
        head="button",
        drive="internal_hex",
        diameter_mm="6",
        pitch_mm="1.0",
        length_mm="30",
        representation="simplified",
        standard={"system": "SYNTH", "number": "9095"},
    )
    exact = dict(base, threaded_length_mm="20")
    omitted = dict(base)
    omitted.pop("threaded_length_mm")
    for order, (first, second) in enumerate(((exact, omitted), (omitted, exact))):
        app = app_for(tmp_path / f"order-{order}")
        client = app.test_client()
        a = client.post("/api/v1/generate", json=first)
        b = client.post("/api/v1/generate", json=second)
        assert a.status_code == 200 and b.status_code == 200
        a_body, b_body = a.get_json(), b.get_json()
        assert a_body["cache"]["hit"] is False
        assert b_body["cache"]["hit"] is True
        assert a_body["artifact"]["sha256"] == b_body["artifact"]["sha256"]
        assert a_body["artifact"]["id"] != b_body["artifact"]["id"]
        assert ("threaded_length_um" in a_body["selection"]) == ("threaded_length_mm" in first)
        assert ("threaded_length_um" in b_body["selection"]) == ("threaded_length_mm" in second)
        assert client.get(a_body["artifact"]["download_url"]).status_code == 200
        assert client.get(b_body["artifact"]["download_url"]).status_code == 200


def test_legacy_ambiguous_artifact_token_is_rejected_not_reassigned(tmp_path: Path) -> None:
    app = app_for(tmp_path)
    signer = app.extensions["fastener_studio.artifact_signer"]
    selection = {
        "category": "headed_fastener",
        "head": "flanged_hex",
        "drive": "external_hex",
        "diameter_um": 16000,
        "pitch_um": 2000,
        "length_um": 40000,
        "thread_coverage": "full",
    }
    token = signer.issue(selection, "simplified", "development", "0" * 64, "0" * 64, 1)
    response = app.test_client().get(f"/api/v1/artifacts/{token}")
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "artifact_not_found"


def test_multiple_editions_are_explicitly_ambiguous_at_api_boundary(tmp_path: Path) -> None:
    import copy

    first = copy.deepcopy(dataset_dict())
    first["dataset_id"] = "synth-iso-4017-2012"
    first["standard"] = {"system": "ISO", "number": "4017", "edition": "2012"}
    first["provenance"]["publication"]["catalogue_scope"] = "development"
    second = copy.deepcopy(dataset_dict())
    second["dataset_id"] = "synth-iso-4017-2022"
    second["standard"] = {"system": "ISO", "number": "4017", "edition": "2022"}
    second["provenance"]["publication"]["catalogue_scope"] = "development"
    app = app_for(tmp_path)
    app.extensions["fastener_studio.catalogue"] = Catalogue((parse(first), parse(second)))
    client = app.test_client()
    request = {
        "category": "headed_fastener",
        "head": "hex",
        "drive": "external_hex",
        "diameter_mm": "6",
        "pitch_mm": "1",
        "length_mm": "20",
        "thread_coverage": "full",
    }
    response = client.post("/api/v1/resolve", json=request)
    assert response.status_code == 409
    candidates = response.get_json()["error"]["details"]["candidates"]
    assert {c["edition"] for c in candidates} == {"2012", "2022"}
    assert all("width_across_flats" in candidate["dimensions"] for candidate in candidates)
    for edition in ("2012", "2022"):
        explicit = client.post(
            "/api/v1/resolve",
            json={**request, "standard": {"system": "ISO", "number": "4017", "edition": edition}},
        )
        assert explicit.status_code == 200, explicit.get_json()
        assert explicit.get_json()["standard"]["edition"] == edition
