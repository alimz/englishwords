# Migrate a PostgreSQL installation

Alembic requires a live connection. Revision `88f4a631d7e0` recognizes the five legacy Flask tables and their primary keys and sequences. An installation created with Flask's model metadata can be adopted without manually stamping its database. An installation already stamped with `88f4a631d7e0` upgrades directly. A blank database runs both revisions and receives the four status rows. An unrecognized or partial legacy schema stops the migration.

## Staging rehearsal and backup

1. Identify the target database, schema, owner, PostgreSQL version, and migration account. Inspect the legacy process and database role settings to determine the original session timezone for stored naive values. Check recorded timestamps against known historical events before choosing `LEGACY_TIMESTAMP_TIMEZONE`.
2. Produce an access-controlled `pg_dump` archive and verify that it restores into a separate rehearsal database. Preserve the legacy application version and deployment configuration separately. Existing dumps contain password hashes and user information.
3. Run the upgrade and verification queries against the restored copy first. Measure how long the table locks and index builds take and schedule an appropriate maintenance window.
4. Stop legacy writes before the final backup and upgrade. Keep production off the new application until verification passes.

```sh
pg_dump --format=custom --file=englishwords-before-upgrade.dump "$LEGACY_PG_URI"
pg_restore --list englishwords-before-upgrade.dump
pg_restore --exit-on-error --no-owner --dbname="$REHEARSAL_PG_URI" englishwords-before-upgrade.dump
```

Use a standard PostgreSQL connection URI or a libpq service definition for `pg_dump`, `pg_restore`, and `psql`. The backend uses SQLAlchemy's `postgresql+asyncpg` URL syntax. Supply credentials through your deployment environment or libpq's password file. Set `DATABASE_URL` to the verified migration target and `LEGACY_TIMESTAMP_TIMEZONE` to the verified legacy timezone. A database with populated naive timestamps requires the timezone explicitly. Empty tables and existing timezone-aware timestamps can migrate without it.

```sh
export DATABASE_URL="$VERIFIED_MIGRATION_DATABASE_URL"
export LEGACY_TIMESTAMP_TIMEZONE="$VERIFIED_LEGACY_TIMEZONE"
cd backend
poetry run alembic current
poetry run alembic upgrade head
poetry run alembic current
poetry run alembic check
```

In Compose, the `migrate` service performs the upgrade before the application starts. For a populated database, inspect the Compose target and complete the backup procedure before running the migration with `docker compose run --rm migrate`.

## What the upgrade preserves

The existing tables and primary keys remain in place. The migration keeps word text, pronunciation, examples, book and unit numbers, optional legacy marker and sound fields, user email spellings, password hashes, Magnet relationships and history rows. It converts actual legacy wall-clock values to `timestamptz` using the configured timezone and leaves unknown timestamps null. Review clock changes with a subject-matter owner if the legacy starting time is ambiguous, including historical daylight-saving transitions.

The upgrade maps `selected = 1` to true and `0` or null to false, following the legacy active-Magnet query. Missing exposure counts become zero. An Initial history row is added only when a Magnet has zero history rows. Current status still comes from the highest history ID. Missing canonical status IDs are inserted, while existing status rows and titles remain. Local time fields added to new activity records are timezone-aware from creation.

## Conflict preflight

The migration checks for normalized-email collisions, duplicate user/word Magnets, orphaned ownership and history references, negative exposure counts, invalid selection values and unsupported status IDs. It reports up to 20 offending groups or rows per check using record IDs. It rolls back schema and row changes on failure. PostgreSQL sequence changes, when reached, only move forward and can leave gaps after a failure.

Use a restored copy to investigate. The duplicate checks below list all affected IDs grouped by account or word ownership. Protect these results as user data.

```sql
SELECT min(id) AS first_user_id, array_agg(id ORDER BY id) AS user_ids
FROM users
GROUP BY lower(btrim(email))
HAVING count(*) > 1
ORDER BY first_user_id;

SELECT user_id, word_id, array_agg(id ORDER BY id) AS magnet_ids
FROM magnets
GROUP BY user_id, word_id
HAVING count(*) > 1
ORDER BY user_id, word_id;
```

For duplicate Magnets, record a remediation map and archive all source rows with IDs and timestamps. Use the lowest Magnet ID as the canonical record. Repoint each history row to that Magnet with its original ID, timestamp and status. Retain active selection if any source row had `selected = 1`. The highest source count is a conservative exposure baseline because legacy requests updated every duplicate for the word in one write. Reconcile a different value only where supporting records establish it. Remove redundant rows from the live table only after confirming the verified archive, ownership mapping and history counts. Rehearse the procedure within a transaction and retain the remediation map with the backup.

For normalized-email collisions, preserve user IDs and verify account owners before assigning distinct addresses. For orphaned references, restore the original missing records or correct a known foreign-key mapping from authoritative records. For unsupported statuses, map records to IDs 1–4 using documented historical meaning and preserve the original values and rationale in the remediation log. Stop the upgrade when available data cannot establish the intended owner, count, selection, or status.

## Post-upgrade verification

Compare rehearsal and production results against pre-upgrade counts. `users`, `words`, and `magnets` counts should agree after planned remediation. History counts should agree after accounting for explicitly initialized Magnets. Compare samples by ID including password-hash equality, English and Persian text, examples, ownership, selection, counts and timestamp instants.

```sql
SELECT version_num FROM alembic_version;
SELECT count(*) FROM users;
SELECT count(*) FROM words;
SELECT count(*) FROM magnets;
SELECT count(*) FROM magnet_histories;
SELECT id, title FROM magnet_history_status WHERE id BETWEEN 1 AND 4 ORDER BY id;
SELECT selected, count(*) FROM magnets GROUP BY selected;
SELECT count(*) FROM magnets AS m
WHERE NOT EXISTS (SELECT 1 FROM magnet_histories AS h WHERE h.magnet_id = m.id);
SELECT user_id, word_id, count(*) FROM magnets
GROUP BY user_id, word_id HAVING count(*) > 1;
```

Verify application readiness, sign in with a designated legacy account, and confirm its selected units and study history. Existing Flask cookie sessions are invalidated at cutover. Users sign in with their existing passwords. The application upgrades a verified legacy bcrypt hash to Argon2id on login.

## Rollback

The revisions deliberately reject downgrade. Restore the verified pre-upgrade backup into a separate PostgreSQL database and reconnect the legacy application after validating it. Resolve any writes made after cutover before switching back. Sequence gaps, password hash upgrades and new learning activity make an in-place reverse conversion unsuitable.

## Vocabulary import

Import only a dataset you are authorized to use. The importer accepts UTF-8 CSV with a header. `id`, `word_en`, `book_id` and `unit_id` are required and the three IDs must be positive integers. The optional fields are `word_fa`, `pron`, `dsc_en`, `marked_w`, `num_sound`, `exam_en`, and `exam_fa`. Allow the CSV writer to quote commas, embedded newlines and quotation marks. Blank optional values preserve the absence of source content. Example fields are stored as empty text when absent.

```sh
cd backend
poetry run python -m scripts.import_vocabulary /path/to/authorized-vocabulary.csv
```

A repeated identical import inserts zero records. Duplicate input IDs and differing data for an existing ID fail the transaction. Existing rows are preserved. Newly imported words in a previously selected unit gain Magnets when that unit is selected again. `backend/scripts/fixtures/vocabulary.csv` is a four-record synthetic fixture for development and tests. Keep production vocabulary files, backups and exports outside version control.
