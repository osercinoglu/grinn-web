#!/bin/sh
# Refuse to start Grafana with missing secrets instead of starting half-configured
# (no admin password = default admin/admin; no Pushover keys = silent alerts).
set -eu
missing=""
for v in GF_SECURITY_ADMIN_PASSWORD GRAFANA_DB_PASSWORD PUSHOVER_USER_KEY PUSHOVER_APP_TOKEN; do
    eval "val=\${$v:-}"
    [ -n "$val" ] || missing="$missing $v"
done
if [ -n "$missing" ]; then
    echo "grinn-grafana: missing required settings:$missing" >&2
    echo "Set GRAFANA_ADMIN_PASSWORD, GRAFANA_DB_PASSWORD, PUSHOVER_USER_KEY and PUSHOVER_APP_TOKEN in your .env file." >&2
    exit 1
fi
exec /run.sh "$@"
