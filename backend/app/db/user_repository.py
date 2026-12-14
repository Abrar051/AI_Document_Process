from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from backend.app.db.mongo import MongoStore


class UserRepository:
    def __init__(self, store: MongoStore) -> None:
        self.collection = store.database.users

    def create(self, username: str, username_key: str, password_hash: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        result = self.collection.insert_one(
            {
                "username": username,
                "username_key": username_key,
                "password_hash": password_hash,
                "created_at": now,
                "updated_at": now,
            }
        )
        return {
            "_id": str(result.inserted_id),
            "username": username,
            "username_key": username_key,
            "password_hash": password_hash,
            "created_at": now,
            "updated_at": now,
        }

    def find_by_username_key(self, username_key: str) -> dict[str, Any] | None:
        return _serialize_user(self.collection.find_one({"username_key": username_key}))

    def get(self, user_id: str) -> dict[str, Any] | None:
        if not ObjectId.is_valid(user_id):
            return None
        return _serialize_user(self.collection.find_one({"_id": ObjectId(user_id)}))

    def touch_last_login(self, user_id: str) -> None:
        if not ObjectId.is_valid(user_id):
            return
        self.collection.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {"last_login_at": datetime.now(timezone.utc)}},
        )


class SessionRepository:
    def __init__(self, store: MongoStore) -> None:
        self.collection = store.database.sessions

    def create(
        self,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None = None,
    ) -> None:
        self.collection.insert_one(
            {
                "user_id": user_id,
                "token_hash": token_hash,
                "created_at": datetime.now(timezone.utc),
                "expires_at": expires_at,
                "user_agent": user_agent,
            }
        )

    def find_active(self, token_hash: str, now: datetime) -> dict[str, Any] | None:
        return self.collection.find_one({"token_hash": token_hash, "expires_at": {"$gt": now}})

    def delete(self, token_hash: str) -> None:
        self.collection.delete_one({"token_hash": token_hash})


def _serialize_user(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if record is None:
        return None
    record = dict(record)
    record["_id"] = str(record["_id"])
    return record
