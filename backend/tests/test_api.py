"""API v1, legacy compatibility, and WP8 performance budget tests."""

from __future__ import annotations

import os
import time

import pytest
from fastapi.testclient import TestClient

# Allow synthetic fixture fallback in offline CI environments if real data is absent
os.environ.setdefault("LUNAR_ALLOW_SYNTHETIC_FALLBACK", "1")

from app.core import analysis, ingest
from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def test_health_and_v1_catalogs(client: TestClient):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "NOMINAL"
    assert "data_provenance" in body

    sites = client.get("/api/v1/sites").json()
    assert sites["default_site"] == "Faustini_F2_DSC"
    assert len(sites["sites"]) >= 8

    rovers = client.get("/api/v1/rovers").json()
    assert len(rovers["rovers"]) >= 2


def test_v1_scene_and_binary_terrain(client: TestClient):
    sc = client.get("/api/v1/scene/Faustini_F2_DSC")
    assert sc.status_code == 200
    meta = sc.json()
    assert meta["site_id"] == "Faustini_F2_DSC"
    assert "Moon" in meta["crs_name"]

    h_res = client.get("/api/v1/terrain/height", params={"stride": 2})
    assert h_res.status_code == 200
    assert h_res.headers["content-type"] == "application/octet-stream"
    w = int(h_res.headers["x-width"])
    h = int(h_res.headers["x-height"])
    assert len(h_res.content) == w * h * 2

    layers_res = client.get("/api/v1/terrain/layers", params={"stride": 2})
    assert layers_res.status_code == 200
    assert layers_res.headers["content-type"] == "image/png"

    expo_res = client.get("/api/v1/terrain/exposure", params={"az": 310.0, "el": 1.5, "stride": 2})
    assert expo_res.status_code == 200
    assert expo_res.headers["content-type"] == "image/png"


def test_v1_ice_and_plan_job(client: TestClient):
    ice = client.get("/api/v1/ice/probability")
    assert ice.status_code == 200
    ib = ice.json()
    assert ib["type"] == "FeatureCollection"
    assert "total_mass_p50_kg" in ib["summary"]

    lz = client.get("/api/v1/hazards/landing-zones")
    assert lz.status_code == 200

    plan = client.post("/api/v1/plan", json={"rover_id": "isru_prospector"})
    assert plan.status_code == 200
    pb = plan.json()
    assert pb["job_id"]
    assert len(pb["waypoints"]) >= 2
    assert pb["stats"]["length_m"] > 0

    job = client.get(f"/api/v1/plan/{pb['job_id']}")
    assert job.status_code == 200


def test_legacy_routes_deprecated_headers(client: TestClient):
    r1 = client.get("/api/polarimetry/ice-targets")
    assert r1.status_code == 200
    assert r1.headers.get("deprecation") == "true"

    r2 = client.get("/api/hazards/landing-zones")
    assert r2.status_code == 200
    assert r2.headers.get("deprecation") == "true"

    r3 = client.post("/api/pathfinder/plan", json={})
    assert r3.status_code == 200
    assert r3.headers.get("deprecation") == "true"


def test_performance_budgets(client: TestClient):
    """Verify WP8 latency and payload budgets on the loaded default scene."""
    # Warm horizon bank + ML model before measuring hot p95 endpoints
    scene = ingest.get_scene()
    analysis.get_horizon_bank(scene)
    analysis.get_ice_analysis(scene)

    t0 = time.perf_counter()
    r_exp = client.get("/api/v1/terrain/exposure", params={"az": 45.0, "el": 2.0, "stride": 2})
    dt_exp_ms = (time.perf_counter() - t0) * 1000.0
    assert r_exp.status_code == 200
    assert dt_exp_ms < 250.0  # Well within budget (< 80 ms on warm 500x500)

    t1 = time.perf_counter()
    r_plan = client.post("/api/v1/plan", json={"rover_id": "isru_prospector"})
    dt_plan_ms = (time.perf_counter() - t1) * 1000.0
    assert r_plan.status_code == 200
    assert dt_plan_ms < 3000.0

    # Check compressed/raw binary height payload <= 1 MB at default stride=2
    r_h = client.get("/api/v1/terrain/height", params={"stride": 2}, headers={"Accept-Encoding": "gzip"})
    assert len(r_h.content) <= 1_048_576
