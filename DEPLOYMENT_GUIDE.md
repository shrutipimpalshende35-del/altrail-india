# Deployment readiness

ALTRAIL INDIA is a local academic release. The supported setup uses Python 3.13, the packages pinned in `requirements.txt`, and the existing project virtual environment. NiceGUI listens on loopback port 8080 and the backend listens on loopback port 8081. Public hosting remains a separate milestone.

## Environment

| Variable | Current behavior |
| --- | --- |
| `ALTRAIL_BACKEND_URL` | Defaults to `http://127.0.0.1:8081`. Use a loopback HTTP URL or a certificate-verified HTTPS URL. |
| `ALTRAIL_PUBLIC_ORIGIN` | Omit for local use. For a future HTTPS proxy, set the exact browser-visible origin including the port if nonstandard, with no path. It enables Secure cookies and sets the trusted origin for mutations and WebSockets. |
| `ALTRAIL_ENV` | Set to `production` for public deployments. Registration requires at least 12 characters in production or with a public origin. |
| `ALTRAIL_PASSWORD_MIN_LENGTH` | Optional registration minimum from 6 to 128 characters. Production and administrator provisioning enforce a minimum of 12 even with a lower configured value. Existing password hashes remain valid. |
| `ALTRAIL_SESSION_SECRET` | Local startup can generate a process-only secret. HTTPS mode requires a secret of at least 32 characters. Inject a long random value from your hosting secret manager. |
| `NICEGUI_STORAGE_PATH` | Optional framework storage directory. Keep it private. The account bearer registry remains in process memory. |
| `SSLKEYLOGFILE` | The startup helper clears an inherited key-log destination for its child processes. TLS certificate verification stays enabled. |

## Before any public release

