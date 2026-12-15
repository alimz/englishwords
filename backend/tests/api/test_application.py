from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import bcrypt
import httpx
import pytest
from conftest import run_migration
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.core.security import digest
from app.db.session import create_database
from app.main import create_app
from app.models import AuthSession, Magnet, MagnetHistoryStatus, RateLimit, StudySession, User, Word
from app.services.auth import prune_auth_records
from app.services.study import prune_study_records
from scripts.e2e_server import fixture_response

ORIGIN = "http://testserver"
BASE = "/api/v1"
PASSWORD = "a synthetic passphrase for tests"


def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    )


def csrf(http: AsyncClient) -> dict[str, str]:
    return {"X-CSRF-Token": http.cookies["ew_csrf"]}


async def register(http: AsyncClient, email: str = "learner@example.com") -> httpx.Response:
    return await http.post(
        f"{BASE}/auth/register",
        json={"email": email, "fullname": "Practice Learner", "password": PASSWORD},
    )


@pytest.fixture
async def application(migrated_database: str) -> AsyncIterator[FastAPI]:
    db = create_database(migrated_database)
    try:
        async with db.sessions.begin() as session:
            session.add_all(
                [
                    Word(
                        id=101,
                        word_en="lantern",
                        word_fa="فانوس",
                        pron="\u02c8læn.tɚn",
                        dsc_en="A portable light.",
                        exam_en="She carried the lantern.",
                        exam_fa="او فانوس را حمل کرد.",
                        book_id=1,
                        unit_id=1,
                    ),
                    Word(id=102, word_en="ridge", word_fa="خط‌الرأس", book_id=1, unit_id=1),
                    Word(id=103, word_en="% ridge", word_fa="نمونه", book_id=1, unit_id=2),
                    Word(id=104, word_en=None, word_fa=None, book_id=None, unit_id=None),
                ]
            )
    finally:
        await db.engine.dispose()
    app = create_app(
        Settings(
            app_env="test",
            database_url=migrated_database,
            allowed_origins=[ORIGIN],
            tts_api_key=SecretStr("synthetic-provider-only"),
            auth_limit=3,
        ),
        httpx.MockTransport(fixture_response),
    )
    async with app.router.lifespan_context(app):
        yield app


async def test_authentication_validation_rotation_revocation_and_profile(
    application: FastAPI,
) -> None:
    async with client(application) as http:
        denied = await http.get(f"{BASE}/auth/me")
        assert denied.status_code == 401
        assert denied.headers["content-type"] == "application/problem+json"
        assert denied.headers["x-request-id"] == denied.json()["request_id"]
        invalid = await http.post(
            f"{BASE}/auth/register", json={"email": "invalid", "password": "short", "user_id": 1}
        )
        assert invalid.status_code == 422
        assert "short" not in invalid.text
        created = await register(http, "LEARNER@example.com")
        assert created.status_code == 201, created.text
        assert created.json() == {
            "id": 1,
            "email": "learner@example.com",
            "fullname": "Practice Learner",
        }
        session_cookie = next(
            header
            for header in created.headers.get_list("set-cookie")
            if header.startswith("ew_session")
        )
        assert "HttpOnly" in session_cookie and "SameSite=lax" in session_cookie
        first_token = http.cookies["ew_session"]
        assert (await register(http)).status_code == 409
        assert (await http.get(f"{BASE}/users/me")).json() == created.json()
        assert (
            await http.patch(f"{BASE}/users/me", json={"fullname": "New Name"})
        ).status_code == 403
        assert (
            await http.patch(f"{BASE}/users/me", json={"fullname": "New Name"}, headers=csrf(http))
        ).json()["fullname"] == "New Name"
        signed_in = await http.post(
            f"{BASE}/auth/login", json={"email": " Learner@EXAMPLE.COM ", "password": PASSWORD}
        )
        assert signed_in.status_code == 200 and signed_in.json()["fullname"] == "New Name"
        assert http.cookies["ew_session"] != first_token
        async with client(application) as other:
            other.cookies.set("ew_session", first_token)
            assert (await other.get(f"{BASE}/auth/me")).status_code == 401
        active_token = http.cookies["ew_session"]
        assert (await http.post(f"{BASE}/auth/logout", headers=csrf(http))).status_code == 204
        assert http.cookies.get("ew_session") is None
        http.cookies.set("ew_session", active_token)
        assert (await http.get(f"{BASE}/auth/me")).status_code == 401


