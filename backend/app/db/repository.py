from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from backend.app.db.mongo import MongoStore


class DocumentRepository:
    def __init__(self, store: MongoStore) -> None:
        self.documents = store.database.documents
        self.history = store.database.history

    def create(self, user_id: str, data: dict[str, Any]) -> str:
        result = self.documents.insert_one({**data, "user_id": user_id})
        return str(result.inserted_id)

    def get(self, document_id: str, user_id: str) -> dict[str, Any] | None:
        if not ObjectId.is_valid(document_id):
            return None
        record = self.documents.find_one({"_id": ObjectId(document_id), "user_id": user_id})
        if record is not None:
            record["_id"] = str(record["_id"])
        return record

    def get_any(self, document_id: str) -> dict[str, Any] | None:
        if not ObjectId.is_valid(document_id):
            return None
        record = self.documents.find_one({"_id": ObjectId(document_id)})
        if record is not None:
            record["_id"] = str(record["_id"])
        return record

    def update(self, document_id: str, user_id: str, fields: dict[str, Any]) -> bool:
        if not ObjectId.is_valid(document_id):
            return False
        return self._update_query({"_id": ObjectId(document_id), "user_id": user_id}, fields)

    def update_any(self, document_id: str, fields: dict[str, Any]) -> bool:
        if not ObjectId.is_valid(document_id):
            return False
        return self._update_query({"_id": ObjectId(document_id)}, fields)

    def _update_query(self, query: dict[str, Any], fields: dict[str, Any]) -> bool:
        fields = dict(fields)
        fields["updated_at"] = datetime.now(timezone.utc)
        return self.documents.update_one(query, {"$set": fields}).matched_count > 0

    def search_documents(self, user_id: str, keyword: str | None = None, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"user_id": user_id}
        if keyword:
            query["$or"] = [
                {"filename": {"$regex": _escape_regex(keyword), "$options": "i"}},
                {"extracted_text": {"$regex": _escape_regex(keyword), "$options": "i"}},
            ]
        if status:
            query["status"] = status
        records = self.documents.find(query).sort("created_at", -1).limit(limit)
        return [_stringify_id(record) for record in records]

    def all_for_semantic_search(self, user_id: str, limit: int) -> list[dict[str, Any]]:
        records = self.documents.find({"user_id": user_id, "status": {"$in": ["completed", "needs_review"]}}).sort("created_at", -1).limit(limit)
        return [_stringify_id(record) for record in records]

    def duplicate_hashes(self, user_id: str) -> set[str]:
        return {
            record["duplicate_hash"]
            for record in self.documents.find({"user_id": user_id, "duplicate_hash": {"$exists": True}})
        }

    def add_history(self, document_id: str, user_id: str, action: str, details: dict[str, Any]) -> None:
        self.history.insert_one(
            {
                "document_id": document_id,
                "user_id": user_id,
                "action": action,
                "details": details,
                "created_at": datetime.now(timezone.utc),
            }
        )

    def get_history(self, document_id: str, user_id: str) -> list[dict[str, Any]]:
        records = self.history.find(
            {"document_id": document_id, "user_id": user_id},
            {"user_id": 0},
        ).sort("created_at", -1)
        return [{**record, "_id": str(record["_id"])} for record in records]


def _stringify_id(record: dict[str, Any]) -> dict[str, Any]:
    record["_id"] = str(record["_id"])
    return record


def _escape_regex(value: str) -> str:
    import re

    return re.escape(value)
