# Deployment

The production entry point is the TLS terminator for the public origin. It forwards to Nginx on a loopback or private listener. Nginx serves the compiled frontend, resolves direct links to React routes, and forwards `/api/` to Uvicorn on the private Compose network. Only Nginx has a published port. Use the same origin for the API and frontend so session and CSRF cookies work with standard browser policies.

## Configuration

1. Set `APP_ENV=production` and `COOKIE_SECURE=true`.
2. Configure `ALLOWED_ORIGINS` with the exact HTTPS browser origins and `TRUSTED_HOSTS` with their hosts. Include `127.0.0.1` for the internal readiness probe. If you also use a TLS-terminating reverse proxy, preserve the original HTTP Host header including its port when nonstandard.
3. Set `COMPOSE_DATABASE_URL` to a password-authenticated `postgresql+asyncpg` connection. Set `COMPOSE_MIGRATION_DATABASE_URL` when a separate role owns schema changes. The API container only receives its runtime database URL. If using the bundled PostgreSQL service for a new production installation, set its password before first startup and use the matching URLs. Changing `POSTGRES_PASSWORD` after cluster initialization does not rotate an existing PostgreSQL login.
4. Keep secrets in the runtime environment or a deployment secret store that provides environment variables. Protect the environment file if using Compose. Percent-encode reserved characters in database credentials within URLs.
5. Keep the Nginx listener private, terminate HTTPS, and apply HSTS at the TLS edge. Configure Nginx's real IP directives to trust only the TLS ingress if it supplies client addresses. With the default configuration, the ingress address shares the Nginx API allowance of 40 requests per second with a burst of 100. The backend applies its own authentication and provider limits.
6. Configure optional provider keys only if enabling the corresponding services. Rotate any Flask secret or provider credential used by the legacy installation before deployment. Review `frontend/public/robots.txt` and `frontend/public/sitemap.xml` when changing the canonical deployment hostname.

The Compose images use the supported Python 3.12 and Node 24 lines, a multi-stage frontend build, and the upstream unprivileged Nginx image. Backend and frontend run with unprivileged users and read-only root filesystems. PostgreSQL keeps its data in a persistent volume. The temporary migration job is separate from application startup and no Uvicorn process applies migrations. [Compose startup ordering](https://docs.docker.com/compose/how-tos/startup-order/), [NGINX unprivileged image](https://github.com/nginx/docker-nginx-unprivileged).

## Deploy or upgrade

For an existing database, follow the [legacy migration runbook](migration.md) before publishing the replacement application. Back up the database, validate on a restored copy, and plan a maintenance window where no legacy processes are writing. Confirm the application database URL before running a migration.

```sh
docker compose up --build -d --wait
docker compose ps
```

Compose runs the one-shot migration service before starting the API. When the deployment system runs multiple application replicas, complete a single migration job before rolling out the replicas. Give the runtime role connection, schema usage, and necessary table and sequence privileges. Keep schema ownership and DDL privileges with the migration role. Configure database transport encryption and CA trust for externally hosted PostgreSQL.

Verify the published endpoint, then confirm registration or login and a full learning interaction using an authorized test account. Use the production origin when checking browser sessions.

```sh
curl -fsS https://englishwords.example/api/v1/health/live
curl -fsS https://englishwords.example/api/v1/health/ready
curl -fsS https://englishwords.example/api/v1/openapi.json >/dev/null
```

API readiness checks PostgreSQL. Provider outages can degrade dictionary and server pronunciation independently. Application logs contain the request identifier, method, path, status, and duration. Production logs use JSON. Aggregate access and application logs with appropriate retention and access controls.

To roll back application images, first confirm the prior application supports the migrated schema. The Flask schema upgrade changes database structures in place. Restoring the pre-upgrade backup into a separate database is the rollback path when a prior binary requires the legacy schema. Reconcile any progress recorded after the backup before restoring service.