async def test_legacy_hash_upgrade_expiration_and_rate_limit(application: FastAPI) -> None:
    database = application.state.resources.database
    async with database.sessions.begin() as db:
        user = User(
            email="Legacy@Example.com",
            fullname="Existing Learner",
            password=bcrypt.hashpw(b"legacy-pass", bcrypt.gensalt(rounds=4)).decode(),
        )
        db.add(user)
    async with client(application) as http:
        log_in = f"{BASE}/auth/login"
        assert (
            await http.post(log_in, json={"email": "legacy@example.com", "password": "legacy-pass"})
        ).status_code == 200
        token = http.cookies["ew_session"]
        async with database.sessions.begin() as db:
            new_hash = await db.scalar(select(User.password))
            assert new_hash.startswith("$argon2id$")
            record = await db.get(AuthSession, digest(token))
            assert record is not None and record.token_hash != token
            now = datetime.now(UTC)
            record.created_at = now - timedelta(hours=2)
            record.expires_at = now - timedelta(hours=1)
        assert (await http.get(f"{BASE}/auth/me")).status_code == 401
        await prune_auth_records(database.sessions)
        async with database.sessions() as db:
            assert await db.get(AuthSession, digest(token)) is None
        for _ in range(2):
            result = await http.post(
                log_in, json={"email": "legacy@example.com", "password": "invalid-password"}
            )
            assert result.status_code == 401
        limited = await http.post(
            log_in, json={"email": "legacy@example.com", "password": "legacy-pass"}
        )
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
        async with database.sessions.begin() as db:
            await db.execute(
                update(RateLimit).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )
        assert (
            await http.post(log_in, json={"email": "legacy@example.com", "password": "legacy-pass"})
        ).status_code == 200


async def test_catalog_learning_progress_history_and_cross_user_isolation(
    application: FastAPI,
) -> None:
    async with client(application) as learner, client(application) as other:
        assert (await register(learner)).status_code == 201
        assert (await register(other, "different@example.com")).status_code == 201
        books = (await learner.get(f"{BASE}/books")).json()
        assert books == [{"id": 1, "word_count": 3, "unit_count": 2, "selected_words": 0}]
        units = (await learner.get(f"{BASE}/books/1/units")).json()
        assert len(units) == 2 and units[0]["word_count"] == 2
        assert (await learner.get(f"{BASE}/words/999")).status_code == 404
        assert (await learner.get(f"{BASE}/words/0")).status_code == 422
        assert (await learner.get(f"{BASE}/words?size=101")).status_code == 422
        words = (await learner.get(f"{BASE}/words?q=RIdGe&sort=id&page=2&size=1")).json()
        assert words["total"] == 2 and words["items"][0]["id"] == 103
        assert (await learner.get(f"{BASE}/words?q=%25")).json()["total"] == 1
        assert (await learner.get(f"{BASE}/words?q=lantern%00")).status_code == 422
        assert (await learner.get(f"{BASE}/words", params={"q": "فانوس"})).json()["total"] == 1
        assert (
            await learner.put(f"{BASE}/units/999/999/selection", headers=csrf(learner))
        ).status_code == 404
        selection = f"{BASE}/units/1/1/selection"
        assert (await learner.put(selection, headers=csrf(learner))).json()["selected_count"] == 2
        assert (await learner.put(selection, headers=csrf(learner))).status_code == 200
        magnets = (await learner.get(f"{BASE}/magnets?book_id=1&unit_id=1&status_id=1")).json()
        assert magnets["total"] == 2
        word = (await learner.get(f"{BASE}/words/101")).json()
        assert word["word_fa"] == "فانوس" and word["exam_fa"] == "او فانوس را حمل کرد."
        assert (
            word["exam_en"] == "She carried the lantern." and word["dsc_en"] == "A portable light."
        )
        assert word["magnet"]["exposures"] == 0
        endpoint = f"{BASE}/magnets/{word['magnet']['id']}"
        assert (await other.get(f"{endpoint}/history")).status_code == 404
        assert (
            await other.patch(f"{endpoint}/status", json={"status_id": 4}, headers=csrf(other))
        ).status_code == 404
        assert (
            await other.post(
                f"{endpoint}/exposures", json={"event_id": str(uuid4())}, headers=csrf(other)
            )
        ).status_code == 404
        assert (await other.get(f"{BASE}/words/101")).json()["magnet"] is None
        assert (
            await learner.patch(f"{endpoint}/status", json={"status_id": 1}, headers=csrf(learner))
        ).status_code == 422
        for status in (2, 3, 4, 4):
            response = await learner.patch(
                f"{endpoint}/status", json={"status_id": status}, headers=csrf(learner)
            )
            assert response.json()["status_id"] == status and response.json()["exposures"] == 0
        audio = await learner.get(f"{BASE}/words/101/audio")
        assert audio.status_code == 200 and audio.content.startswith(b"RIFF")
        synonyms = await learner.get(f"{BASE}/words/101/dictionary")
        assert synonyms.json() == {"synonyms": ["lamp", "light"], "available": True}
        assert (await learner.get(f"{BASE}/words/101")).json()["magnet"]["exposures"] == 0
        exposure = {"event_id": str(uuid4())}
        for _ in range(2):
            assert (
                await learner.post(f"{endpoint}/exposures", json=exposure, headers=csrf(learner))
            ).json()["exposures"] == 1
        study = await learner.post(
            f"{BASE}/learning/sessions", json={"limit": 2}, headers=csrf(learner)
        )
        assert study.status_code == 201 and study.json()["total"] == 2
        queue = f"{BASE}/learning/sessions/{study.json()['id']}/queue"
        assert (await other.get(queue)).status_code == 404
        first = (await learner.get(f"{queue}?size=1")).json()["items"][0]["id"]
        assert (await learner.get(f"{queue}?size=1")).json()["items"][0]["id"] == first
        assert (await learner.get(f"{queue}?page=3&size=1")).json()["items"] == []
        progress = (await learner.get(f"{BASE}/progress")).json()
        assert progress["total"] == 2 and progress["statuses"] == {
            "initial": 1,
            "not_learned": 0,
            "review": 0,
            "learned": 1,
        }
        assert progress["history_count"] == 5 and progress["recent"][0]["word"]["id"] == 101
        assert (await learner.delete(selection, headers=csrf(learner))).json()[
            "selected_count"
        ] == 0
        assert (await learner.get(queue)).json()["total"] == 0
        assert (
            await learner.patch(f"{endpoint}/status", json={"status_id": 2}, headers=csrf(learner))
        ).status_code == 409
        assert (
            await learner.post(f"{endpoint}/exposures", json=exposure, headers=csrf(learner))
        ).status_code == 409
        assert (await learner.get(f"{BASE}/magnets?selected=false")).json()["total"] == 2
        assert (await learner.put(selection, headers=csrf(learner))).status_code == 200
        history = (await learner.get(f"{endpoint}/history?size=3")).json()
        assert history["total"] == 4 and [entry["status_id"] for entry in history["items"]] == [
            4,
            3,
            2,
        ]
        assert (await other.get(f"{BASE}/progress")).json()["history_count"] == 0
        database = application.state.resources.database
        async with database.sessions.begin() as db:
            assert await db.scalar(select(func.count(Magnet.id))) == 2
            await db.execute(
                update(StudySession).values(
                    created_at=datetime.now(UTC) - timedelta(days=2),
                    expires_at=datetime.now(UTC) - timedelta(days=1),
                )
            )
        assert (await learner.get(queue)).status_code == 404
        await prune_study_records(database.sessions)
        async with database.sessions() as db:
            assert await db.scalar(select(func.count(StudySession.id))) == 0


