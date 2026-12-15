from dataclasses import dataclass
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

import bcrypt
from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Response

from app.core.config import Settings

SESSION_COOKIE = "ew_session"
CSRF_COOKIE = "ew_csrf"
TOKEN_LENGTH = 43
LEGACY_PREFIXES = ("$2a$", "$2b$", "$2y$")


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def matches_token(value: str | None, expected_hash: str) -> bool:
    return bool(
        value and len(value) == TOKEN_LENGTH and compare_digest(digest(value), expected_hash)
    )


@dataclass(frozen=True)
class Tokens:
    session: str
    csrf: str

    @classmethod
    def create(cls) -> "Tokens":
        return cls(token_urlsafe(32), token_urlsafe(32))

    def set_cookies(self, response: Response, settings: Settings) -> None:
        max_age = settings.session_hours * 3600
        response.set_cookie(
            SESSION_COOKIE,
            self.session,
            max_age=max_age,
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
            path="/",
        )
        response.set_cookie(
            CSRF_COOKIE,
            self.csrf,
            max_age=max_age,
            secure=settings.cookie_secure,
            samesite="lax",
            path="/",
        )


def clear_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax"
    )
    response.delete_cookie(CSRF_COOKIE, secure=settings.cookie_secure, samesite="lax")


class Passwords:
    def __init__(self) -> None:
        self.hasher = PasswordHasher()
        self.limiter = CapacityLimiter(4)
        self.dummy_hash = self.hasher.hash(token_urlsafe(32))

    async def hash(self, password: str) -> str:
        return await to_thread.run_sync(self.hasher.hash, password, limiter=self.limiter)

    async def check(self, password: str, stored_hash: str | None) -> tuple[bool, bool]:
        return await to_thread.run_sync(self._check, password, stored_hash, limiter=self.limiter)

    def _check(self, password: str, stored_hash: str | None) -> tuple[bool, bool]:
        try:
            if stored_hash and stored_hash.startswith(LEGACY_PREFIXES):
                raw = password.encode()
                valid = bcrypt.checkpw(raw[:72], stored_hash.encode())
                return valid, valid and len(raw) <= 72
            valid = self.hasher.verify(stored_hash or self.dummy_hash, password)
            if valid and stored_hash:
                return True, self.hasher.check_needs_rehash(stored_hash)
        except (ValueError, InvalidHashError, VerificationError):
            pass
        return False, False
