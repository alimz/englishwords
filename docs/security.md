# Security model

```mermaid
sequenceDiagram
  participant Browser
  participant API
  participant PostgreSQL
  Browser->>API: POST /auth/login with JSON and allowed Origin
  API->>PostgreSQL: Commit IP and account rate-limit counters
  API->>API: Verify Argon2id or legacy bcrypt
  API->>PostgreSQL: Revoke presented session and persist new token hashes
  API-->>Browser: Set HttpOnly session cookie and readable CSRF cookie
  Browser->>API: Mutation with cookies, Origin and X-CSRF-Token
  API->>PostgreSQL: Check session expiration and resource ownership
  API-->>Browser: Result with request ID
```

New passwords use Argon2id. Existing bcrypt hashes retain their verification behavior, including the original 72-byte input limit. Successful bcrypt logins with at most 72 bytes rehash to Argon2id. Longer legacy inputs remain on bcrypt until a password reset workflow is introduced, because the stored hash cannot distinguish passwords sharing the original 72-byte prefix. The minimum length for new passwords is 12 characters. Account emails are trimmed and normalized for lookup. Legacy email spellings remain stored.

Each login and registration rotates opaque 256-bit session and CSRF tokens. PostgreSQL stores their SHA-256 digests and expiration. The session cookie is HttpOnly, SameSite=Lax, and host-only. Production adds Secure to both cookies. Authentication checks expiration on every protected request. Logout revokes the server record and clears the browser cookies. Browser-origin checks protect unauthenticated login and registration, and authenticated mutations also require the CSRF header associated with the session. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

Authentication limits use atomic PostgreSQL counters keyed by hashed IP and normalized account identifiers. The reverse proxy also limits requests by client address. Restrict trusted proxy IPs to the deployment link between Nginx and Uvicorn. Settings validate production HTTPS origins, Host values, cookies, and database credentials. The frontend CSP restricts scripts, styles, assets, and connections to the application's origin, with `blob:` allowed for fetched audio. The development Swagger page has its own policy for Swagger assets. The production API retains its OpenAPI JSON and disables the interactive page.

Ownership is enforced on every Magnet and study-session lookup. Catalog access requires authentication. Rendering uses React text nodes, including external synonyms. Logs exclude request bodies, tokens, cookies, and provider credentials. Keep HTTPX and Uvicorn request traces disabled when using live provider keys. Database and upstream errors have separate log events and generic client messages.

## Secret rotation and release

Rotate the legacy Flask signing secret, API Ninjas thesaurus key, VoiceRSS key, and any RapidAPI key present in the legacy experiments. Revoke the old values at the providers. Review any credentials supplied through the legacy WSGI or database deployment environment and rotate exposed values. Existing Flask cookies are obsolete and learners sign in again after cutover. Supply fresh provider keys only through deployment configuration. The new app can start without provider keys.

Earlier Git history can contain legacy values. When preparing a commit, review the intended staging set. Avoid staging local environment files or IDE metadata. CI scans the checked-out tree, audits the locked package installations, and performs static source analysis. Coordinate any Git history rewrite separately with repository owners.
