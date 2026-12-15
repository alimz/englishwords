import asyncio
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations.cache import ProviderCache
from app.integrations.providers import DictionaryHTTP, ProviderUnavailable, VoiceRSS
from app.integrations.service import Providers


async def test_dictionary_normalization_retries_and_shared_cache() -> None:
    words: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        words.append(request.url.path)
        if len(words) == 1:
            return httpx.Response(502)
        return httpx.Response(
            200,
            json=[
                None,
                {
                    "meanings": [
                        None,
                        {
                            "synonyms": [" Lamp ", "lamp", False, "lantern"],
                            "definitions": [{"synonyms": ["light", "torch", "extra"]}],
                        },
                    ],
                },
            ],
        )

    settings = Settings(app_env="test", dictionary_provider="free")
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        providers = Providers(settings, client)
        first, second = await asyncio.gather(
            providers.synonyms("lantern"), providers.synonyms("Lantern")
        )
        assert first == second
        assert first.synonyms == ["Lamp", "light", "torch"] and first.available
        assert words == ["/api/v2/entries/en/lantern"] * 2
        assert (await providers.synonyms("lantern")) == first
        assert words == ["/api/v2/entries/en/lantern"] * 2
        assert not (await providers.synonyms("")).available
        await providers.close()


@pytest.mark.parametrize(
    "reply,available",
    [
        (lambda: httpx.Response(404), True),
        (lambda: httpx.Response(200, json=[]), True),
        (lambda: httpx.Response(200, json=[{"meanings": None}]), True),
        (lambda: httpx.Response(200, json={"invalid": []}), False),
        (
            lambda: httpx.Response(
                200, headers={"Content-Type": "application/json"}, content=b"malformed"
            ),
            False,
        ),
        (lambda: httpx.Response(200, content=b"wrong MIME"), False),
        (lambda: httpx.Response(429, headers={"Retry-After": "120"}), False),
        (lambda: httpx.Response(200, content=b"x" * (129 * 1024)), False),
        (lambda: httpx.Response(301, headers={"Location": "https://elsewhere.example"}), False),
    ],
)
async def test_dictionary_failure_and_empty_responses(
    reply: Callable[[], httpx.Response], available: bool
) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: reply())) as client:
        providers = Providers(Settings(app_env="test"), client)
        result = await providers.synonyms("alpha")
        assert result.available is available and result.synonyms == []
        await providers.close()


async def test_ninjas_preserves_provider_contract_with_safe_parameters() -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.api-ninjas.com"
        assert dict(request.url.params) == {"word": "alpha & beta"}
        assert request.headers["x-api-key"] == "fixture-value"
        return httpx.Response(200, json={"synonyms": ["sample", "sample", "different"]})

    settings = Settings(
        app_env="test",
        dictionary_provider="ninjas",
        dictionary_api_key=SecretStr("fixture-value"),
        dictionary_result_limit=1,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        integrations = Providers(settings, client)
        assert (await integrations.synonyms("alpha & beta")).synonyms == ["sample"]
        await integrations.close()


@pytest.mark.parametrize(
    "status,media,body,available",
    [
        (200, "audio/mpeg", b"ID3" + b"\x00" * 12, True),
        (200, "text/plain", b"ERROR: test", False),
        (200, "audio/mpeg", b"no signature here", False),
        (200, "audio/wav", b"RIFF" + b"\x00" * 50, False),
        (200, "audio/mpeg", b"ID3" + b"\x00" * (257 * 1024), False),
        (503, "text/plain", b"Unavailable", False),
    ],
)
async def test_speech_validation_and_request_construction(
    status: int, media: str, body: bytes, available: bool
) -> None:
    calls = 0

    def mock(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.method == "POST" and not request.url.query
        assert b"key=fixture-value" in request.content and b"src=two+words" in request.content
        return httpx.Response(status, content=body, headers={"content-type": media})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        speech = VoiceRSS(client, 1, "fixture-value")
        if available:
            assert (await speech.audio("two words")).content == body
        else:
            with pytest.raises(ProviderUnavailable):
                await speech.audio("two words")
        assert calls == (2 if status == 503 else 1)


async def test_provider_timeout_and_limit_are_bounded() -> None:
    attempts = 0

    def mock(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        dictionary = DictionaryHTTP(client, 1, 3)
        with pytest.raises(ProviderUnavailable):
            await dictionary.synonyms("alpha")
        assert attempts == 2
        assert await dictionary.synonyms("..") == ()
    cache = ProviderCache[str]("test", 1, 10, 2)

    async def fetch(word: str) -> str:
        return word

    assert await cache.get("alpha", fetch) == "alpha"
    assert await cache.get("beta", fetch) == "beta"
    assert await cache.get("alpha", fetch) is None
    await cache.close()


async def test_disabled_dictionary_and_speech_make_no_requests() -> None:
    def mock(_: httpx.Request) -> httpx.Response:
        pytest.fail("Disabled providers should never be called")

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        providers = Providers(Settings(app_env="test", dictionary_provider="disabled"), client)
        assert not (await providers.synonyms("lantern")).available
        assert await providers.audio("lantern") is None
        await providers.close()
