# Database

Englishwords uses PostgreSQL and SQLAlchemy 2 async sessions over asyncpg. The API lifespan owns the engine and its connection pool. Each request uses its own session. State-changing services share transaction scope with the request. Alembic manages schema revisions outside application startup. [SQLAlchemy async sessions](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)

```mermaid
erDiagram
    USERS ||--o{ MAGNETS : owns
    WORDS ||--o{ MAGNETS : studied_as
    MAGNETS ||--o{ MAGNET_HISTORIES : records
    MAGNET_HISTORY_STATUS ||--o{ MAGNET_HISTORIES : classifies
    USERS ||--o{ AUTH_SESSIONS : authenticates
    USERS ||--o{ STUDY_SESSIONS : starts
    MAGNETS ||--o{ EXPOSURE_EVENTS : deduplicates
```

| Table | Representation |
| --- | --- |
| `users` | Stable legacy ID, email, password hash, display name, registration timestamp. Original email spelling remains available for display. A unique index on `lower(btrim(email))` protects normalized identity. |
| `words` | Stable vocabulary ID, bilingual text, pronunciation, definition and examples. Book and unit numbers are the source taxonomy. The database preserves original nullable taxonomy and text fields. `marked_w` and `num_sound` retain legacy values for data fidelity. |
| `magnets` | Unique `(user_id, word_id)` association, boolean active selection, bigint nonnegative exposure counter and creation timestamp. Deactivation retains the association. |
| `magnet_histories` | Append-only status events with original IDs and timestamps. Current status is the row with the greatest history ID for that Magnet. |
| `magnet_history_status` | Canonical IDs 1–4 identify Initial, Not Learned, Review, and Learned. Historical labels are preserved during upgrade. |
| `auth_sessions` | Hash of the session identifier, hash of its CSRF token, user ID, creation time and expiration. No raw bearer secrets are stored. |
| `rate_limits` | Shared per-key request counts and expiration times used by all API workers. |
| `exposure_events` | Composite Magnet ID and client event UUID. Duplicate writes for an event cannot increment the counter twice while the event record is retained. |
| `study_sessions` | User-specific, expiring snapshots of ordered Magnet IDs. This array stores queue position, while Magnet rows remain the source of ownership and selection. |

Books and units are derived from indexed word associations. Selection derives from active Magnets and supports a partially selected unit inherited from legacy data. Credentials and provider caches carry no vocabulary or progress authority.

Indexes support user and active-Magnet queries, `(book_id, unit_id, id)` catalog scans, and recent history by `(magnet_id, id DESC)`. Restrictive foreign keys protect users, words, Magnets and status rows from deletion while progress depends on them. Auth sessions and study sessions cascade with an authorized account deletion at the database layer. Exposure deduplication records cascade with Magnet deletion. The API exposes neither account deletion nor vocabulary deletion.

PostgreSQL stores aware timestamps as instants. Application responses serialize timestamps with an offset. Legacy unknown timestamps remain null and historic recency remains based on record IDs. [PostgreSQL date and time types](https://www.postgresql.org/docs/17/datatype-datetime.html)

Use the procedure in [migration.md](migration.md) before upgrading a populated installation. The isolated test strategy requires a disposable PostgreSQL cluster and an explicit admin URL ending in `/postgres`. The tests create and clean up their own named databases and do not use `DATABASE_URL` as a test database.
