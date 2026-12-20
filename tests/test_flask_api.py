"""Integration tests for the custom Flask + React REST API and SPA server."""

from __future__ import annotations

import pytest

from server import create_app


@pytest.fixture(scope="module")
def client():
    """Create a Flask test client backed by the live in-memory DuckDB dataset."""
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_api_health_and_bootstrap(client) -> None:
    """Verify /api/health and /api/bootstrap return schema, quality stats, and filter options."""
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.get_json()["status"] == "ok"

    r_boot = client.get("/api/bootstrap")
    assert r_boot.status_code == 200
    data = r_boot.get_json()
    assert data["total_rows"] >= 15_000
    assert "filter_options" in data
    assert "schema" in data and len(data["schema"]["columns"]) >= 15
    assert "raw_quality" in data and "clean_quality" in data


def test_api_overview_and_all_eight_charts(client) -> None:
    """Verify /api/overview and all 8 Task C2 chart endpoints return valid Plotly figures."""
    r_ov = client.post("/api/overview", json={"filters": {}})
    assert r_ov.status_code == 200
    ov = r_ov.get_json()
    assert ov["row_count"] > 0
    assert ov["kpis"]["total_sales"] > 0
    assert ov["preview_chart"] is not None

    chart_ids = [
        "dual_axis",
        "choropleth",
        "heatmap",
        "distribution",
        "hierarchy",
        "animated",
        "regression",
        "bar_drilldown",
    ]
    for cid in chart_ids:
        resp = client.post(f"/api/charts/{cid}", json={"filters": {}, "options": {}})
        assert resp.status_code == 200, f"Chart {cid} failed: {resp.get_data(as_text=True)}"
        body = resp.get_json()
        assert body["figure"] is not None
        assert "data" in body["figure"]


def test_api_anomalies_rechart_and_exports(client) -> None:
    """Verify Task D3 anomaly endpoint, Task C3 rechart override, and Task C4 PNG/SVG/PDF/DOCX downloads."""
    r_anom = client.post(
        "/api/anomalies/detect",
        json={"filters": {}, "method": "isolation_forest", "contamination": 0.02},
    )
    assert r_anom.status_code == 200
    anom = r_anom.get_json()
    assert anom["anomaly_count"] > 0
    assert anom["scatter_figure"] is not None

    # Chart override
    r_re = client.post(
        "/api/assistant/rechart",
        json={
            "rows": [
                {"region": "Central", "sales": 1000},
                {"region": "South", "sales": 800},
            ],
            "override_type": "bar",
            "title": "Test Rechart",
        },
    )
    assert r_re.status_code == 200
    assert r_re.get_json()["chart_figure"] is not None

    # Direct PNG & SVG chart export
    r_png = client.post("/api/charts/export", json={"chart_id": "dual_axis", "format": "png"})
    assert r_png.status_code == 200
    assert r_png.data.startswith(b"\x89PNG")

    r_svg = client.post("/api/charts/export", json={"chart_id": "dual_axis", "format": "svg"})
    assert r_svg.status_code == 200
    assert b"<svg" in r_svg.data

    # Direct PDF & Word (.docx) report export
    report_payload = {
        "title": "Flask API Test Report",
        "question": "Which region leads sales?",
        "narrative_markdown": "### Finding\n- **Central** leads sales.",
        "filters": {},
        "include_default_chart": True,
        "result_rows": [{"region": "Central", "sales": 1000}],
    }
    r_pdf = client.post("/api/export/report", json={**report_payload, "format": "pdf"})
    assert r_pdf.status_code == 200
    assert r_pdf.data.startswith(b"%PDF")

    r_docx = client.post("/api/export/report", json={**report_payload, "format": "docx"})
    assert r_docx.status_code == 200
    assert r_docx.data.startswith(b"PK")


def test_spa_index_served(client) -> None:
    """Verify single-command Flask server serves the compiled React SPA index.html."""
    r = client.get("/")
    assert r.status_code == 200
    assert b"<div id=\"root\">" in r.data
