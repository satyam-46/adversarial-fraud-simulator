"""Smoke tests for FastAPI endpoints, scenario config, invoice fixture rendering, and AST validation."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_and_config_endpoints():
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["models"]["frontier_deep"] == "gemini-4-carbon"
    assert body["models"]["frontier_fast"] == "gemini-4-neon"
    assert body["models"]["fast_workhorse"] == "gemini-4-hydrogen"

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    cfg = r_cfg.json()
    assert len(cfg["scenarios"]) == 3
    assert "in_2hop_cycle" in cfg["allowed_features"]
    assert "invoice_mismatch_flag" in cfg["allowed_features"]


def test_rule_validation_and_invoice_fixtures():
    r_ok = client.post(
        "/api/rules/validate",
        json=[
            {
                "rule_id": "R1",
                "name": "Cycle Mule",
                "expression": "in_2hop_cycle and receiver_account_age_days < 30",
                "false_positive_guard": "not is_verified_payroll",
                "rationale": "Test",
            }
        ],
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["valid"] is True

    r_bad = client.post(
        "/api/rules/validate",
        json=[
            {
                "rule_id": "R_BAD",
                "name": "Evil eval",
                "expression": "__import__('os').listdir()",
                "false_positive_guard": "",
                "rationale": "Bad",
            }
        ],
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["valid"] is False

    r_img = client.get("/api/invoices/fixture/forged_vendor_01")
    assert r_img.status_code == 200
    assert r_img.headers["content-type"] == "image/png"
    assert len(r_img.content) > 1000

    # Verify compiled React SPA index.html is served from root when frontend/dist exists
    r_root = client.get("/")
    if r_root.status_code == 200:
        assert "Fraud Simulator" in r_root.text

