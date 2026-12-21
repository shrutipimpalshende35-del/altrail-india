# Windows startup and shutdown

The launcher starts Imported Railway Timetable Mode on ports 8080 and 8081. Run `START_ALTRAIL_INDIA.bat -Synthetic` for Synthetic Demonstration Mode. To change modes on the standard ports, first stop the two verified ALTRAIL processes as described below. For side-by-side testing, the [imported startup commands](REAL_DATASET_GUIDE.md#import-and-run-locally) use ports 8083 and 8084.

From File Explorer, open the project directory and double-click `START_ALTRAIL_INDIA.bat`. It verifies the existing virtual environment, seeds SQLite idempotently, starts the backend before the frontend, and checks both services. It prefers Microsoft Edge, with the Windows default browser as a fallback. Select `START_ALTRAIL_INDIA.bat -NoBrowser` from CMD to launch without opening a window. The launcher only clears the inherited optional TLS key-log destination in its child processes.

- Dashboard at [127.0.0.1:8080](http://127.0.0.1:8080/)
- API documentation at [127.0.0.1:8081/docs](http://127.0.0.1:8081/docs)
- Accounts and original synthetic database at `data/altrail_india.db`
- Expanded imported timetable at `data/railway_timetable_nationwide.db` (the earlier `data/railway_timetable.db` is preserved)
- Launcher diagnostics at `.venv/altrail-backend.err.log` and `.venv/altrail-frontend.err.log`

An existing service is reused only if its health response identifies the correct ALTRAIL component. If another program uses either port, the launcher reports the conflict and leaves that program running.

## Manual startup

Run `SETUP_ALTRAIL_INDIA.bat` first. For the default imported timetable mode, run the backend in one CMD window from the extracted project directory:

```cmd
set SSLKEYLOGFILE=
.venv\Scripts\python.exe -m uvicorn backend.api:imported_app --factory --host 127.0.0.1 --port 8081
```

In a second CMD window from the same directory:

```cmd
set ALTRAIL_BACKEND_URL=http://127.0.0.1:8081
set ALTRAIL_FRONTEND_PORT=8080
set ALTRAIL_TIMETABLE_MODE=imported
set SSLKEYLOGFILE=
.venv\Scripts\python.exe app.py
```

For the synthetic demonstration use `SETUP_ALTRAIL_INDIA.bat -Synthetic`, then start `backend.api:app` without `--factory` and set `ALTRAIL_TIMETABLE_MODE=synthetic` in the frontend window. Both manual modes use the local Python virtual environment.

The manual frontend reads `ALTRAIL_BACKEND_URL` if configured. HTTP is restricted to loopback addresses. HTTPS can be used with certificate verification for another configured backend. The launcher selects the local backend, and both development services run with reload disabled.

The local session survives a browser reload while the current frontend process is running. A frontend restart requires signing in again. For HTTPS configuration, see the [deployment checklist](DEPLOYMENT_GUIDE.md).

## Shutdown and tests

For manual startup, press Ctrl+C in each server console. For launcher startup, find the processes listening on 8080 and 8081 in Task Manager or use the following read-only PowerShell check to verify the process command line. Stop only the verified ALTRAIL Python processes in Task Manager.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8080,8081 |
    ForEach-Object { Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)" } |
    Select-Object ProcessId, CommandLine
```

From the project directory in CMD:

```cmd
.venv\Scripts\python.exe -m backend.provision_admin
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m pytest -q"
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m research.release_evaluation"
```

Administrator provisioning asks for an email and a password at the terminal. The automated tests and research evaluation use separate temporary databases.

## Fresh team installation
Extract the release to a writable local folder. Run `SETUP_ALTRAIL_INDIA.bat` to create a Python 3.13 environment, install pinned dependencies, seed the account/synthetic database and normalize the bundled licensed timetable sources. Use `SETUP_ALTRAIL_INDIA.bat -Synthetic` for the synthetic-only demonstration. Then use the launcher. For production, run both processes under a service manager with the environment in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). The launcher is intended for local academic use.
