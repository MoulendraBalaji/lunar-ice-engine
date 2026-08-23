"""API smoke tests exercised by CI.

The TestClient lifespan hook bootstraps the synthetic Faustini PSR dataset on
first run, so these tests double as an end-to-end validation of the ingestion,
polarimetry, hazard, and pathfinding pipelines.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def test_health(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"NOMINAL", "BOOTSTRAPPING"}
    assert set(body["dataset_files"]) == {"dem", "dfsar", "ohrc"}


def test_ice_targets(client: TestClient):
    r = client.get("/api/polarimetry/ice-targets")
    assert r.status_code == 200
    body = r.json()
    assert body["type"] == "FeatureCollection"
    assert body["summary"]["clusters"] >= 1
    for feature in body["features"]:
        assert "center" in feature["properties"]
        assert "lonlat" in feature["properties"]


def test_landing_zones(client: TestClient):
    r = client.get("/api/hazards/landing-zones")
    assert r.status_code == 200
    body = r.json()
    assert len(body["zones"]) >= 1
    zone = body["zones"][0]
    assert 0.0 <= zone["score"] <= 1.0


def test_terrain_grid(client: TestClient):
    r = client.get("/api/hazards/terrain", params={"include_texture": False})
    assert r.status_code == 200
    body = r.json()
    assert body["width"] > 0 and body["height"] > 0
    assert len(body["elevations"]) == body["height"]


def test_plan_traversal(client: TestClient):
    r = client.post("/api/pathfinder/plan", json={})
    assert r.status_code == 200
    body = r.json()
    assert len(body["waypoints"]) > 10
    assert body["stats"]["length_m"] > 0
    assert -1.5 <= min(v for v in body["sun_vector_enu"]) <= 1.5
