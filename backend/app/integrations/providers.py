import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote

import httpx
from anyio import CancelScope, fail_after, sleep

logger = logging.getLogger(__name__)


class ProviderUnavailable(Exception):
    def __init__(self, *, retry_after: int = 0) -> None:
        super().__init__("Provider unavailable")
        self.retry_after = retry_after


@dataclass(frozen=True)
class Audio:
    content: bytes
    media_type: str


class DictionaryProvider(Protocol):
    async def synonyms(self, word: str) -> tuple[str, ...]: ...


class SpeechProvider(Protocol):
    async def audio(self, word: str) -> Audio: ...


class HTTPProvider:
    def __init__(self, client: httpx.AsyncClient, deadline: float) -> None:
        self.client = client
        self.deadline = deadline

    async def fetch(
        self, request: httpx.Request, maximum_bytes: int, *, missing_ok: bool = False
    ) -> tuple[bytes, str]:
        for attempt in range(2):
            response = None
            try:
                with fail_after(self.deadline):
                    response = await self.client.send(request, stream=True)
                    if response.status_code not in {502, 503, 504}:
                        return await self._body(response, maximum_bytes, missing_ok=missing_ok)
            except (httpx.NetworkError, httpx.TimeoutException, TimeoutError):
                pass
            except httpx.HTTPError:
                raise ProviderUnavailable from None
            finally:
                if response is not None:
                    with CancelScope(shield=True):
                        await response.aclose()
            if attempt == 0:
                await sleep(0.1)
        raise ProviderUnavailable

    @staticmethod
    async def _body(
        response: httpx.Response, maximum_bytes: int, *, missing_ok: bool
    ) -> tuple[bytes, str]:
        if missing_ok and response.status_code == 404:
            return b"[]", "application/json"
        if response.status_code == 429:
            raw = response.headers.get("retry-after", "60")
            delay = min(int(raw), 900) if raw.isdecimal() and len(raw) < 6 else 60
            raise ProviderUnavailable(retry_after=max(1, delay))
        if (
            response.status_code != 200
            or response.headers.get("content-encoding", "identity").lower() != "identity"
        ):
            raise ProviderUnavailable
        body = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=8192):
            if len(body) + len(chunk) > maximum_bytes:
                raise ProviderUnavailable
            body.extend(chunk)
        mime = response.headers.get("content-type", "").split(";", 1)[0].lower().strip()
        return bytes(body), mime


def objects(value: object) -> Iterator[dict[str, object]]:
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, dict):
                yield entry


def list_values(value: object) -> Iterator[str]:
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, str) and 0 < len(entry.strip()) <= 80 and entry.isprintable():
                yield entry.strip()


def free_synonyms(payload: list[object]) -> Iterator[str]:
    for entry in objects(payload):
        yield from list_values(entry.get("synonyms"))
        for meaning in objects(entry.get("meanings")):
            yield from list_values(meaning.get("synonyms"))
            for definition in objects(meaning.get("definitions")):
                yield from list_values(definition.get("synonyms"))


class DictionaryHTTP(HTTPProvider):
    def __init__(
        self, client: httpx.AsyncClient, deadline: float, limit: int, api_key: str = ""
    ) -> None:
        super().__init__(client, deadline)
        self.limit = limit
        self.api_key = api_key

    async def synonyms(self, word: str) -> tuple[str, ...]:
        if self.api_key:
            request = self.client.build_request(
                "GET",
                "https://api.api-ninjas.com/v1/thesaurus",
                params={"word": word},
                headers={"X-Api-Key": self.api_key},
            )
        else:
            if word in {".", ".."}:
                return ()
            request = self.client.build_request(
                "GET",
                f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(word, safe='')}",
            )
        body, mime = await self.fetch(request, 128 * 1024, missing_ok=not self.api_key)
        if mime != "application/json":
            raise ProviderUnavailable
        try:
            payload = json.loads(body)
        except (ValueError, RecursionError):
            raise ProviderUnavailable from None
        if self.api_key and isinstance(payload, dict):
            raw = list_values(payload.get("synonyms"))
        elif not self.api_key and isinstance(payload, list):
            raw = free_synonyms(payload)
        else:
            raise ProviderUnavailable
        seen = {word.casefold()}
        result: list[str] = []
        for synonym in raw:
            normalized = synonym.casefold()
            if normalized not in seen:
                seen.add(normalized)
                result.append(synonym)
                if len(result) == self.limit:
                    break
        return tuple(result)


class VoiceRSS(HTTPProvider):
    def __init__(self, client: httpx.AsyncClient, deadline: float, api_key: str) -> None:
        super().__init__(client, deadline)
        self.api_key = api_key

    async def audio(self, word: str) -> Audio:
        request = self.client.build_request(
            "POST",
            "https://api.voicerss.org/",
            data={"key": self.api_key, "hl": "en-us", "c": "MP3", "src": word},
        )
        body, media_type = await self.fetch(request, 256 * 1024)
        if media_type in {"audio/mpeg", "audio/mp3"} and len(body) > 10:
            if body.startswith(b"ID3") or (body[0] == 255 and body[1] & 224 == 224):
                return Audio(body, "audio/mpeg")
        if media_type in {"audio/wav", "audio/x-wav"} and len(body) > 44:
            if body.startswith(b"RIFF") and body[8:12] == b"WAVE":
                return Audio(body, "audio/wav")
        raise ProviderUnavailable
