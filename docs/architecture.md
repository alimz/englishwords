# Architecture

The web client and API ship independently. The learner-facing origin is shared through Nginx. PostgreSQL owns all durable account, study, and vocabulary state. No broker or cache service is required.

```mermaid
flowchart LR
  Browser -->|HTTPS| Edge[TLS terminator]
  Edge --> Nginx
  Nginx -->|SPA and assets| React[React build]
  Nginx -->|/api/v1| FastAPI
  FastAPI -->|asyncpg| PostgreSQL
  FastAPI -->|HTTPX with bounded cache| Providers[Dictionary and speech]
  Alembic -->|deployment job| PostgreSQL
```

## Backend

The application factory configures API versioning, trusted hosts, CORS, browser-origin validation, error responses, logging, and request identifiers. Lifespan owns the database engine, HTTPX client, per-process provider caches, and one bounded cleanup loop. Request dependencies open one async SQLAlchemy session and close it after processing. Write services commit explicitly after creating the response data. The session rolls back uncommitted changes when it closes. Authentication quotas commit independently so failed attempts count.

Routes expose Pydantic models. Catalog reads join the current learner's Magnet and obtain the latest status via an indexed history lookup. Study services serialize writes where necessary and own status history, queue membership, and exposure transactions. The scheduler is a pure function. Providers use protocols and a test transport that can be supplied to the application factory.

## Frontend

React Router handles public routes and protected application views. Session restoration queries `/auth/me`. TanStack Query owns the catalog, account, learning, and progress reads and invalidates affected queries after writes. React Hook Form and Zod validate form fields before submission. The frontend consumes OpenAPI-derived TypeScript types and sends relative `/api/v1` requests. The browser stores theme settings locally and receives session credentials through HttpOnly cookies.

## Decisions and trade-offs

| Decision | Rationale |
| --- | --- |
| Opaque PostgreSQL-backed sessions | Immediate revocation, with one shared store and no signing secret for session tokens |
| Same-origin reverse proxy | Keeps cookies, request origins, and browser CSRF protection predictable |
| Derive the syllabus from vocabulary | Preserves legacy book/unit numbers and partial selections without introducing a second catalog |
| Keep append-only status history | Preserves chronology and avoids dual-writing mutable and historical status columns |
| Snapshot bounded queue membership | Produces a consistent sort across pages while keeping vocabulary and status reads live |
| Bounded upstream cache in each API process | Avoids an extra service and repeated identical requests. Quota budgets scale with worker count |
| Fail migration on ambiguous legacy data | Allows an operator to resolve account collisions and duplicate Magnets deliberately |

The API uses `no-store` for private responses. Nginx caches hashed frontend assets. SQLAlchemy pools connections, while capped pagination, array sizes and provider caches bound per-request work and data transfer. [Database indexes and relationships](database.md).
