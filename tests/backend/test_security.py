import secrets
from uuid import uuid4

import jwt
import pytest
from cryptography.exceptions import InvalidTag

from backend.app.config import SecuritySettings
from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_field,
    encrypt_field,
    hash_password,
    verify_password,
)


def test_argon2id():
    password = secrets.token_urlsafe(24)
    encoded = hash_password(password)
    assert encoded.startswith("$argon2id$")
    assert verify_password(password, encoded)
    assert not verify_password("wrong", encoded)


def test_encryption_roundtrip_and_field_binding():
    config = SecuritySettings()
    plaintext = secrets.token_urlsafe(32)
    field = f"social:{uuid4()}:access"
    ciphertext = encrypt_field(plaintext, config, context=field)
    assert plaintext.encode() not in ciphertext
    assert ciphertext != encrypt_field(plaintext, config, context=field)
    assert plaintext == decrypt_field(ciphertext, config, context=field)
    with pytest.raises(InvalidTag):
        decrypt_field(ciphertext, config, context="different-field")
    with pytest.raises(InvalidTag):
        decrypt_field(ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]), config, context=field)


def test_signed_jwt_and_expiry():
    config = SecuritySettings()
    ids = uuid4(), uuid4()
    token = create_access_token(*ids, config)
    assert decode_access_token(token, config) == ids
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 600
    expired = jwt.encode(
        {**claims, "exp": 1}, config.jwt_access_secret.get_secret_value(), algorithm="HS256"
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired, config)
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, SecuritySettings(jwt_access_secret=secrets.token_hex(32)))
