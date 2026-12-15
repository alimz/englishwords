# Development

Use Python 3.12, Poetry 2.1 or later, Node.js 24 LTS (or Node 22.12 or later), npm, and PostgreSQL 16. Docker Desktop or Docker Engine with Compose v2 provides an alternative to native PostgreSQL, Uvicorn, and Vite. Run commands from the repository root unless a command explicitly changes directory.

## Start with Compose

```sh
cp .env.example .env
docker compose up --build
```

Open [the application](http://127.0.0.1:8080). The default development configuration serves the OpenAPI UI at [API docs](http://127.0.0.1:8080/api/v1/docs) and the raw contract at [OpenAPI JSON](http://127.0.0.1:8080/api/v1/openapi.json). Docker starts a PostgreSQL service, applies migrations once, starts the API, and serves the production React build through Nginx. Use the same host you placed in the allowed origins.

A fresh database contains no vocabulary records. For local evaluation, load the explicitly synthetic fixture. This command works against the Compose database without connecting to a host PostgreSQL server.

```sh
docker compose run --rm --no-deps \
  -v "$PWD/backend/scripts/fixtures:/fixtures:ro" backend \
  python -m scripts.import_vocabulary /fixtures/vocabulary.csv
```

For an authorized dataset, follow [database migration and import](migration.md). The usual `make down` retains the PostgreSQL volume.

## Native setup

Create an isolated PostgreSQL database and login using your local PostgreSQL administrator. On development-only installations that already have matching roles, create a separate empty database and update `DATABASE_URL` accordingly. Set the actual development connection URL in `.env`. Pydantic reads that file itself.

```sh
cp .env.example .env
make setup
make migrate
make seed
make dev
```

Open [Vite](http://127.0.0.1:5173). Its proxy forwards `/api` to Uvicorn on port 8000, so cookies and CSRF stay same-origin. For a different native API port, set `VITE_API_PROXY_TARGET` before starting Vite. Use `make setup PYTHON=python3.13` if that supported interpreter is installed in place of Python 3.12.

To run each server separately:

```sh
cd backend
poetry run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

```sh
cd frontend
npm run dev -- --host 127.0.0.1
```

## Day-to-day commands

| Command | Purpose |
| --- | --- |
| `make build` | Build both container images. |
| `make up`, `make down`, `make logs` | Start, stop, and follow the Compose services. |
| `make migrate` | Upgrade the configured native database to Alembic head. |
| `make migration MESSAGE="Add an index"` | Generate a candidate revision for review against the configured database. |
| `make seed DATASET=/absolute/authorized/words.csv` | Apply an authorized CSV to the native database. With no override, use the synthetic fixture. |
| `make test-backend`, `make test-frontend`, `make test-e2e` | Run the three suites described in [testing](testing.md). |
| `make lint`, `make format-check`, `make format`, `make typecheck` | Check or format both applications. |
| `make api-types`, `make api-types-check` | Regenerate TypeScript types from the backend schema, or check for drift. |
| `make check` | Run quality gates, all test suites, and the frontend production build. |

Run `make api-types` whenever an API request or response model changes. Keep the generated TypeScript file in the same change as the backend contract and review the diff.

## Troubleshooting

- If registration returns a request verification error, check the exact scheme, hostname, and port against `ALLOWED_ORIGINS`. Add alternate development ports explicitly.
- If the API health check is unavailable, inspect `docker compose logs db migrate backend` or the native Uvicorn log. Resolve any migration preflight findings before retrying against legacy data.
- If examples or pronunciation transcriptions are missing from particular cards, inspect the imported source records. Empty source fields are allowed.
- External pronunciation requires a new provider key. Browser voice availability varies by device. Dictionary/provider outages leave local vocabulary available.
- Docker build hosts with a restricted registry can set `PYTHON_IMAGE` and `NODE_IMAGE` to the corresponding trusted mirrors. Use the same upstream release and platform when comparing builds.
