from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AuthUser:
    id: str
    username: str
    created_at: datetime

    def as_public(self) -> dict[str, str]:
        created_at = self.created_at.isoformat() if hasattr(self.created_at, "isoformat") else str(self.created_at)
        return {"id": self.id, "username": self.username, "created_at": created_at}
