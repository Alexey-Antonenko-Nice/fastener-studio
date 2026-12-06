"""Explicit catalogue exposure policy and API enforcement tests."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from fastener_studio.api.catalogue_service import catalogue_payload, options_payload
from fastener_studio.app import create_app
from fastener_studio.cad.cache import CacheService, cache_identity
from fastener_studio.config import Settings
from fastener_studio.domain.catalogue import Catalogue
from fastener_studio.domain.classification import (
    DriveType, HeadedSelection, HeadGeometry, ThreadCoverage, selection_to_mapping,
)
from fastener_studio.domain.dataset import (
    CATALOGUE_SCOPES, DatasetValidationError, SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS,
    dataset_from_mapping,
)
from fastener_studio.domain.resolver import resolve
from fastener_studio.domain.standards import StandardPreference
from fastener_studio.domain.units import parse_length_um as MM
from support.domain_fixtures import (
    FIXTURE_DIR, dataset_dict, fixture_catalogue, legacy_development_catalogue, parse,
    production_eligible,
)

MM6 = MM("6.0")


class FakeWorker:
    def __init__(self):
        self.calls = 0

    def generate_fastener(self, resolved, options, request_id, trusted_development,
                          artifact_destination, max_artifact_bytes=None):
        self.calls += 1
        data = b"ISO-10303-21;\nFAKE STEP\n"
        Path(artifact_destination).write_bytes(data)
        return {
            "request_id": request_id,
            "artifact": {"filename": "generated.step", "bytes": len(data),
                         "sha256": hashlib.sha256(data).hexdigest()},
            "actual_representation": options["thread_representation"],
            "resolved_identity": {"variant": dict(resolved.variant.to_dict())},
            "geometry_metadata": {},
            "measurements": {"volume_mm3": 1.0, "bbox_mm": [-3, -3, -3, 3, 3, 3]},
            "validation": {"ok": True},
        }


def app_for(tmp_path: Path, *, development: bool = True, catalogue: Catalogue | None = None):
    settings = Settings(
        environment="test", catalogue_dir=FIXTURE_DIR, development_enabled=development,
        cache_root=tmp_path, cache_max_bytes=100_000_000,
        artifact_id_secret="test-secret-0123456789abcdef",
    )
    worker = FakeWorker()
    app = create_app(settings, cache_service=CacheService(settings, client=worker))
    if catalogue is not None:
        app.extensions["fastener_studio.catalogue"] = catalogue
    return app, worker


def socket_payload(number: str, *, diameter="6.0", length="20.0") -> dict:
    return {
        "category": "headed_fastener", "head": "cylindrical", "drive": "internal_hex",
        "diameter_mm": diameter, "pitch_mm": "1.0", "length_mm": length,
        "thread_coverage": "full",
        "standard": {"system": "SYNTH", "number": number},
    }


def test_schema_scope_values_default_invalid_and_backward_compatibility() -> None:
    assert SCHEMA_VERSION == "1.8"
    assert CATALOGUE_SCOPES == {"test_only", "development", "production"}
    assert SUPPORTED_SCHEMA_VERSIONS == frozenset({"1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8"})

    default = parse(dataset_dict())
    assert default.catalogue_scope == "test_only"

    for scope in sorted(CATALOGUE_SCOPES - {"production"}):
        document = dataset_dict()
        document["provenance"]["publication"]["catalogue_scope"] = scope
        assert parse(document).catalogue_scope == scope

    # Backward-compatible older schema versions without the new field default safely.
    for version in ("1.2", "1.3", "1.4", "1.5", "1.6", "1.7"):
        document = dataset_dict()
        document["schema_version"] = version
        assert parse(document).catalogue_scope == "test_only"

    # A production scope cannot make a synthetic/incomplete dataset production eligible.
    document = dataset_dict()
    document["provenance"]["publication"]["catalogue_scope"] = "production"
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert caught.value.field == "provenance.publication.catalogue_scope"

    document = dataset_dict()
    document["provenance"]["publication"]["catalogue_scope"] = "sometimes"
    with pytest.raises(DatasetValidationError) as caught:
        parse(document)
    assert caught.value.field == "provenance.publication.catalogue_scope"


def test_fixture_dispositions_and_exposed_catalogue_counts() -> None:
    catalogue = fixture_catalogue()
    dev = [d for d in catalogue if d.catalogue_scope == "development"]
    test = [d for d in catalogue if d.catalogue_scope == "test_only"]
    assert len(dev) == 14 and len(test) == 10
    assert "synth-nut-9032" in {d.dataset_id for d in dev}
    assert {"synth-headed-9001", "synth-headed-9050"} <= {d.dataset_id for d in test}
    assert "synth-headed-9010" in {d.dataset_id for d in test}
    assert "synth-socket-9070" in {d.dataset_id for d in dev}
    assert catalogue.production_datasets() == ()
    assert catalogue.exposed_for(development=False).datasets == ()

    exposed = catalogue.exposed_for(development=True)
    assert len(exposed) == 14
    payload = catalogue_payload(exposed, development=True)
    assert len(payload["standards"]) == 14
    assert len(payload["families"]) == 23


def test_test_only_dataset_is_rejected_across_public_api_paths(tmp_path: Path) -> None:
    app, worker = app_for(tmp_path)
    client = app.test_client()

    catalogue = client.get("/api/v1/catalogue").get_json()
    ids = {s["dataset_id"] for s in catalogue["standards"]}
    assert "synth-headed-9010" not in ids
    assert "synth-socket-9070" in ids
    assert "synth-headed-9001" not in ids  # review dataset is initially test-only

    options = client.post("/api/v1/catalogue/options", json={
        "category": "headed_fastener", "head": "cylindrical", "drive": "internal_hex",
        "diameter_mm": "6.0", "pitch_mm": "1.0", "length_mm": "20.0", "thread_coverage": "full",
    }).get_json()
    assert [s["designation"] for s in options["standards"]] == ["SYNTH 9070:2026"]

    override = client.post("/api/v1/resolve", json={**socket_payload("9070"), "catalogue_scope": "production"})
    assert override.status_code in {400, 422}

    rejected = client.post("/api/v1/resolve", json=socket_payload("9010"))
    assert rejected.status_code == 404
    assert rejected.get_json()["error"]["code"] in {"standard_not_available", "no_matching_dataset"}

    generated = client.post("/api/v1/generate", json=socket_payload("9010"))
    assert generated.status_code == 404
    assert worker.calls == 0
    assert not list(tmp_path.rglob("artifact.step"))

    explicit_options = client.post("/api/v1/catalogue/options", json={
        "category": "headed_fastener", "head": "cylindrical", "drive": "internal_hex",
        "standard": {"system": "SYNTH", "number": "9010"},
    }).get_json()
    assert explicit_options["available"] is False
    assert explicit_options["standards"] == []


def test_signed_artifact_for_now_test_only_dataset_is_rejected(tmp_path: Path) -> None:
    app, _ = app_for(tmp_path)
    client = app.test_client()
    full = fixture_catalogue()
    resolved = resolve(full, HeadedSelection(
        head=HeadGeometry.CYLINDRICAL, drive=DriveType.INTERNAL_HEX,
        diameter_um=MM("6"), pitch_um=MM("1"), length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9010"),
    ))
    signer = app.extensions["fastener_studio.artifact_signer"]
    token = signer.issue(
        resolved.selection, "simplified", "development",
        "a" * 64, "b" * 64, 1,
    )
    assert client.get(f"/api/v1/artifacts/{token}").status_code == 404
    assert client.get(f"/api/v1/artifacts/{token}/download").status_code == 404


def test_development_and_production_exposure_are_independent(tmp_path: Path) -> None:
    production = parse(production_eligible(dataset_dict()))
    assert production.catalogue_scope == "production"
    assert production.production_supported is True

    # A development-scoped but production-eligible dataset must not enter production.
    development_but_eligible = replace(
        production,
        standard=replace(production.standard, dataset_id="test-eligible-dev-99999"),
        provenance=replace(production.provenance, catalogue_scope="development"),
    )
    dev_only = parse(dataset_dict())
    mixed = Catalogue.from_iterable([production, development_but_eligible, dev_only])

    dev_exposed = mixed.exposed_for(development=True)
    prod_exposed = mixed.exposed_for(development=False)
    assert {d.catalogue_scope for d in dev_exposed} == {"production", "development"}
    assert {d.catalogue_scope for d in prod_exposed} == {"production"}
    assert {d.dataset_id for d in prod_exposed} == {"test-eligible-99999"}

    app, _ = app_for(tmp_path, development=False, catalogue=mixed)
    client = app.test_client()
    body = client.get("/api/v1/catalogue").get_json()
    assert body["mode"] == "production"
    assert "synth-headed-9010" not in {s["dataset_id"] for s in body["standards"]}
    assert body["standards"][0]["dataset_id"] == "test-eligible-99999"


def test_explicit_development_preference_cannot_bypass_test_only_scope(tmp_path: Path) -> None:
    app, _ = app_for(tmp_path)
    client = app.test_client()
    request = socket_payload("9010")
    request["standard"] = {"system": "SYNTH", "number": "9010", "dataset_id": "synth-headed-9010"}
    assert client.post("/api/v1/resolve", json=request).status_code == 404
    response = client.post("/api/v1/generate", json=request)
    assert response.status_code == 404
    assert app.extensions["fastener_studio.cache"]._client.calls == 0


def test_isolated_legacy_catalogue_still_supports_legacy_tests() -> None:
    legacy = legacy_development_catalogue()
    assert len(legacy) == 24
    payload = catalogue_payload(legacy, development=True)
    assert "synth-headed-9001" in {s["dataset_id"] for s in payload["standards"]}
    assert "synth-headed-9010" in {s["dataset_id"] for s in payload["standards"]}


def test_catalogue_scope_does_not_participate_in_cache_identity() -> None:
    from dataclasses import replace as dc_replace
    from fastener_studio.domain.policy import GenerationPolicy

    catalogue = fixture_catalogue()
    dataset = next(d for d in catalogue if d.dataset_id == "synth-socket-9070")
    selection = HeadedSelection(
        head=HeadGeometry.CYLINDRICAL, drive=DriveType.INTERNAL_HEX,
        diameter_um=MM("6"), pitch_um=MM("1"), length_um=MM("20"),
        thread_coverage=ThreadCoverage.FULL,
        standard_preference=StandardPreference("SYNTH", "9070"),
    )
    dev_ds = dc_replace(dataset, provenance=dc_replace(dataset.provenance, catalogue_scope="development"))
    test_ds = dc_replace(dataset, provenance=dc_replace(dataset.provenance, catalogue_scope="test_only"))
    dev = resolve(Catalogue((dev_ds,)), selection)
    test = resolve(Catalogue((test_ds,)), selection)
    assert cache_identity(dev, None, GenerationPolicy.DEVELOPMENT) == cache_identity(test, None, GenerationPolicy.DEVELOPMENT)
