# Testing

## Backend

Set `TEST_DATABASE_URL` to an administrative connection for an isolated PostgreSQL server. The tests create and remove uniquely named scratch databases. The test role needs `CREATEDB`. Use a standalone dev or CI server that contains only test data.

```sh
TEST_DATABASE_URL=postgresql+asyncpg://ci:ci-local-only@127.0.0.1:5432/postgres make test-backend
cd backend
poetry run ruff check .
poetry run ruff format --check .
poetry run mypy
poetry run bandit -r app scripts
poetry run pip-audit
```

Coverage tracks meaningful Python application lines and branches. The suite verifies real PostgreSQL constraints, transactional behavior, fresh and populated legacy upgrades, and application API behavior. Provider tests use injected HTTPX responses and exercise failure handling without network calls.

## Frontend

```sh
cd frontend
npm ci
npm run lint
npm run format:check
npm run typecheck
npm run api:check
npm test
npm run build
npm audit --audit-level=moderate
```

Vitest and React Testing Library exercise the React UI. The contract check regenerates TypeScript definitions to a temporary file and compares them with the current source, so a failed drift check leaves the worktree intact.

## Browser

Install the Playwright-managed browser once for your environment, then launch the isolated stack.

```sh
cd frontend && npx playwright install chromium && cd ..
make test-e2e
E2E_SCREENSHOTS=1 make test-e2e
```

`make test-e2e` builds the same production images as regular Compose, allocates a unique Compose project and PostgreSQL volume, migrates and imports the synthetic vocabulary, and runs desktop Chromium and Pixel 7 emulation through Nginx. It uses port 18080 by default. Choose a free port with `make test-e2e E2E_PORT=18081` when needed. The test runner tears down its own project and scratch volume. The test API injects canned dictionary and audio responses. The underlying application still performs real requests to its PostgreSQL database and serves real audio to the browser.

A failure keeps the Playwright trace and screenshots under `frontend/test-results/`. The HTML report lives under `frontend/playwright-report/`. Set `E2E_SCREENSHOTS=1` to keep successful pages in the test results. Then inspect them at desktop and mobile sizes. The reference captures use the synthetic fixture.

- Desktop [overview](screenshots/desktop-overview-light.png), [light vocabulary](screenshots/desktop-vocabulary-light.png), and [dark vocabulary](screenshots/desktop-vocabulary-dark.png).
- Mobile [overview](screenshots/mobile-overview-light.png), [light vocabulary](screenshots/mobile-vocabulary-light.png), and [dark vocabulary](screenshots/mobile-vocabulary-dark.png).

If the managed browser download is unavailable and Google Chrome is installed, set `E2E_CHROME_CHANNEL=chrome` for the local run. [Playwright browser channels](https://playwright.dev/docs/browsers).

For a separately prepared disposable stack, export `E2E_BASE_URL` in the frontend shell and run `npm run e2e`. That stack must use the synthetic fixture dataset and the test API.

## CI

GitHub Actions runs quality checks, PostgreSQL integration and migration tests, dependency scans, and production image builds with same-origin browser tests. The secret scanner inspects the checked-out source and redacts its matches. Legacy values still present in earlier commits require rotation. CI retains coverage and browser test artifacts and has no deployment step.
