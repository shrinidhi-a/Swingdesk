#!/usr/bin/env bash
# Run on the destination Linux host. Only the domain belongs in .env.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
umask 077
docker compose version >/dev/null
docker info >/dev/null
if [[ ! -f .env ]]; then
    read -rp "Public hostname, e.g. desk.example.com: " domain
    if [[ ${#domain} -gt 253 || ! $domain =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]; then
        echo "Expected a lowercase DNS hostname only." >&2
        exit 1
    fi
    printf 'SWING_DOMAIN=%s\n' "$domain" > .env
fi
docker compose config -q
docker compose build --pull app
docker compose pull proxy
docker compose run --rm --no-deps -T app python -c '
import os
from backend import production, manage
production.validate_domain(os.environ["SWING_DOMAIN"])
if manage.ACCOUNT.exists() != manage.KEY.exists():
    raise SystemExit("Incomplete installation: recover the original account and backup key before proceeding.")
'
if docker compose run --rm --no-deps -T app test -f /data/account.json; then
    echo "Keeping the existing account and journal."
else
    echo "Create the private owner account."
    docker compose run --rm --no-deps app python -m backend.manage init
fi
docker compose up -d --wait --wait-timeout 90
docker compose ps
echo "Check HTTPS at your domain once DNS and certificate issuance complete."
echo "Save the recovery key off this server. See docs/DEPLOYMENT.md for backup and restore commands."
