import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.config import get_settings
from app.security.crypto import CryptoError, Vault, master_vault


def test_roundtrip_hebrew() -> None:
    v = Vault(Fernet.generate_key().decode())
    data = {"username": "ישראל", "password": "p@ss"}
    token = v.encrypt(data)
    assert b"p@ss" not in token
    assert v.decrypt(token) == data


def test_wrong_key() -> None:
    token = Vault(Fernet.generate_key().decode()).encrypt({"a": 1})
    with pytest.raises(CryptoError):
        Vault(Fernet.generate_key().decode()).decrypt(token)


@pytest.mark.parametrize("key", [None, "", "not-a-key"])
def test_bad_keys(key) -> None:
    with pytest.raises(CryptoError):
        Vault(key)


def test_master_vault(monkeypatch) -> None:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(get_settings(), "master_key", SecretStr(key))
    assert master_vault().decrypt(master_vault().encrypt({"x": "y"})) == {"x": "y"}
    monkeypatch.setattr(get_settings(), "master_key", None)
    with pytest.raises(CryptoError):
        master_vault()
