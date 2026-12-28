"""Authentication primitives. Never log credentials, bearer tokens, or key material."""

import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pyotp
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.app.config import EncryptionSettings, SecuritySettings

ACCESS_TTL = timedelta(minutes=10)
SESSION_TTL = timedelta(days=30)
PASSWORDS = PasswordHasher(type=Type.ID, time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))
ISSUER = "spend-it-right"
AUDIENCE = "spend-it-right-api"


def hash_password(password: str) -> str:
    return PASSWORDS.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return PASSWORDS.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: UUID, session_id: UUID, config: SecuritySettings) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + ACCESS_TTL,
        "type": "access",
    }
    return jwt.encode(claims, config.jwt_access_secret.get_secret_value(), algorithm="HS256")


def decode_access_token(token: str, config: SecuritySettings) -> tuple[UUID, UUID]:
    claims = jwt.decode(
        token,
        config.jwt_access_secret.get_secret_value(),
        algorithms=["HS256"],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={"require": ["exp", "iat", "sub", "sid", "jti", "type"]},
    )
    if claims["type"] != "access":
        raise jwt.InvalidTokenError()
    return UUID(claims["sub"]), UUID(str(claims["sid"]))


def token_digest(token: str, purpose: str, config: SecuritySettings) -> bytes:
    return hmac.digest(
        config.jwt_refresh_secret.get_secret_value().encode(),
        f"{purpose}:{token}".encode(),
        "sha256",
    )


def encrypt_field(plaintext: str, config: EncryptionSettings, *, context: str) -> bytes:
    """Bind the encrypted value to its row and field using associated data."""
    aes = AESGCM(bytes.fromhex(config.aes_256_token_key.get_secret_value()))
    nonce = secrets.token_bytes(12)
    return nonce + aes.encrypt(nonce, plaintext.encode(), context.encode())


def decrypt_field(ciphertext: bytes, config: EncryptionSettings, *, context: str) -> str:
    aes = AESGCM(bytes.fromhex(config.aes_256_token_key.get_secret_value()))
    return aes.decrypt(ciphertext[:12], ciphertext[12:], context.encode()).decode()


def valid_step(secret: str, code: str, last_step: int | None) -> int | None:
    totp = pyotp.TOTP(secret)
    now = datetime.now(UTC)
    step = totp.timecode(now)
    for offset in (0, -1, 1):
        if last_step is not None and step + offset <= last_step:
            continue
        if hmac.compare_digest(totp.at(now, offset), code):
            return step + offset
    return None
