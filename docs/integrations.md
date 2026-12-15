# External providers

The catalog stores vocabulary, translations, definitions, pronunciation transcriptions, and examples. Optional provider requests send the English term from the authorized catalog row. They do not send account details, exposure history, or Persian translations.

| Provider | Settings | Behavior |
| --- | --- | --- |
| Free Dictionary API | `DICTIONARY_PROVIDER=free` | Read synonyms from entries, meanings, and definitions. Missing entries produce an empty result |
| API Ninjas Thesaurus | `DICTIONARY_PROVIDER=ninjas`, `DICTIONARY_API_KEY` | Preserve the legacy thesaurus path using a fresh key |
| Disabled dictionary | `DICTIONARY_PROVIDER=disabled` | Display the local card and an unavailable dictionary state |
| VoiceRSS | `TTS_API_KEY` | Fetch US English pronunciation, using an HTTPS POST and validated audio |
| Browser speech synthesis | Browser and system voice support | Speak locally when external pronunciation is unavailable |

HTTPX reuses connections and enforces connect, read, and total attempt deadlines. A single retry covers transient network errors and HTTP 502, 503, and 504. An upstream 429 temporarily pauses requests for that provider. Dictionary output is deduplicated and capped. Response size, type and audio signature checks reject unexpected payloads. External failures are logged without URLs or keys, and the provider response remains separate from the local catalog response.

Each API process has bounded, shared in-memory caches and deduplicates concurrent lookups for the same term. `PROVIDER_LIMIT` limits new lookups per provider per minute per worker. Retries can produce an additional upstream request. Adjust the configuration to fit account quotas and worker counts. Set `EXTERNAL_CACHE_SECONDS=0` when the selected provider terms require disabling response caching. The app avoids external audio URLs from dictionary payloads and uses only configured provider endpoints.

See the [Free Dictionary API](https://dictionaryapi.dev/), [VoiceRSS API](https://www.voicerss.org/api/), and [API Ninjas Thesaurus](https://api-ninjas.com/api/thesaurus) provider references. Automated tests use HTTPX mock transports. They do not depend on paid accounts, credentials, or live provider availability.
