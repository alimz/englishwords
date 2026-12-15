import httpx

from app.core.config import Settings
from app.integrations.cache import ProviderCache
from app.integrations.providers import (
    Audio,
    DictionaryHTTP,
    DictionaryProvider,
    SpeechProvider,
    VoiceRSS,
)
from app.schemas import DictionaryView


class Providers:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        ttl = settings.external_cache_seconds
        deadline = settings.external_connect_timeout + settings.external_read_timeout
        self.dictionary: DictionaryProvider | None = None
        if settings.dictionary_provider != "disabled":
            self.dictionary = DictionaryHTTP(
                client,
                deadline,
                settings.dictionary_result_limit,
                settings.dictionary_api_key.get_secret_value()
                if settings.dictionary_provider == "ninjas"
                else "",
            )
        key = settings.tts_api_key.get_secret_value()
        self.speech: SpeechProvider | None = VoiceRSS(client, deadline, key) if key else None
        self.dictionary_cache = ProviderCache[tuple[str, ...]](
            "dictionary", 512, ttl, settings.provider_limit
        )
        self.speech_cache = ProviderCache[Audio]("tts", 64, ttl, settings.provider_limit)

    async def synonyms(self, word: str) -> DictionaryView:
        if self.dictionary and 0 < len(word) <= 128 and word.isprintable():
            entries = await self.dictionary_cache.get(word.lower(), self.dictionary.synonyms)
            return DictionaryView(synonyms=list(entries or ()), available=entries is not None)
        return DictionaryView(synonyms=[], available=False)

    async def audio(self, word: str) -> Audio | None:
        if self.speech and 0 < len(word) <= 128 and word.isprintable():
            return await self.speech_cache.get(word, self.speech.audio)
        return None

    async def close(self) -> None:
        await self.dictionary_cache.close()
        await self.speech_cache.close()
