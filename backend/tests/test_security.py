import pytest
from cryptography.fernet import Fernet

from backend.app.config import Settings
from backend.app.security.crypto import ConfigurationError, CredentialDecryptionError, SecretCipher
from backend.app.security.passwords import dummy_verify, hash_password, validate_password, verify_password
from backend.app.security.sessions import hash_session_token, new_session_token


def test_password_hash_round_trip():
    digest = hash_password("correct-horse", rounds=4)

    assert digest != "correct-horse"
    assert verify_password("correct-horse", digest)
    assert not verify_password("wrong-password", digest)


def test_password_validation():
    with pytest.raises(ValueError):
        validate_password("short")
    with pytest.raises(ValueError):
        validate_password("a" * 73)
    validate_password("a" * 72)


def test_dummy_verify_does_not_raise():
    dummy_verify("anything", rounds=4)
    dummy_verify("x" * 200, rounds=4)


def test_session_tokens_are_hashed():
    token = new_session_token()

    assert len(token) > 20
    assert hash_session_token(token) == hash_session_token(token)
    assert hash_session_token(token) != token


def test_cipher_round_trip_and_mask():
    cipher = SecretCipher(Fernet.generate_key().decode())
    encrypted = cipher.encrypt("sk-user-secret-1234")

    assert encrypted != "sk-user-secret-1234"
    assert cipher.decrypt(encrypted) == "sk-user-secret-1234"
    assert SecretCipher.mask("sk-user-secret-1234") == "…1234"


def test_cipher_rejects_missing_or_wrong_key():
    with pytest.raises(ConfigurationError):
        SecretCipher(None)
    with pytest.raises(ConfigurationError):
        SecretCipher("not-a-fernet-key")

    first = SecretCipher(Fernet.generate_key().decode())
    second = SecretCipher(Fernet.generate_key().decode())
    with pytest.raises(CredentialDecryptionError):
        second.decrypt(first.encrypt("secret"))


def test_cookie_settings_validation():
    with pytest.raises(ValueError):
        Settings(_env_file=None, session_cookie_samesite="none", session_cookie_secure=False)
