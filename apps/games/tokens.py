"""PINs, and the random tokens that recognise a player after a reload."""

import hashlib
import secrets

PIN_LENGTH = 6


def generate_pin() -> str:
    return f"{secrets.randbelow(10**PIN_LENGTH):0{PIN_LENGTH}}"


def generate_player_token() -> str:
    return secrets.token_urlsafe(32)


def hash_player_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
