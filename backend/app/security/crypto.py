from cryptography.fernet import Fernet, InvalidToken


class ConfigurationError(RuntimeError):
    pass


class CredentialDecryptionError(RuntimeError):
    pass


class SecretCipher:
    """Encrypt user API keys at rest with a server-held Fernet key."""

    def __init__(self, key: str | None) -> None:
        if not key:
            raise ConfigurationError(
                "APP_ENCRYPTION_KEY is required. Generate one with: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        try:
            self._fernet = Fernet(key.encode("utf-8") if isinstance(key, str) else key)
        except (TypeError, ValueError) as exc:
            raise ConfigurationError(
                "APP_ENCRYPTION_KEY is invalid; it must be a urlsafe base64-encoded 32-byte Fernet key."
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except (InvalidToken, TypeError, ValueError) as exc:
            raise CredentialDecryptionError(
                "Stored API key could not be decrypted; re-save it in Provider settings."
            ) from exc

    @staticmethod
    def mask(secret: str | None) -> str | None:
        if not secret:
            return None
        return f"…{secret[-4:]}" if len(secret) > 4 else "…"
