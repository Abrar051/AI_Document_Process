from datetime import datetime, timezone
from typing import Any

from backend.app.db.mongo import MongoStore


class ProviderSettingsRepository:
    def __init__(self, store: MongoStore) -> None:
        self.collection = store.database.provider_settings

    def get(self, user_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"user_id": user_id})

    def upsert(self, user_id: str, document: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        self.collection.update_one(
            {"user_id": user_id},
            {
                "$set": {**document, "user_id": user_id, "updated_at": now},
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        saved = self.get(user_id)
        if saved is None:
            raise RuntimeError("Provider settings could not be saved.")
        return saved
