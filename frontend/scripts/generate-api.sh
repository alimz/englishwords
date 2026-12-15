#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
temporary="$(mktemp -d)"
trap 'rm -rf "$temporary"' EXIT
(cd ../backend && poetry run python -m scripts.openapi) > "$temporary/schema.json"
./node_modules/.bin/openapi-typescript "$temporary/schema.json" --output "$temporary/schema.d.ts"
if [[ "${1:-}" == "--check" ]]; then
    diff -u src/api/schema.d.ts "$temporary/schema.d.ts"
else
    cp "$temporary/schema.d.ts" src/api/schema.d.ts
fi
