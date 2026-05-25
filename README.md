# Workplace Presence Monitoring MVP

Computer vision MVP for monitoring whether at least one worker is present inside a configured workplace zone.

## What It Does

- Reads one camera source, starting with the laptop webcam.
- Runs YOLO person detection on each frame.
- Lets you draw a normalized workplace zone in the web dashboard.
- Counts how many detected people are currently inside the workplace zone.
- Raises an alert when no detected person is inside the zone for 30 seconds.
- Supports shift schedules so alerts can be paused outside working hours.
- Builds downtime reports for today, week, and month.
- Exports absence incidents to CSV.
- Lets operators mark alerts as confirmed, false alarm, or ignored.
- Stores SQLite event logs and alert snapshots.
- Sends Telegram notifications when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are configured.

## Project Layout

- `backend/` - FastAPI backend, camera monitoring worker, SQLite storage, Telegram notifier.
- `frontend/` - React + TypeScript dashboard.
- `data/` - runtime database and snapshots, created automatically and ignored by git.

## Setup

Copy the environment template:

```powershell
Copy-Item .env.example .env
```

Set a real admin password before exposing the app:

```powershell
ADMIN_USERNAME=admin
ADMIN_PASSWORD=replace-with-a-strong-password
SESSION_SECRET=replace-with-a-long-random-secret
```

Install backend dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install frontend dependencies:

```powershell
cd ..\frontend
npm install
```

## Run

Start the backend:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend:

```powershell
cd frontend
npm run dev
```

Open the Vite URL, usually `http://localhost:5173`.

The first YOLO run may download the model weights configured by `YOLO_MODEL`.

Default local admin credentials from `.env.example` are `admin/change-me`.

## Telegram

Create a Telegram bot with BotFather, put the bot token and target chat ID into `.env`, then use the dashboard test button or call:

```powershell
Invoke-RestMethod -Method Post http://localhost:8000/api/notifications/test
```

## Business Endpoints

- `POST /api/auth/login` - admin login.
- `POST /api/auth/logout` - admin logout.
- `GET /api/auth/me` - current admin session.
- `GET /api/schedule` - current working schedule.
- `PUT /api/schedule` - update shift schedule and breaks.
- `GET /api/reports/absence?period=today|week|month` - downtime report.
- `GET /api/reports/absence.csv?period=today|week|month` - CSV export.
- `PATCH /api/events/{event_id}/review` - mark alerts as `confirmed`, `false_alarm`, or `ignored`.

## Vercel Frontend Deploy

This repo includes `vercel.json` for deploying only the React dashboard to Vercel.

The Python backend should run on the machine or server that can access the cameras. Vercel is not a good fit for the webcam/YOLO monitor process because it needs a persistent camera connection and a long-running worker.

In Vercel project settings, set:

```text
VITE_API_BASE_URL=https://your-backend.example.com
VITE_CAMERA_ID=default
```

On the backend host, set CORS and cross-site cookie settings:

```text
CORS_ORIGINS=https://your-vercel-app.vercel.app
SESSION_COOKIE_SECURE=true
SESSION_COOKIE_SAMESITE=none
PUBLIC_BASE_URL=https://your-backend.example.com
```

For local development, keep:

```text
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
SESSION_COOKIE_SECURE=false
SESSION_COOKIE_SAMESITE=lax
```

## Tests

Core logic tests use the Python standard library and do not require FastAPI, OpenCV, or YOLO:

```powershell
python -m unittest discover backend/tests
```

API tests are included and automatically skipped until FastAPI dependencies are installed.
