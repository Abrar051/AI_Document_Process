from datetime import datetime, timezone

from backend.tests.conftest import login, logout, register, wait_for_status

CSV_BODY = b"invoice_number,total\nINV-1,10.00\n"

DUP_FIELDS = {
    "invoice_number": "DUP-1",
    "invoice_date": "2026-01-01",
    "supplier_name": "Acme Supplies",
    "total": 10,
    "subtotal": 10,
    "tax": 0,
    "currency": "USD",
}


def upload_document(client, filename="invoice.csv") -> str:
    response = client.post("/api/v1/documents", files={"files": (filename, CSV_BODY, "text/csv")})
    assert response.status_code == 202, response.text
    document_id = response.json()[0]["id"]
    wait_for_status(client, document_id)
    return document_id


def correct_invoice(client, document_id: str) -> dict:
    response = client.patch(f"/api/v1/documents/{document_id}/fields", json={"fields": DUP_FIELDS})
    assert response.status_code == 200, response.text
    return response.json()


def test_documents_and_search_are_scoped_to_the_owner(client):
    alice_document = upload_document(client)

    history = client.get(f"/api/v1/documents/{alice_document}/history").json()
    assert {"uploaded", "processed"} <= {event["action"] for event in history}
    assert all("user_id" not in event for event in history)

    logout(client)
    register(client, "bob")

    assert client.get(f"/api/v1/documents/{alice_document}").status_code == 404
    assert client.get(f"/api/v1/documents/{alice_document}/status").status_code == 404
    assert client.get(f"/api/v1/documents/{alice_document}/history").status_code == 404
    assert client.patch(f"/api/v1/documents/{alice_document}/fields", json={"fields": {"invoice_number": "X"}}).status_code == 404
    assert client.post(f"/api/v1/documents/{alice_document}/reprocess").status_code == 404
    assert client.get("/api/v1/documents").json() == []
    assert client.post("/api/v1/search/semantic", json={"query": "invoice"}).json() == []

    bob_document = upload_document(client, "bob.csv")
    assert [document["id"] for document in client.get("/api/v1/documents").json()] == [bob_document]

    logout(client)
    login(client, "alice")
    assert [document["id"] for document in client.get("/api/v1/documents").json()] == [alice_document]


def test_ownerless_documents_are_hidden(client):
    now = datetime.now(timezone.utc)
    result = client.app.state.store.database.documents.insert_one(
        {
            "filename": "legacy.csv",
            "content_type": "text/csv",
            "size_bytes": 10,
            "status": "completed",
            "created_at": now,
            "updated_at": now,
            "extracted_text": "legacy invoice",
            "invoice": {},
            "validation_issues": [],
            "needs_review": False,
            "metadata": {},
            "embedding": [],
        }
    )
    legacy_id = str(result.inserted_id)

    assert client.get(f"/api/v1/documents/{legacy_id}").status_code == 404
    assert all(document["id"] != legacy_id for document in client.get("/api/v1/documents").json())
    assert client.post("/api/v1/search/semantic", json={"query": "legacy invoice"}).json() == []


def test_duplicate_detection_is_per_user(client):
    alice_first = correct_invoice(client, upload_document(client, "alice-first.csv"))
    assert alice_first["status"] == "completed"

    logout(client)
    register(client, "bob")
    bob_first = correct_invoice(client, upload_document(client, "bob-first.csv"))
    assert bob_first["status"] == "completed"

    bob_second = correct_invoice(client, upload_document(client, "bob-second.csv"))
    assert bob_second["status"] == "needs_review"
    assert "duplicate_invoice" in {issue["code"] for issue in bob_second["validation_issues"]}

    logout(client)
    login(client, "alice")
    alice_second = correct_invoice(client, upload_document(client, "alice-second.csv"))
    assert alice_second["status"] == "needs_review"
    assert "duplicate_invoice" in {issue["code"] for issue in alice_second["validation_issues"]}


def test_document_and_search_endpoints_require_auth(anon_client):
    assert anon_client.get("/api/v1/documents").status_code == 401
    assert anon_client.post("/api/v1/search/semantic", json={"query": "invoice"}).status_code == 401
    assert anon_client.post("/api/v1/documents", files={"files": ("a.csv", CSV_BODY, "text/csv")}).status_code == 401
