#!/bin/sh
# Create/update the read-only Postgres role Grafana uses. Idempotent: runs on
# every `docker compose up` (grafana-db-init service) and re-applies the password
# from GRAFANA_DB_PASSWORD, so rotating it is just "edit .env, compose up".
set -eu
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is not set}"
: "${GRAFANA_DB_PASSWORD:?GRAFANA_DB_PASSWORD is not set}"
export PGPASSWORD="$POSTGRES_PASSWORD"

psql -v ON_ERROR_STOP=1 \
     -h "${POSTGRES_HOST:-postgres}" -U "${POSTGRES_USER:-grinn_user}" -d "${POSTGRES_DB:-grinn_web}" \
     -v ro_pass="$GRAFANA_DB_PASSWORD" \
     -v owner="${POSTGRES_USER:-grinn_user}" \
     -v db="${POSTGRES_DB:-grinn_web}" <<'SQL'
SELECT 'CREATE ROLE grafana_reader LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_reader') \gexec
ALTER ROLE grafana_reader WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'ro_pass';
-- Belt and braces: even if a grant slips through, this role cannot write.
ALTER ROLE grafana_reader SET default_transaction_read_only = on;
ALTER ROLE grafana_reader SET statement_timeout = '15s';
ALTER ROLE grafana_reader CONNECTION LIMIT 10;
GRANT CONNECT ON DATABASE :"db" TO grafana_reader;
GRANT USAGE ON SCHEMA public TO grafana_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO grafana_reader;
-- Tables the app creates later (SQLAlchemy create_all / migrations) are readable too.
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public GRANT SELECT ON TABLES TO grafana_reader;
SQL
echo "grafana_reader role is ready."
