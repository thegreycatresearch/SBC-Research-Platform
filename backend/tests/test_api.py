from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.core.config import Settings
from sbc.db.session import Database
from sbc.main import create_app
from sbc.models import DataSource, Taxon
from sbc.models.enums import TaxonRank
from sbc.services import imports as import_svc

pytestmark = pytest.mark.db

API = "/api/v1"


async def test_health_liveness(client: AsyncClient) -> None:
    r = await client.get(f"{API}/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["environment"] == "test"
    assert "x-request-id" in r.headers


async def test_health_readiness_reports_postgis_and_migrations(client: AsyncClient) -> None:
    r = await client.get(f"{API}/health/ready")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ready"
    assert body["database"]["postgis"] not in (None, "missing")
    assert body["migrations"]["up_to_date"] is True
    assert body["migrations"]["current"] == body["migrations"]["expected"]


async def test_readiness_is_503_when_database_is_unreachable(settings: Settings) -> None:
    bad = Database(settings, url="postgresql+psycopg://sbc:wrong@127.0.0.1:1/sbc")
    app = create_app(settings=settings, database=bad)
    from httpx import ASGITransport

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            r = await c.get(f"{API}/health/ready")
    await bad.dispose()
    assert r.status_code == 503
    assert r.json()["status"] == "unavailable"


async def test_request_id_is_propagated_from_client(client: AsyncClient) -> None:
    r = await client.get(f"{API}/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"


async def test_data_source_crud_and_lookup_by_code_accession_uuid(client: AsyncClient) -> None:
    payload = {
        "code": "demo_source",
        "name": "Demo source",
        "source_type": "manual_curation",
        "license": "CC0",
    }
    r = await client.post(f"{API}/data-sources", json=payload)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["accession"].startswith("SBC-SRC-")

    for key in (created["id"], created["accession"], created["code"]):
        r = await client.get(f"{API}/data-sources/{key}")
        assert r.status_code == 200 and r.json()["id"] == created["id"]

    r = await client.patch(f"{API}/data-sources/{created['code']}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False

    r = await client.get(f"{API}/data-sources", params={"active_only": "true"})
    assert all(i["code"] != "demo_source" for i in r.json()["items"])
    r = await client.get(f"{API}/data-sources", params={"source_type": "manual_curation"})
    assert any(i["code"] == "demo_source" for i in r.json()["items"])
    assert r.json()["total"] >= 1


async def test_duplicate_data_source_code_is_a_conflict(client: AsyncClient) -> None:
    payload = {"code": "dup_source", "name": "Dup", "source_type": "other"}
    assert (await client.post(f"{API}/data-sources", json=payload)).status_code == 201
    r = await client.post(f"{API}/data-sources", json=payload)
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["title"] == "Conflict"


async def test_validation_errors_are_problem_details(client: AsyncClient) -> None:
    r = await client.post(
        f"{API}/data-sources", json={"code": "Bad Code", "name": "x", "source_type": "other"}
    )
    assert r.status_code == 422
    body = r.json()
    assert body["type"].endswith("/validation")
    assert body["errors"][0]["loc"] == ["body", "code"]
    assert body["request_id"]


async def test_not_found_is_problem_details(client: AsyncClient) -> None:
    r = await client.get(f"{API}/data-sources/{uuid.uuid4()}")
    assert r.status_code == 404
    assert r.json()["title"] == "Not Found"


async def test_provenance_endpoint_exposes_source_batch_history_and_audit(
    client: AsyncClient, session: AsyncSession, data_source: DataSource
) -> None:
    batch = await import_svc.start_import_batch(session, data_source, importer="tests.api")
    taxon = Taxon(
        scientific_name="Catopuma badia",
        canonical_name="Catopuma badia",
        rank=TaxonRank.SPECIES,
        data_source_id=data_source.id,
        import_batch_id=batch.id,
        source_record_id="61452",
        source_url="https://example.org/taxon/61452",
        license="CC BY 4.0",
    )
    session.add(taxon)
    await session.flush()
    taxon.authorship = "(Gray, 1874)"
    await session.flush()

    r = await client.get(f"{API}/provenance/records/taxonomy.taxa/{taxon.id}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_source"]["code"] == "test_source"
    assert body["import_batch"]["id"] == str(batch.id)
    assert body["source_record_id"] == "61452"
    assert body["current_version"] == 2
    assert [v["version"] for v in body["history"]] == [1]
    assert {a["action"] for a in body["audit_trail"]} == {"insert", "update"}

    r = await client.get(f"{API}/provenance/records/taxonomy.taxa/{taxon.id}/versions")
    assert r.status_code == 200 and len(r.json()) == 1

    r = await client.get(f"{API}/provenance/audit-log", params={"entity_id": str(taxon.id)})
    assert r.json()["total"] == 2

    r = await client.get(f"{API}/provenance/import-batches", params={"status": "running"})
    assert any(b["id"] == str(batch.id) for b in r.json()["items"])


async def test_provenance_rejects_unknown_entity_tables(client: AsyncClient) -> None:
    r = await client.get(f"{API}/provenance/records/core.data_sources/{uuid.uuid4()}")
    assert r.status_code == 422
    assert "taxonomy.taxa" in r.json()["known_tables"]


async def test_audited_entities_listing(client: AsyncClient) -> None:
    r = await client.get(f"{API}/provenance/audited-entities")
    assert r.status_code == 200
    assert {"taxonomy.taxa", "biodiversity.occurrences", "geo.locations"} <= set(r.json())
