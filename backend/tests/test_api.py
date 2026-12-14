import time

from backend.tests.conftest import wait_for_status


def test_upload_status_fetch_correct_and_reprocess(client):
    response = client.post(
        "/api/v1/documents",
        files={"files": ("invoice.csv", b"invoice_number,total\nINV-42,12.00\n", "text/csv")},
    )
    assert response.status_code == 202
    document_id = response.json()[0]["id"]
    status = wait_for_status(client, document_id)
    assert status["status"] == "needs_review"

    record = client.get(f"/api/v1/documents/{document_id}").json()
    assert "invoice_number" in record["invoice"]
    corrected = client.patch(
        f"/api/v1/documents/{document_id}/fields",
        json={"fields": {"invoice_number": "INV-42", "invoice_date": "2026-01-01", "supplier_name": "Acme", "total": 12, "currency": "USD"}},
    )
    assert corrected.status_code == 200
    assert corrected.json()["invoice"]["invoice_number"]["value"] == "INV-42"
    assert corrected.json()["status"] == "completed"

    reprocessed = client.post(f"/api/v1/documents/{document_id}/reprocess")
    assert reprocessed.status_code == 202
    assert wait_for_status(client, document_id)["status"] == "needs_review"
    history = client.get(f"/api/v1/documents/{document_id}/history").json()
    assert {record["action"] for record in history} >= {"uploaded", "processed", "corrected", "reprocess_requested"}


def test_unsupported_upload_returns_415(client):
    response = client.post("/api/v1/documents", files={"files": ("malware.exe", b"data", "application/octet-stream")})
    assert response.status_code == 415


def test_corrupted_file_fails_job_without_internal_server_error(client):
    response = client.post("/api/v1/documents", files={"files": ("broken.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 202
    document_id = response.json()[0]["id"]
    status = wait_for_status(client, document_id)
    assert status["status"] == "failed"
    assert status["error"]


def test_semantic_and_keyword_search_return_uploaded_document(client):
    response = client.post("/api/v1/documents", files={"files": ("searchable.csv", b"Acme invoice number\nA-42\n", "text/csv")})
    document_id = response.json()[0]["id"]
    wait_for_status(client, document_id)
    keyword_results = client.get("/api/v1/documents", params={"keyword": "Acme"}).json()
    assert keyword_results[0]["id"] == document_id
    semantic_results = client.post("/api/v1/search/semantic", json={"query": "Acme invoice", "limit": 10}).json()
    assert semantic_results
    assert semantic_results[0]["id"] == document_id


def test_upload_size_limit_is_enforced(client):
    client.app.state.settings.max_upload_bytes = 4
    response = client.post("/api/v1/documents", files={"files": ("large.csv", b"12345", "text/csv")})
    assert response.status_code == 413


def test_total_upload_size_limit_is_enforced(client):
    client.app.state.settings.max_upload_bytes = 100
    client.app.state.settings.max_total_upload_bytes = 4
    response = client.post(
        "/api/v1/documents",
        files=[
            ("files", ("one.csv", b"123", "text/csv")),
            ("files", ("two.csv", b"456", "text/csv")),
        ],
    )
    assert response.status_code == 413