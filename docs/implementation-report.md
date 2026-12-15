# Application modernization report

## Executive summary

The working tree on `fast-api` now contains a FastAPI and React monorepo. The API uses asynchronous PostgreSQL sessions and versioned REST endpoints. The React application supports the bilingual vocabulary catalog, personal Magnets, a study queue, progress, and account settings. Flask, Jinja templates, jQuery, and the old provider scripts have been removed from the working tree after their replacements were exercised.

Fresh and populated legacy upgrades were tested on disposable PostgreSQL databases. No existing installation or real vocabulary dataset was accessed. To deploy against a populated database, verify its legacy timezone, rehearse and back up the migration, and validate the resulting data before switching traffic. Rotate the legacy Flask and provider credentials. Live paid providers require newly supplied keys.

## Starting point and local changes

`fast-api` and local `master` were both at `3dd8b93`. The repository used Flask, Flask-SQLAlchemy, Flask-Bcrypt, Jinja, Bootstrap, jQuery, and WSGI. PostgreSQL held five legacy tables. The homepage queried all selected Magnets and used the latest history ID and a randomized weight to order results. UI events combined exposure tracking, dictionary requests, and card expansion. Reads also changed selection, status, and counts. Deployment assumed PostgreSQL configuration and a fixed server path under the original WSGI setup.

The local Git index already held the Flask-Migrate environment and initial revision `88f4a631d7e0`, a production deployment-root setting, a refreshed API Ninjas integration, VoiceRSS code, provider diagnostics, and crawl/site-verification endpoints. Those features and their replacements are listed in [feature parity](feature-parity.md). The staged README deletion was also present at the start. The untracked `.idea/` directory was left untouched. The modernization preserves the implemented behavior from that snapshot. The final change set replaces the legacy staging entries with their verified successors.

## Architecture and versions

Nginx serves the compiled, code-split React application and proxies API requests to Uvicorn. FastAPI starts the database pool, upstream HTTP client, and bounded maintenance tasks through its lifespan. Services apply explicit transactions, and PostgreSQL stores the catalog, account sessions, study sessions, history, and exposure IDs. Alembic runs as a one-shot deployment job. The frontend and backend share an OpenAPI contract. See [architecture and design decisions](architecture.md).

| Layer | Versions selected in local dependency locks or exercised locally |
| --- | --- |
| Backend runtime | Python 3.12.6 native, Poetry 2.1.4, FastAPI 0.168.1, Starlette 1.10.0, Uvicorn 0.57.0 |
| Database | PostgreSQL 16.15 native, SQLAlchemy 2.0.59, asyncpg 0.32.0, Alembic 1.20.1 |
| Validation and integrations | Pydantic 2.14.4, Pydantic Settings 2.16.4, HTTPX 0.29.0, Argon2 CFFI 25.1.0, bcrypt 5.1.0 |
| Python quality | Pytest 9.2.0, coverage.py 7.18.0, Ruff 0.17.7, Mypy 2.4.1, Bandit 1.9.4, pip-audit 2.10.1 |
| Frontend runtime and build | Node 24, React 19.3.1, Vite 8.4.3, React Router 7.18.7, TanStack Query 5.108.7, TypeScript 5.9.3, Tailwind 4.3.5, shadcn/ui adaptation with Radix Slot 1.5.3 |
| Frontend forms and tools | React Hook Form 7.93.0, Zod 4.6.7, Lucide 1.91.0, ESLint 10.17.0, Prettier 3.10.3, Vitest 5.1.2, React Testing Library 16.3.3, Playwright 1.66.0 |
| Deployment verification | Docker Engine 29.1.5, Compose 5.0.1, unprivileged Nginx 1.30.9 |

