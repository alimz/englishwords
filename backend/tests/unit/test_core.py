import bcrypt
import pytest
from fastapi import Response
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import Passwords, Tokens, digest, matches_token
from app.learning.ordering import Candidate, weighted_order
from app.schemas import Status


def test_order_preserves_legacy_weight_and_exposure_priority() -> None:
    candidates = [
        Candidate(1, Status.INITIAL, 0),
        Candidate(2, Status.REVIEW, 0),
        Candidate(3, Status.INITIAL, 10),
    ]
    assert weighted_order(candidates, lambda: 0.6) == [1, 3, 2]
    draws = iter([0.71, 0.0, 0.32])
    assert weighted_order(candidates, lambda: next(draws)) == [2, 3, 1]
    assert weighted_order([], lambda: 0.4) == []
    assert weighted_order(
        [Candidate(9, Status.INITIAL, 0), Candidate(7, Status.INITIAL, 0)], lambda: 0.25
    ) == [7, 9]


@pytest.mark.parametrize("draw", [1.0, -0.5, float("nan")])
def test_order_rejects_invalid_draws(draw: float) -> None:
    with pytest.raises(ValueError, match="Random draw"):
        weighted_order([Candidate(1, Status.INITIAL, 0)], lambda: draw)


def test_order_rejects_negative_exposure() -> None:
    with pytest.raises(ValueError, match="Exposure"):
        weighted_order([Candidate(1, Status.INITIAL, -1)], lambda: 0.5)


@pytest.mark.parametrize(
    "options",
    [
        {"database_url": "not a URL"},
        {"database_url": "sqlite+aiosqlite:///unused"},
        {"database_url": "postgresql+asyncpg://user:invalid@127.0.0.1"},
        {"trusted_hosts": ["*"]},
        {"allowed_origins": []},
        {"allowed_origins": ["https://site.example/path"]},
        {"allowed_origins": ["http://user:synthetic@site.example"]},
        {"allowed_origins": ["https://*.example"]},
        {"dictionary_provider": "ninjas"},
        {"app_env": "production"},
    ],
)
def test_settings_reject_invalid_deployments(options: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(options)


def test_production_session_cookies_and_token_digests() -> None:
    settings = Settings(
        app_env="production",
        cookie_secure=True,
        allowed_origins=["https://learn.example"],
        trusted_hosts=["learn.example"],
        database_url="postgresql+asyncpg://learner:synthetic-example@db/example",
    )
    response = Response()
    tokens = Tokens.create()
    tokens.set_cookies(response, settings)
    headers = response.headers.getlist("set-cookie")
    assert all("Secure" in header and "Path=/" in header for header in headers)
    assert "HttpOnly" in headers[0] and "HttpOnly" not in headers[1]
    assert tokens.csrf != tokens.session
    assert matches_token(tokens.csrf, digest(tokens.csrf))
    assert not matches_token(tokens.session, digest(tokens.csrf))
    assert not matches_token(None, digest(tokens.csrf))


async def test_password_hashes_and_legacy_length_compatibility() -> None:
    passwords = Passwords()
    modern = await passwords.hash("a safe synthetic example")
    assert modern.startswith("$argon2id$")
    assert await passwords.check("a safe synthetic example", modern) == (True, False)
    assert await passwords.check("missing account", None) == (False, False)
    assert await passwords.check("invalid encoding", "corrupt") == (False, False)
    legacy = bcrypt.hashpw(b"x" * 72, bcrypt.gensalt(rounds=4)).decode()
    assert await passwords.check("x" * 72, legacy) == (True, True)
    assert await passwords.check("x" * 80, legacy) == (True, False)