1. Terminate HTTPS at a trusted reverse proxy, keep FastAPI private, and proxy WebSocket traffic from the configured frontend origin. Verify the allowed Origin and cookie policy with browser tests on the intended hostname.
2. Keep a single frontend process for the current in-memory session registry, or replace it with a shared, access-controlled session store before adding replicas. Framework cookies carry a signed browser ID. API tokens stay server-side and expire after 12 hours. Restarting the frontend clears the registry. [Starlette middleware](https://starlette.dev/middleware/)
3. Inject secrets through the process environment, use unique administrator passwords, and keep database files and backups away from publicly served paths. Add login throttling, resource limits, secure reverse-proxy logs and monitoring. Exclude Authorization, Cookie, credentials, CSV contents and full request bodies from logs.
4. Store `data/altrail_india.db` on a persistent volume. Back up with SQLite's online backup API or a controlled offline copy. Test a restore into an isolated location, then check database integrity and foreign keys. Keep backup retention and access controls appropriate for account history and preferences.
5. Rehearse schema upgrades against a backup and verify rollback procedures. Branch and review release changes before deployment.

SQLite fits a small single-host prototype. It permits multiple readers but serializes writers. Sustained concurrent writes, replica coordination, or a requirement for separate database servers are reasons to consider PostgreSQL, schema migrations and transaction tests.

The expanded benchmark is separate from the primary database. Neither configuration provides official railway data, live seats, or booking functionality.


## Shruti's deployment rehearsal

Use a single writable host or VM with Python 3.13 and the project directory on persistent storage. The frontend and backend run as two independent Python processes on the same machine. The production-facing network service is an HTTPS reverse proxy. The application's host is deliberately loopback, which is appropriate for this topology. Configure the frontend port with ALTRAIL_FRONTEND_PORT and FastAPI's port with Uvicorn's --port flag. Use the same local port in ALTRAIL_BACKEND_URL.

### Install and initialize

Windows CMD, from the extracted project directory:

```cmd
SETUP_ALTRAIL_INDIA.bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q
START_ALTRAIL_INDIA.bat
```

For a Linux VM, from the extracted project directory:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m database.seed
.venv/bin/python -m database.railway_import
.venv/bin/python -m pytest -q
```

The bundled licence and data provenance information are in data/real_railway/LICENSE and NATIONWIDE_DATABASE_UPGRADE.md. No pre-existing account databases are shipped.

### Environment and process commands

Use .env.example as a reference for your service manager's environment. Python does not automatically read this file. For production configure both processes with ALTRAIL_ENV=production and ALTRAIL_PASSWORD_MIN_LENGTH=12. Set ALTRAIL_PUBLIC_ORIGIN to the exact real HTTPS origin, ALTRAIL_SESSION_SECRET to a random secret of at least 32 characters supplied by the hosting secret manager, ALTRAIL_TIMETABLE_MODE=imported, ALTRAIL_BACKEND_URL=http://127.0.0.1:8081 and ALTRAIL_FRONTEND_PORT=8080. The proxy should use the same origin. Omit the public origin during a local rehearsal. Generate a secret privately with Python's secrets.token_urlsafe(48); do not publish it or paste it into the example file.

Start the backend first, then the frontend, using separate service entries with the project directory as their working directory. Do not enable reload or multiple frontend workers.

```sh
.venv/bin/python -m uvicorn backend.api:imported_app --factory --host 127.0.0.1 --port 8081
.venv/bin/python app.py
```

For Windows replace .venv/bin/python with .venv\Scripts\python.exe. For an isolated synthetic mode change the API module to backend.api:app without --factory and set ALTRAIL_TIMETABLE_MODE=synthetic. Use a dedicated persistent data directory per environment.

### Reverse proxy and external access

Configure the HTTPS reverse proxy to forward the public hostname to http://127.0.0.1:8080, including WebSocket upgrades on the same origin. Use HTTP/1.1 upstream and forward Host, X-Forwarded-Proto and Origin. Allow WebSocket connections and reasonable search timeouts. Redirect HTTP to HTTPS using the reverse proxy, use a trusted certificate and keep port 8081 private. Do not expose FastAPI, the SQLite files, development logs or NiceGUI storage through a static file server. The frontend's session cookie is Secure in HTTPS mode.

Use a service manager that starts the backend and frontend after boot, restarts them if they fail, and stores environment secrets privately. SQLite is suitable for this single-machine release. Keep one frontend process since its browser session registry is maintained in memory. Provide sufficient RAM for the timetable and bounded searches. No multi-worker scaling has been verified.

### Health and acceptance checks

- Backend: http://127.0.0.1:8081/health — status ok, dataset_mode imported and routable_stations 7360.
- Frontend: http://127.0.0.1:8080/health — status ok, dataset_mode imported.
- Dashboard: http://127.0.0.1:8080/ — HTTP 200, ALTRAIL INDIA.
- At the actual HTTPS hostname, verify login, secure cookie and WebSocket interaction, exact direct search, verified example and Saved Journeys. Provision an administrator only through python -m backend.provision_admin. Confirm ordinary passengers cannot access administrative APIs.
- Before public exposure, implement proxy login rate limiting, resource limits, monitoring, safe logs, TLS renewal and a host access policy. Test production registration enforces 12 or more characters. Review old academic accounts separately if migrating an existing database. The clean team distribution has no existing accounts.

### Backup and recovery

Keep both generated databases and source data outside ephemeral container filesystems. In a VM, store the entire project data directory on a persistent volume accessible only to the service account. Protect NICEGUI_STORAGE_PATH similarly. Restrict private backup access.

Use SQLite's online backup API even while the application is running. From the project directory, run a small script in the virtual environment. Choose a new private backup directory each time:

```python
from pathlib import Path
import sqlite3

backup = Path("backups") / "new-dated-backup-directory"
backup.mkdir(parents=True, exist_ok=False)
for filename in ("altrail_india.db", "railway_timetable_nationwide.db"):
    source = (Path("data") / filename).resolve()
    with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as original:
        with sqlite3.connect(backup / filename) as saved:
            original.backup(saved)
            assert saved.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert saved.execute("PRAGMA foreign_key_check").fetchall() == []
```

For recovery, stop both services, copy the selected backup to an isolated rehearsal directory, check integrity and foreign keys, and launch against those files. Verify a saved journey and search before restoring to production. Preserve the current files separately before replacing anything, and retain the matching source revision. Never serve backups over HTTP.

### Troubleshooting

| Symptom | Action |
| --- | --- |
| Python or package import error | Confirm Python 3.13, selected virtual environment and pip check. Re-run the setup. |
| Backend unavailable | Read service logs, inspect the configured URL and verify /health. |
| Empty imported timetable | Confirm both licensed source JSONs and GeoJSON are present, then run the importer in a fresh data directory. |
| No feasible journey | Try a verified example, check station codes, operating weekdays and settings. Imported fare/class availability is limited. |
| Origin forbidden or WebSocket fails | Match ALTRAIL_PUBLIC_ORIGIN exactly to the HTTPS hostname and enable WebSocket proxying. |
| Session lost after restart | Sign in again. Session registry is process-local. |
| Database missing after restart | Check the mounted persistent directory and service working directory. |
| TLS key log permission error on Windows | Clear only SSLKEYLOGFILE in the launched process. Retain certificate verification. |

This handover is ready for local deployment rehearsal. Actual public hosting, hostname verification, HTTPS proxy hardening and production load testing remain Shruti's deployment tasks.
