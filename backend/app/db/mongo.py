from typing import Any

import mongomock
from pymongo import MongoClient

from backend.app.config import Settings


class MongoStore:
    def __init__(self, settings: Settings) -> None:
        self.client: Any
        self.is_mock = False
        if settings.mongo_uri:
            try:
                client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=1500)
                client.admin.command("ping")
                self.client = client
            except Exception:
                self.client = mongomock.MongoClient()
                self.is_mock = True
        else:
            self.client = mongomock.MongoClient()
            self.is_mock = True
        self.database = self.client[settings.mongo_database]

    def ensure_indexes(self) -> None:
        self.database.documents.create_index("created_at")
        self.database.documents.create_index("status")
        self.database.documents.create_index([("filename", "text"), ("extracted_text", "text")])
        self.database.documents.create_index([("user_id", 1), ("created_at", -1)])
        self.database.documents.create_index([("user_id", 1), ("status", 1)])
        self.database.documents.create_index([("user_id", 1), ("duplicate_hash", 1)])
        self.database.history.create_index([("document_id", 1), ("created_at", -1)])
        self.database.history.create_index([("user_id", 1), ("document_id", 1), ("created_at", -1)])
        self.database.users.create_index("username_key", unique=True)
        self.database.sessions.create_index("token_hash", unique=True)
        self.database.sessions.create_index("expires_at", expireAfterSeconds=0)
        self.database.sessions.create_index([("user_id", 1), ("expires_at", 1)])
        self.database.usage_counters.create_index([("user_id", 1), ("kind", 1), ("window", 1)], unique=True)
        self.database.usage_counters.create_index("expires_at", expireAfterSeconds=0)
        self.database.provider_settings.create_index("user_id", unique=True)

    def close(self) -> None:
        self.client.close()