# Andaaza HTTPS staging

This stack runs on the staging computer with Docker Desktop. It uses a
temporary Cloudflare Quick Tunnel, a separate PostgreSQL 17 database and the
Sarvam subscription configured in the project .env. It has no published host
ports. Neither the local app on port 8000 nor its database is routed through
the tunnel. Use sample data only. Keep the computer awake and Docker online.

## Start or reconnect

Run from the project directory with Docker Desktop running and the project
Python environment installed. Ensure SARVAM_API_KEY is set in .env.

```powershell
.\.venv\Scripts\python.exe -m backend.stage_control start
```

The URL can change on restart. Use the printed HTTPS URL or check
`.staging/url.txt`. Enter the passcode from `.staging/access.txt` and sign in.
The gate cookie lasts one day. The test accounts created by the live check
are in `.staging/test-accounts.json`. Never share the admin password or
commit the .staging folder. The local development accounts are separate.

## Verify

```powershell
.\.venv\Scripts\python.exe -m backend.stage_control status
.\.venv\Scripts\python.exe -m backend.stage_check --live
.\.venv\Scripts\python.exe -m backend.stage_check
```

Run the live check first to seed disposable test accounts and the QA lesson.
It uses Chrome, Windows speech synthesis and real Sarvam credits. It reuses
the sample lesson if available and adds a test question and answer. The
second check verifies login and persisted data without new Sarvam requests.
Use the address from the local file only while the tunnel is active.

## Stop

```powershell
.\.venv\Scripts\python.exe -m backend.stage_control stop
```

Stopping removes the tunnel and containers while preserving the staging
database, credentials and push key. Keep the credentials with the database.
For a stable address independent of this machine, deploy to a persistent
host with its own managed secrets, database, domain and HTTPS configuration.
