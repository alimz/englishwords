# Legacy feature parity

The starting `fast-api` branch pointed to `3dd8b93`, the same commit as local `master`. The local differences were already staged. They included Flask-Migrate configuration and revision `88f4a631d7e0`, a production deployment-root assumption, crawler and site-verification routes, a working API Ninjas thesaurus request, VoiceRSS usage, and diagnostic provider scripts. The new implementation carries forward the implemented behavior and removes credentials and one-off experiments from the working tree.

| Legacy feature or data | Modern implementation | Compatibility or correction |
| --- | --- | --- |
| Register and sign in with email | Login and registration routes and React forms | Registration still signs in. New accounts use Argon2id and stronger validation |
| Flask cookie session | PostgreSQL server-side session and React session restoration | Existing accounts sign in again after cutover. Adds expiration, CSRF, revocation and logout |
| Vocabulary cards | Searchable, paginated Vocabulary and My Magnets views | Preserves English, Persian, definition, and transcription fields |
| Persian type and direction | Locally bundled OFL Persian font and language/direction attributes | Preserves mixed Persian and English content. Removes old assets with unverifiable redistribution rights |
| Example columns | Show English and Persian examples when available | Uses the stored examples that the old template omitted |
| Book and unit organization | Books and unit selection views based on stored book/unit numbers | Retains original IDs and partial selections |
| Select a unit | Idempotent selection endpoint and UI | Creates missing Magnets and Initial histories atomically |
| Deselect a unit | Idempotent deselection endpoint and UI | Deactivates Magnets and retains history and counts |
| Status IDs and colored labels | Status badges, controls, and progress counts | Keeps IDs 1–4. Status results refresh immediately |
| Current status and historical rows | Indexed latest-by-ID lookup and paginated history | Keeps legacy records and timestamp values. Repeated same-status mutations return the current status |
| Exposure counter | Dedicated event-ID endpoint called on an explicit reveal | Migrate the counter as bigint. Status updates, audio, and nested interactions do not increment it |
| Weighted ordering | Pure learning scheduler and paginated study sessions | Preserves the legacy distribution. A session maintains a consistent order across requests |
| API Ninjas synonyms and earlier free provider option | Configurable API Ninjas or Free Dictionary API | Deduplicates and bounds results, with degradation and caching |
| VoiceRSS and local provider experiments | Optional VoiceRSS plus browser speech fallback | Removes obsolete credentials and scripts. Validates audio and limits requests |
| Old partial dark styling | Light, dark, and system display preferences | Persists the appearance preference locally |
| Google verification, sitemap and robots | React public files served by Nginx | Retains site verification and updates crawler rules for private routes |
| Local initial Alembic migration | Adoptable `88f4a631d7e0` baseline plus modernizing revision | Tests fresh, stamped legacy, and unversioned legacy databases |
| Vocabulary source columns without UI | Retained `marked_w` and `num_sound` | Preserved on migration and import |
| Unowned mutations and state-changing GET routes | Owner-scoped REST writes with CSRF guard | Direct status and unit routes from Flask are replaced by the versioned API |

The original repository did not contain a distributable vocabulary dataset. The synthetic CSV supports tests and local demonstration. Production vocabulary must come from the migrated database or an authorized import.
