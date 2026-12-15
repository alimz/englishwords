# API reference

All paths below are under `/api/v1`. The development and test Swagger UI is at `/api/v1/docs`. The OpenAPI 3.1 contract is at `/api/v1/openapi.json` in every environment. Generate client types with `make api-types` or emit the raw schema with `cd backend && poetry run python -m scripts.openapi`.

## Endpoints

| Method | Path | Success | Behavior |
| --- | --- | --- | --- |
| POST | `/auth/register` | 201 | Create an account and rotate session cookies |
| POST | `/auth/login` | 200 | Authenticate and rotate session cookies |
| POST | `/auth/logout` | 204 | Revoke the current session and expire its cookies |
| GET | `/auth/me` | 200 | Restore the current browser session |
| GET | `/users/me` | 200 | Read the current profile |
| PATCH | `/users/me` | 200 | Update `fullname` |
| GET | `/books` | 200 | List books and vocabulary counts |
| GET | `/books/{book_id}/units` | 200 | List units with selected and learned counts |
| PUT | `/units/{book_id}/{unit_id}/selection` | 200 | Create or reactivate the learner's Magnets |
| DELETE | `/units/{book_id}/{unit_id}/selection` | 200 | Deactivate the Magnets and retain history |
| GET | `/words` | 200 | Page through the catalog, with personal state where available |
| GET | `/words/{word_id}` | 200 | Read bilingual vocabulary and the learner's Magnet |
| GET | `/words/{word_id}/dictionary` | 200 | Read normalized synonyms and provider availability |
| GET | `/words/{word_id}/audio` | 200 | Read pronunciation audio. Unavailable audio returns 503 |
| GET | `/magnets` | 200 | List selected Magnets by default. `selected=false` lists inactive Magnets |
| PATCH | `/magnets/{magnet_id}/status` | 200 | Set `status_id` to 2, 3, or 4 |
| GET | `/magnets/{magnet_id}/history` | 200 | Page through status history newest ID first |
| POST | `/magnets/{magnet_id}/exposures` | 200 | Increment once for the supplied UUID `event_id` |
| POST | `/learning/sessions` | 201 | Create a weighted queue for up to `limit` words, default 50 and maximum 500 |
| GET | `/learning/sessions/{study_id}/queue` | 200 | Page through the current learner's queue |
| GET | `/progress` | 200 | Read status counts, per-unit progress, history count, and recent status events |
| GET | `/health/live` | 200 | Application liveness |
| GET | `/health/ready` | 200 | Check PostgreSQL, the modern session schema, and initialized status records |

List responses for vocabulary, Magnets, history, and study queues return `items`, `total`, `page`, and `size`. The default page size is 24, maximum size is 100, and page numbers are one-based. Vocabulary and Magnet results accept `q` (English case-insensitive or literal Persian substring), `book_id`, `unit_id`, and `sort=word|id`. Magnet results add `status_id` and `selected`.

Protected endpoints use `ew_session`. For mutations, send the exact configured `Origin`, `Content-Type: application/json` when a body exists, and the value of the `ew_csrf` cookie in `X-CSRF-Token` for authenticated actions. Registration and login require an allowed origin and JSON. Session restoration is a GET and has no write side effects.

## Errors

Application errors use `application/problem+json`. The response has RFC 9457 `type`, `title`, `status`, and `detail`, plus an application `code` and `request_id`. Validation adds extra field locations without echoing submitted data. The `X-Request-ID` header lets operators correlate the response with logs. [Problem Details, RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html).

| Status | When returned |
| --- | --- |
| 400 | Invalid HTTP input or a rejected Host header |
| 401 | Invalid credentials, expired session, or missing session |
| 403 | Origin or CSRF verification failed |
| 404 | Unknown entry or inaccessible learner-owned resource |
| 409 | Duplicate registration, an inactive Magnet, or oversized study scope |
| 413, 415 | Body too large or unsupported media type |
| 422 | Field validation failed |
| 429 | Authentication quota reached, with `Retry-After` |
| 500 | Internal failure |
| 503 | Readiness check or optional speech provider unavailable |

Nginx can also reject requests at the edge for request size or rate limits. Clients should handle HTTP failures even when an edge response does not use the application contract.
