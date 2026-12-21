import tempfile
from pathlib import Path
import pytest

from app import app
from vault.analytics.engine import apply_k_suppression, compute_aggregate_analytics
from vault.auth.rbac import has_permission
from vault.categorization.engine import categorize_visits
from vault.data.generator import generate_synthetic_records
from vault.database.local_repo import LocalRepository
from vault.quarantine.manager import QuarantineManager
from vault.validation.validator import validate_dataset


def test_synthetic_data_generation():
    recs = generate_synthetic_records(count=100, seed=1)
    assert len(recs) == 100
    assert all(r["record_id"].startswith("SYN-") for r in recs)


def test_validation_and_quarantine():
    sample = [
        {"record_id": "SYN-0001", "age_group": "18-29", "department": "Cardiology", "visit_count": 3, "cohort": "Cohort-A", "synthetic_timestamp": "2026-01-01 10:00:00"},
        {"record_id": "BAD-0002", "age_group": "999", "department": "", "visit_count": -5, "cohort": "Cohort-A", "synthetic_timestamp": "not-a-date"},
    ]
    res = validate_dataset(sample)
    assert res["valid_count"] == 1
    assert res["invalid_count"] == 1

    with tempfile.TemporaryDirectory() as tmp:
        repo = LocalRepository(Path(tmp))
        qm = QuarantineManager(repo)
        count = qm.quarantine_items(res["invalid_records"], "test.csv")
        assert count == 1
        assert len(qm.list_items()) == 1


def test_categorization_rules():
    recs = [{"visit_count": 2}, {"visit_count": 7}, {"visit_count": 15}]
    out = categorize_visits(recs)
    assert out["distribution"]["Low Engagement"] == 1
    assert out["distribution"]["Moderate Engagement"] == 1
    assert out["distribution"]["High Engagement"] == 1


def test_k_suppression():
    sup = apply_k_suppression({"Cardiology": 12, "RareDept": 3}, k=5)
    assert sup["groups"]["Cardiology"]["suppressed"] is False
    assert sup["groups"]["RareDept"]["suppressed"] is True
    assert sup["suppressed_groups"] == 1


def test_rbac_permissions():
    assert has_permission("Administrator", "manage_users") is True
    assert has_permission("Data Analyst", "upload_data") is True
    assert has_permission("Researcher", "view_analytics") is True
    assert has_permission("Researcher", "view_individual_records") is False
    assert has_permission("Researcher", "upload_data") is False


def test_health_endpoint():
    client = app.test_client()
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_unauthorized_redirect():
    client = app.test_client()
    r = client.get("/")
    assert r.status_code == 302
