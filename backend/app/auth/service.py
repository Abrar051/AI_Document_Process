import re
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from backend.app.auth.models import AuthUser
from backend.app.config import Settings
from backend.app.db.user_repository import SessionRepository, UserRepository
from backend.app.security.passwords import dummy_verify, hash_password, validate_password, verify_password
from backend.app.security.sessions import hash_session_token, new_session_token

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


class UsernameTakenError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


def normalize_username(username: str) -> str:
    value = username.strip()
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError("Username must be 3-32 characters using letters, numbers, '.', '_' or '-'.")
    return value


class AuthService:
    def __init__(self, users: UserRepository, sessions: SessionRepository, settings: Settings) -> None:
        self.users = users
        self.sessions = sessions
        self.settings = settings

    def register(self, username: str, password: str, user_agent: str | None = None) -> tuple[AuthUser, str]:
        normalized = normalize_username(username)
        validate_password(password)
        username_key = normalized.casefold()
        if self.users.find_by_username_key(username_key) is not None:
            raise UsernameTakenError("Username is already taken.")
        password_hash = hash_password(password, rounds=self.settings.bcrypt_rounds)
        try:
            user = self.users.create(normalized, username_key, password_hash)
        except DuplicateKeyError as exc:
            raise UsernameTakenError("Username is already taken.") from exc
        token = self._create_session(user["_id"], user_agent)
        return _to_auth_user(user), token

    def login(self, username: str, password: str, user_agent: str | None = None) -> tuple[AuthUser, str]:
        try:
            normalized = normalize_username(username)
        except ValueError:
            dummy_verify(password, rounds=self.settings.bcrypt_rounds)
            raise InvalidCredentialsError("Invalid username or password.") from None
        user = self.users.find_by_username_key(normalized.casefold())
        if user is None:
            dummy_verify(password, rounds=self.settings.bcrypt_rounds)
            raise InvalidCredentialsError("Invalid username or password.")
        if not verify_password(password, user["password_hash"]):
            raise InvalidCredentialsError("Invalid username or password.")
        self.users.touch_last_login(user["_id"])
        token = self._create_session(user["_id"], user_agent)
        return _to_auth_user(user), token

    def authenticate(self, token: str) -> AuthUser | None:
        if not token:
            return None
        session = self.sessions.find_active(hash_session_token(token), datetime.now(timezone.utc))
        if session is None:
            return None
        user = self.users.get(session["user_id"])
        return _to_auth_user(user) if user is not None else None

    def logout(self, token: str) -> None:
        if token:
            self.sessions.delete(hash_session_token(token))

    def _create_session(self, user_id: str, user_agent: str | None) -> str:
        token = new_session_token()
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=self.settings.session_ttl_seconds)
        self.sessions.create(user_id, hash_session_token(token), expires_at, user_agent)
        return token


def _to_auth_user(record: dict) -> AuthUser:
    return AuthUser(id=str(record["_id"]), username=record["username"], created_at=record["created_at"])