Poetry and npm lockfiles pin the resolved Python and JavaScript dependency trees. The application uses stable libraries and a typed async PostgreSQL driver. Version and configuration choices were validated using package metadata, official documentation, and the installed runtimes. [FastAPI releases](https://fastapi.tiangolo.com/release-notes/), [SQLAlchemy async ORM reference](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html).

## Implemented behavior

| Area | Result |
| --- | --- |
| Accounts | Registration signs in, sessions survive refresh, users can update display name, and logout revokes the active session |
| Dashboard | Selected units, active status distribution, recent study, and an entry point to study |
| Books and units | Indexed catalog browsing, vocabulary counts, partial selection visibility, activation, deactivation, and learning counts |
| Vocabulary and Magnets | Search, filtering, sorting, pagination, English/Persian card content, pronunciation, examples, synonyms, status and history |
| Study | Bounded weighted sessions, intentional reveal, independently playable pronunciation, status actions, and progress through the session |
| Progress and settings | Active status totals and book/unit breakdowns, history count and recent transitions, profile and theme preferences |
| Operational parity | Nginx serves Google verification, `robots.txt`, and sitemap. Dedicated liveness and readiness endpoints replace implicit WSGI availability checks |

The complete [legacy feature parity matrix](feature-parity.md) maps local changes, data fields, old behaviors, and confirmed bug corrections. The [API inventory](api.md) covers 23 operations across 21 OpenAPI paths, error cases, filters, and authentication. The generated API also specifies cookie authentication and CSRF headers for protected mutations.

## Data, learning, and performance

The migration preserves all five original tables, identifiers, bcrypt hashes, vocabulary, original examples, marker and sound fields, current selection, and historical records. It uses timezone-aware timestamps, a boolean for selection, and a bigint exposure counter. It adds foreign keys and reference behavior, normalized-email uniqueness, user/word Magnet uniqueness, and indexed status lookups. Four new tables store authentication sessions, authentication rate limits, exposure UUIDs, and expiring study sessions. Incompatible populated records fail preflight so an operator can reconcile them with authoritative evidence. The [schema](database.md) and [migration runbook](migration.md) contain the relationship diagram, verification SQL, preflight strategy, remediation and rollback procedure.

The scheduler preserves ascending `U^(1/(status_id + exposures × 0.1))` through a numerically stable log transform. It selects a bounded queue and keeps its order stable across reads. User-scoped history uses the highest status record ID. Each exposure writes a unique event and increments the count in one transaction. Duplicate reveals, pronunciation playback, dictionary queries, and status changes do not create extra exposures. See [learning behavior and testable ordering](learning-engine.md).

Performance measures include pooled DB and HTTP connections, set-based inserts during unit selection, indexes for the common owner, syllabus and history lookups, capped search and study pages, a bounded provider cache, and long-lived caching for hash-named frontend assets. Vocabulary substring search uses PostgreSQL expressions without a separate search service. Large production data volume and throughput were outside the local fixture test scope.

## Security and dependencies

The same-origin browser architecture uses an HttpOnly opaque session cookie, a separate per-session CSRF token, secure production cookies, exact Origin validation, PostgreSQL authentication counters, request size limits, protected routes, and per-resource ownership checks. Argon2id replaces bcrypt on applicable successful legacy logins. Parameterized queries remove interpolated SQL. React renders dictionary output as text. Request logs include a correlation ID and exclude sensitive payloads. Application errors and upstream failures are separate. See [security and required credential rotation](security.md).

Dictionary and speech integrations validate response content and sizes, reuse connections, enforce deadlines and retries, share bounded caches, and gracefully degrade when providers fail. The default Free Dictionary API can run without a key. API Ninjas and VoiceRSS are optional. Browser speech is available without a provider key when the device has a supported voice. A separate live Free Dictionary API smoke request returned three synonyms. Tests exercised both provider adapters with deterministic responses and confirmed that vocabulary reads are independent of provider availability. [Provider configuration and behavior](integrations.md).

| Check | Result |
| --- | --- |
| pip-audit | No known vulnerabilities reported in the installed backend dependency set |
| npm audit | No reported vulnerabilities in the npm dependency set |
| Bandit | No reported security findings. A targeted annotation documents the comparison that rejects the known Compose demonstration password |
| Gitleaks | No leaks found in a copied snapshot of the current application source, excluding ignored dependency/build directories and pre-existing IDE metadata |
| GitHub Actions | Jobs configured for code quality, PostgreSQL migrations and tests, audits, source scan, Docker builds and browser tests. `actionlint` passed locally. No hosted Actions run was triggered |

## Automated and live verification

| Gate | Result |
| --- | --- |
| Poetry installation, lock consistency, Ruff lint/format and Mypy | Passed locally |
| Backend Pytest on isolated PostgreSQL | 49 passed. **94.64% line coverage** (1,113 of 1,176), **82.87% branch coverage** (179 of 216), and **92.82% combined coverage** |
| Migration and transaction regressions | 8 PostgreSQL integration tests passed. Covered populated stamped and unversioned adoption, preservation, conflict rollback, migration-lock serialization, constraints, imports, and concurrent learner operations |
| Frontend | 12 Vitest and React Testing Library tests passed. ESLint, Prettier, strict TypeScript, generated-type drift check, and Vite production build passed |
| Native application | Uvicorn, Vite, same-origin API proxy, readiness and a protected route verified |
| OpenAPI | Generated from the backend without connecting to a database. Frontend contract generation and drift check are part of the build gates |
| Containerized application | Built backend and frontend images, started PostgreSQL, ran the separate migration and seed jobs, exercised liveness/readiness and checked SPA/API routing through Nginx. Both ARM64 and Linux AMD64 images built. The AMD64 backend import and Nginx configuration checks passed |
| Production-mode smoke test | Local TLS terminator verified HTTPS session cookies, CSRF failure paths, logout, readiness, structured request logs, and schema availability. Interactive Swagger was disabled |
| Playwright | 4 passed in the final `make check` run, exercising against the live Nginx/FastAPI/PostgreSQL stack, covering desktop and a Pixel 7 mobile viewport |

The browser suite registered and logged in as real test users, browsed books and units, selected a unit, searched vocabulary, displayed Persian and English source content, fetched deterministic synonyms, and played the deterministic WAV response. It exercised intentional reveal, exposure deduplication, status changes, history and progress persistence after reload and deselect/reselect, logout, protected routes, and cross-user isolation. Browser checks also exercised light, dark, and system themes.

## Browser artifacts

Reviewed the 1,440-pixel desktop and 412 × 839 mobile viewports for spacing, active navigation, focus visibility, scrollbar behavior, and Persian/English rendering. The mobile navigation now reserves scroll padding for focus. Single-character study shortcuts apply only while focus is inside the study card. The study-desk image is an original generated still life. The bilingual UI uses locally bundled Fraunces, DM Sans, and Vazirmatn with OFL notices.

| View | Desktop | Mobile |
| --- | --- | --- |
| Overview | [Light](screenshots/desktop-overview-light.png) | [Light](screenshots/mobile-overview-light.png) |
| Vocabulary detail | [Light](screenshots/desktop-vocabulary-light.png) · [Dark](screenshots/desktop-vocabulary-dark.png) | [Light](screenshots/mobile-vocabulary-light.png) · [Dark](screenshots/mobile-vocabulary-dark.png) |

## Files and review status

- Added `backend/app/` for the FastAPI application, `backend/migrations/` for the legacy and current revisions, `backend/scripts/` for the importer and tooling, and `backend/tests/` for unit, API and PostgreSQL checks.
- Added `frontend/src/`, `frontend/public/`, `frontend/tests/`, `frontend/e2e/` and the generated `frontend/src/api/schema.d.ts`. Fonts are served locally with their OFL notices.
- Added the Poetry and npm lockfiles, `.env.example`, a Makefile, Dockerfiles and ignore files, `compose.yaml`, Nginx and the test stack under `infrastructure/`, and `.github/workflows/ci.yml`.
- Added `README.md`, `AGENTS.md`, and operational and design documentation in `docs/`.
- Retired root `app.py`, `config.py`, `models.py`, `requirements.txt`, `wsgi.py`, `t.py`, `tmp.py`, the legacy `migrations/`, Jinja `templates/`, and old assets in `static/`. Active migration logic and site-verification files now live in their respective applications.

The modernization was prepared on `fast-api` from `3dd8b93`. The final change set contains the replacement application and the legacy removals. The pre-existing `.idea/` directory, local environment files, and generated test outputs are outside that change set. `git diff --cached --check` passed on the staged changes.

## Reproduction commands

```sh
# Local Compose
cp .env.example .env
docker compose up --build

# Native setup after configuring a local PostgreSQL role and .env
make setup
make migrate
make seed
make dev

# Quality, contract, and verification
make lint format-check typecheck api-types-check
TEST_DATABASE_URL=postgresql+asyncpg://ci:ci-local-only@127.0.0.1:5432/postgres make test-backend
make test-frontend
cd frontend && npx playwright install chromium && cd ..
E2E_SCREENSHOTS=1 make test-e2e
cd frontend && npm run build
```

```sh
# Legacy migration, after backup and rehearsal
export DATABASE_URL="$VERIFIED_MIGRATION_DATABASE_URL"
export LEGACY_TIMESTAMP_TIMEZONE="$VERIFIED_LEGACY_TIMEZONE"
cd backend
poetry run alembic current
poetry run alembic upgrade head
poetry run alembic check

# Authorized import, or use make seed for the synthetic fixture
poetry run python -m scripts.import_vocabulary /path/to/authorized-vocabulary.csv
```

The local environment returned HTTP 403 while downloading Playwright's managed Chromium and rejected Docker Hub downloads for Python and Node. Browser tests passed using the installed Chrome channel and container builds used the Docker Official Image mirrors on public ECR. CI uses the normal Playwright installer and Docker image references.

```sh
E2E_SCREENSHOTS=1 E2E_CHROME_CHANNEL=chrome \
  PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.12-slim-bookworm \
  NODE_IMAGE=public.ecr.aws/docker/library/node:24-bookworm-slim \
  make test-e2e
```

## External operations and limitations

- An existing installation requires a manual backup and rehearsal before running the one-shot migration. Confirm the original timezone and resolve any records flagged by preflight. Existing learners sign in again after cutover.
- Rotate the old Flask secret, API Ninjas key, VoiceRSS key, and any RapidAPI key used by the legacy experiments. Configure fresh provider credentials only when enabling those services. Live API Ninjas and VoiceRSS accounts were outside the local test scope. The keyless dictionary passed a live smoke check.
- Import the real vocabulary only from an authorized source or the migrated database. The test corpus is synthetic.
- The suite covers Chromium desktop and mobile emulation. Physical mobile devices, other browser engines, assistive-technology audits, real-production traffic and real-production TLS infrastructure were outside the local verification scope.
