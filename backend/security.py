import base64
import hashlib
import hmac
import json
import os
import time
from typing import Dict


PBKDF2_ITERATIONS = 310000
TOKEN_LIFETIME_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: bytes = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii").rstrip("="),
        base64.urlsafe_b64encode(digest).decode("ascii").rstrip("="),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_text, expected_text = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = _decode(salt_text)
        expected = _decode(expected_text)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def create_token(username: str, secret: str) -> str:
    now = int(time.time())
    header = _encode_json({"alg": "HS256", "typ": "JWT"})
    payload = _encode_json(
        {"sub": username, "iat": now, "exp": now + TOKEN_LIFETIME_SECONDS}
    )
    message = "{}.{}".format(header, payload).encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).digest()
    return "{}.{}.{}".format(
        header, payload, base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    )


def read_token(token: str, secret: str) -> Dict[str, object]:
    try:
        header, payload, signature = token.split(".")
        message = "{}.{}".format(header, payload).encode("ascii")
        expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _decode(signature)):
            raise ValueError("Invalid token signature.")
        claims = json.loads(_decode(payload).decode("utf-8"))
        if not isinstance(claims, dict) or int(claims.get("exp", 0)) <= int(time.time()):
            raise ValueError("Token has expired.")
        if not claims.get("sub"):
            raise ValueError("Token subject is missing.")
        return claims
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid or expired authentication token.") from exc


def _encode_json(value: Dict[str, object]) -> str:
    return base64.urlsafe_b64encode(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
