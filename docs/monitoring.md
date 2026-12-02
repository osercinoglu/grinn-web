# Monitoring: job dashboard and Pushover alerts

gRINN Web ships an optional Grafana service that reads the job database and
pushes job events to your phone through [Pushover](https://pushover.net).

- **Dashboard** (`gRINN` folder → *gRINN jobs*): live counts by status, jobs
  per hour, active jobs with progress, every job in the time range, failures
  with their error, and worker status. Job IDs link to the gRINN monitor page.
- **Pushover alerts** (one notification per job and event):

  | Alert | When | Priority |
  |---|---|---|
  | New job submitted | a job leaves *pending/uploading* (abandoned submissions are skipped) | normal |
  | Job started | a worker starts it | normal |
  | Job completed | it finishes, with run time | normal |
  | Job failed | failed or cancelled, with the first 200 chars of the error | high |
  | Job waiting in queue | still queued 2 h after submission | high, repeats daily |
  | Worker offline | a worker drops out (and again when it is back) | high |
  | Job database unreachable | Grafana cannot query Postgres for 3 min | high |

Grafana checks the database every minute, so pushes arrive within about a
minute of the change. It reads the `jobs` table, so it also sees status changes
made outside Celery tasks (reconciler, stale-submission sweep, `/abort`).

## Setup

1. **Pushover keys.** On pushover.net, copy your *User Key*, then *Create an
   Application/API Token* (e.g. "gRINN") and copy its token.
2. **Add to `.env`** (or `.env.frontend` for the distributed setup):

   ```bash
   COMPOSE_PROFILES=monitoring
   GRAFANA_ADMIN_PASSWORD=...        # Grafana login (user: admin)
   GRAFANA_DB_PASSWORD=...           # read-only DB role, created for you
   PUSHOVER_USER_KEY=...
   PUSHOVER_APP_TOKEN=...
   GRINN_PUBLIC_URL=https://grinn.bio-cloud.site
   ```

   Generate passwords with `python -c "import secrets; print(secrets.token_urlsafe(24))"`.
   Grafana refuses to start if any of these four secrets is missing.
3. **Start it:** `docker compose up -d` (with `COMPOSE_PROFILES` set), or
   `docker compose --profile monitoring up -d`.
4. **Open it.** Grafana listens on `127.0.0.1:3000` only. From your laptop:

   ```bash
   ssh -L 3000:localhost:3000 <server>
   ```

   then browse to http://localhost:3000. To publish it instead, put it behind
   your HTTPS reverse proxy and set `GRAFANA_ROOT_URL` to the public URL.
5. **Test Pushover:** *Alerting → Contact points → gRINN Pushover - jobs → Test*.

On the first start, every job from the last 6 hours triggers its alerts once.

## How it is wired

| File | Purpose |
|---|---|
| `docker/grafana/create-readonly-user.sh` | `grafana-db-init` one-shot: creates/updates role `grafana_reader` (SELECT only, read-only transactions, 15 s statement timeout) |
| `docker/grafana/entrypoint.sh` | stops Grafana from starting without its secrets |
| `docker/grafana/provisioning/datasources/` | Postgres connection as `grafana_reader` |
| `docker/grafana/provisioning/alerting/pushover.yml` | contact points (normal / high priority), message template, routing |
| `docker/grafana/provisioning/alerting/rules.yml` | the alert rules above, as SQL |
| `docker/grafana/dashboards/grinn-jobs.json` | the dashboard |

Secrets are never written into these files: Grafana substitutes
`${PUSHOVER_USER_KEY}` etc. from its environment, which compose fills from
`.env`. Provisioned items are read-only in the UI; change the files and run
`docker compose restart grafana`. To silence an alert type, set
`isPaused: true` on its rule in `rules.yml`.

Each rule is a SQL query: every returned row becomes its own alert, and its
text columns become labels used in the message. Keep the dollar sign out of
the provisioning YAML (Grafana reads it as an environment variable); use
`{{ .Labels.x }}` in annotations.

## Upgrading an existing deployment (security changes)

This release also closes two exposures. Before, Redis listened on all
interfaces **without a password** (the app could not send one), and Postgres
was published on all interfaces with a default password. Now:

- The app sends `REDIS_PASSWORD` on every Redis connection (Celery broker and
  result backend, job queue, worker registry).
- `docker-compose.yml` requires `POSTGRES_PASSWORD` and `REDIS_PASSWORD`, and
  publishes Postgres/Redis on `127.0.0.1` only (`POSTGRES_BIND_ADDR` /
  `REDIS_BIND_ADDR` to change). Webapp and workers inside compose are
  unaffected.
- `docker-compose.frontend.yml` still publishes both for remote workers, but
  requires both passwords.

Checklist, in one maintenance window:

1. **Postgres password.** `POSTGRES_PASSWORD` only applies when the database is
   first created. If you relied on the old default (`grinn_password`), rotate it:

   ```bash
   docker compose exec postgres psql -U grinn_user -d grinn_web \
     -c "ALTER USER grinn_user PASSWORD 'NEW-PASSWORD'"
   ```

   then put `POSTGRES_PASSWORD=NEW-PASSWORD` in `.env`.
2. **Redis password.** Add `REDIS_PASSWORD=...` to `.env`.
3. **Remote workers** (if any): set the same `POSTGRES_PASSWORD` and
   `REDIS_PASSWORD` in each `.env.worker` (or pass `--db-password` /
   `--redis-password` to `standalone-worker.py`) and restart them. If they
   connect to a `docker-compose.yml` host, also set
   `POSTGRES_BIND_ADDR=0.0.0.0` and `REDIS_BIND_ADDR=0.0.0.0` there and
   firewall ports 5432/6379 to the worker IPs.
4. `docker compose up -d` and check `docker compose ps` shows everything healthy.

Avoid `$` in passwords in `.env`; compose treats it as a variable reference.
