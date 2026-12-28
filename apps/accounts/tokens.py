import hashlib
import secrets


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # A fast hash is enough: the token is random and too long to guess.
    return hashlib.sha256(token.encode()).hexdigest()
