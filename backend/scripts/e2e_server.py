"""Run the application with deterministic, network-free provider responses for E2E tests."""

import io
import math
import os
import struct
import wave

import httpx
import uvicorn
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


def tone() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        writer.writeframes(
            b"".join(
                struct.pack("<h", int(3200 * math.sin(index * math.tau * 440 / 8000)))
                for index in range(1600)
            )
        )
    return buffer.getvalue()


def fixture_response(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.dictionaryapi.dev":
        return httpx.Response(200, json=[{"meanings": [{"synonyms": ["lamp", "light"]}]}])
    if request.url.host == "api.voicerss.org":
        return httpx.Response(200, headers={"Content-Type": "audio/wav"}, content=tone())
    return httpx.Response(503)


if __name__ == "__main__":
    settings = Settings()
    if settings.app_env != "test":
        raise SystemExit("The deterministic server requires APP_ENV=test")
    settings = settings.model_copy(
        update={"tts_api_key": SecretStr("synthetic-provider-value"), "dictionary_provider": "free"}
    )
    uvicorn.run(
        create_app(settings, httpx.MockTransport(fixture_response)),
        host=os.getenv("E2E_BIND", "127.0.0.1"),
        port=8000,
        access_log=False,
    )
