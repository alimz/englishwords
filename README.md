# Essential English Words

A bilingual vocabulary study workspace for Persian-speaking learners. Choose a book and unit, activate its vocabulary as personal Magnets, then study English words with Persian translations, definitions, examples, pronunciation, and synonyms. Learning status and exposure counts belong to each learner and persist when a unit is deselected.

## Quick start

Use Docker with Compose v2.

```sh
cp .env.example .env
docker compose up --build
```

Open [the application](http://127.0.0.1:8080) and create an account. Fresh installations start with an empty vocabulary catalog. To try the app with four explicitly synthetic records, run:

```sh
docker compose run --rm --no-deps \
  -v "$PWD/backend/scripts/fixtures:/fixtures:ro" backend \
  python -m scripts.import_vocabulary /fixtures/vocabulary.csv
```

Use [the migration and import guide](docs/migration.md) for a populated Flask database or an authorized vocabulary dataset. Make and rehearse a backup before upgrading a legacy installation. The app preserves compatible bcrypt hashes and upgrades them after successful sign-in. Legacy Flask cookies expire at cutover and learners sign in again.

## Native development

Install Python 3.12, Poetry 2.1 or later, Node.js 24 LTS, npm, and PostgreSQL 16. Configure `DATABASE_URL` in `.env` for an isolated development database. The example URL assumes an `englishwords` login and database.

```sh
cp .env.example .env
make setup
make migrate
make seed
make dev
```

Open [Vite](http://127.0.0.1:5173). Its `/api` proxy keeps the browser on one origin. Compose and native development can use separate database credentials. See [configuration and troubleshooting](docs/development.md).

## Architecture

React, TypeScript, Vite, Tailwind, React Router, TanStack Query, React Hook Form and Zod provide the browser application. Nginx serves the built application and forwards `/api/v1` to FastAPI on Uvicorn. SQLAlchemy 2 with asyncpg accesses PostgreSQL, Alembic manages the schema, and HTTPX connects to optional dictionary and speech providers.

| Directory | Contents |
| --- | --- |
| `backend/app` | Routes, services, typed SQLAlchemy models, learning engine, and provider integrations |
| `backend/migrations` | Fresh installation and populated legacy upgrade revisions |
| `backend/scripts` | Vocabulary import, OpenAPI generation, and test fixtures |
| `frontend/src` | React features, generated API types, shared controls, fonts, and styles |
| `frontend/e2e` | Desktop and mobile Playwright journeys |
| `infrastructure` | Nginx and the isolated browser test stack |
| `docs` | Architecture, operations, migration, testing, and feature parity |

- [API reference](docs/api.md) · [Local Swagger UI](http://127.0.0.1:8080/api/v1/docs) · [OpenAPI JSON](http://127.0.0.1:8080/api/v1/openapi.json)
- [Architecture](docs/architecture.md) · [Database](docs/database.md) · [Learning engine](docs/learning-engine.md) · [Feature parity](docs/feature-parity.md)
- [Security](docs/security.md) · [External providers](docs/integrations.md) · [Deployment](docs/deployment.md)
- [Development](docs/development.md) · [Testing](docs/testing.md) · [Implementation report](docs/implementation-report.md)

## Verification

```sh
make lint format-check typecheck api-types-check
TEST_DATABASE_URL=postgresql+asyncpg://ci:ci-local-only@127.0.0.1:5432/postgres make test-backend
make test-frontend
cd frontend && npx playwright install chromium && cd ..
make test-e2e
```

`TEST_DATABASE_URL` identifies an isolated test server with database creation permissions. The tests allocate scratch databases and remove them after execution. `make check` runs quality checks, test suites, and the frontend build. Use `make api-types` after changing the backend contract.

Production requires a configured HTTPS origin, a secure session cookie, a trusted Host, and database credentials supplied by the deployment. Set `DICTIONARY_PROVIDER=free` for the keyless dictionary, or configure a new API Ninjas key. VoiceRSS requires a separate key. Browser speech is available when supported by the browser and operating system. Local vocabulary remains available during provider outages. See [deployment](docs/deployment.md) and [security](docs/security.md) for operational requirements and credential rotation.