async def test_health_openapi_headers_and_transport_validation(application: FastAPI) -> None:
    async with client(application) as http:
        assert (await http.get(f"{BASE}/health/live")).json() == {"status": "ok"}
        assert (await http.get(f"{BASE}/health/ready")).status_code == 200
        assert (await http.get(f"{BASE}/docs")).status_code == 200
        schema = (await http.get(f"{BASE}/openapi.json")).json()
        assert (
            "application/problem+json"
            in schema["paths"][f"{BASE}/auth/me"]["get"]["responses"]["401"]["content"]
        )
        logout = schema["paths"][f"{BASE}/auth/logout"]["post"]
        assert logout["parameters"][0]["name"] == "X-CSRF-Token"
        assert (await http.get(f"{BASE}/missing")).status_code == 404
        assert (
            await http.post(
                f"{BASE}/auth/login", json={}, headers={"Origin": "https://unrelated.example"}
            )
        ).status_code == 403
        assert (
            await http.post(
                f"{BASE}/auth/login", content=b"x", headers={"Content-Type": "text/plain"}
            )
        ).status_code == 415
        assert (
            await http.post(
                f"{BASE}/auth/login",
                content=b"x" * 17000,
                headers={"Content-Type": "application/json"},
            )
        ).status_code == 413
        response = await http.get(f"{BASE}/health/live", headers={"Host": "mismatched.example"})
        assert response.status_code == 400
        assert response.headers["x-content-type-options"] == "nosniff"


async def test_readiness_failure_is_generic(postgres_database: str) -> None:
    initial = run_migration(postgres_database, "upgrade", "88f4a631d7e0")
    assert initial.returncode == 0, initial.stderr
    database = create_database(postgres_database)
    try:
        async with database.sessions.begin() as db:
            db.add(MagnetHistoryStatus(id=1, title="Initial"))
    finally:
        await database.engine.dispose()
    app = create_app(
        Settings(app_env="test", database_url=postgres_database, allowed_origins=[ORIGIN]),
        httpx.MockTransport(fixture_response),
    )
    async with app.router.lifespan_context(app), client(app) as http:
        assert (await http.get(f"{BASE}/health/live")).status_code == 200
        response = await http.get(f"{BASE}/health/ready")
        assert response.status_code == 503 and response.json()["code"] == "not_ready"
        assert "asyncpg" not in response.text
        assert (await http.get(f"{BASE}/auth/me")).status_code == 401
