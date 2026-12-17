# YT Local Backend

Personal, local backend (FastAPI + MongoDB/Beanie + Redis). It receives a YouTube URL from the phone, downloads
media in parts, reconstructs it with `ffmpeg`, and delivers it to the phone through a pending-items queue. An
independent asynchronous worker can also back up files to Google Drive.

> Use only with content you are authorized to download. Depending on the content and circumstances, downloading
> YouTube videos may violate copyright law or YouTube's Terms of Service.

## Table of contents

- [Flow](#flow)
- [Project structure](#project-structure)
- [Environment variables](#environment-variables)
- [Google Drive OAuth credentials](#google-drive-oauth-credentials)
- [Run with Docker](#run-with-docker)
- [Tests](#tests)
- [Endpoint examples](#endpoint-examples)
- [Design decisions and limitations](#design-decisions-and-limitations)

## Flow

```text
Phone ──POST /downloads {url}──▶ API (202) ──▶ audio + thumbnail (yt-dlp) ──▶ ffmpeg (.mp3)
                                                                       │
                                    ┌──────────────────────────────────┴─────────────────────────────────┐
                                    ▼                                                                    ▼
             QUEUE 1  ytdl:delivery:{device_id}:*                                QUEUE 2  ytdl:backup:*
             (pending phone delivery)                                            (Google Drive backup)
                                    │                                                                    │
 Phone ──POST /devices/{id}/ready──▶ receives pending items        backup-worker ──▶ Drive
 Phone ──GET  file_url─────────────▶ downloads the file             (retries with backoff,
 Phone ──POST /downloads/{id}/ack──▶ DELIVERED (not resent)          dead-letter, Mongo state)
```

**Queue 1 — phone delivery.** The backend cannot push to the phone without a notification channel, so it uses a pull
model: once processing finishes, the file is always enqueued for the device (including when the phone is offline).
When the phone reconnects, it sends `POST /api/v1/devices/{device_id}/ready`; the backend reserves pending items
(moves `pending → processing`) and returns them. The phone confirms each item using
`POST /api/v1/downloads/{id}/ack`. Unconfirmed items are offered again on the next `ready`; confirmed items remain
`DELIVERED` and are not resent.

**Queue 2 — Drive backup.** The file is added to this queue independently as soon as it is ready, if
`ENABLE_DRIVE_BACKUP=true`. The `backup-worker` consumes the queue, uploads the file (resumable chunked upload), and
stores `drive_file_id` in MongoDB. Failures are retried with exponential backoff
(`BACKUP_RETRY_BASE_SECONDS * 2^attempt`) up to `BACKUP_MAX_ATTEMPTS`; after that, the item moves to `dead` and
`backup_status=FAILED`. A backup failure never affects local delivery. Retry manually with
`POST /api/v1/downloads/{id}/backup/retry`.

Both queues use the same reliable pattern (`app/queues/base.py`): atomic `LMOVE` to a `processing` list, a retry
`ZSET`, and a `dead` list. Redis runs with AOF enabled so queues survive restarts.

## Project structure

```text
app/
  main.py, container.py, db.py        # app factory, dependency composition, Beanie initialization
  core/        config.py, errors.py
  domain/      models.py              # Download entity and status enums
  repositories/ documents.py, downloads.py   # Beanie documents and repository Protocol
  services/    downloader.py          # interface + yt-dlp (chunked download)
               processor.py           # interface + ffmpeg (reconstruction)
               download_service.py    # orchestration
               delivery_service.py    # queue 1
               backup_service.py      # queue 2 (processor)
  queues/      base.py, delivery.py, backup.py
  backup/      drive.py               # interface + Google Drive (OAuth2 refresh token)
  workers/     backup_worker.py
  api/         deps.py, routers/{downloads,devices,health}.py
  schemas/     downloads.py
scripts/get_refresh_token.py
tests/
```

## Environment variables

Copy `.env.example` to `.env`.

| Variable | Description | Default |
|---|---|---|
| `API_KEY` | If set, requires the `X-API-Key` header for `/api/v1/*` | empty (no auth) |
| `MONGO_URI`, `MONGO_DB` | MongoDB connection | `mongodb://mongo:27017`, `ytdl` |
| `REDIS_URL` | Redis connection | `redis://redis:6379/0` |
| `STORAGE_DIR`, `TMP_DIR` | Final and temporary files | `/data/storage`, `/data/tmp` |
| `MAX_CONCURRENT_DOWNLOADS` | Concurrent downloads | `2` |
| `YTDLP_FORMAT` | yt-dlp format selector | `ba[ext=m4a]/ba/b` |
| `AUDIO_BITRATE_KBPS` | Final MP3 bitrate | `192` |
| `YTDLP_HTTP_CHUNK_SIZE` | HTTP chunk size in bytes | 10 MiB |
| `YTDLP_CONCURRENT_FRAGMENTS` | Concurrent fragments | `4` |
| `DELIVERY_BATCH_SIZE` | Maximum pending items per `ready` request | `20` |
| `ENABLE_DRIVE_BACKUP` | Enables queue 2 and its worker | `false` |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REFRESH_TOKEN` | OAuth 2.0 credentials | — |
| `GOOGLE_DRIVE_FOLDER_ID` | Destination folder ID (the part after `/folders/` in its URL) | — |
| `BACKUP_MAX_ATTEMPTS` / `BACKUP_RETRY_BASE_SECONDS` | Backup retry settings | `5` / `30` |

## Google Drive OAuth credentials

Drive backup is optional. The detailed walkthrough is also available in the repository's
[main README](../README.md#4-set-up-google-drive-credentials). In brief:

1. Create or select a project in [Google Cloud Console](https://console.cloud.google.com/) and enable **Google Drive
   API**.
2. Configure the OAuth consent screen. For personal use, choose **External** and add your account as a test user.
3. Create an OAuth client ID of type **Desktop app** and download its JSON file as `client_secret.json`.
4. On a computer with a browser, from the `ytbackend` directory, install the helper and run:

   ```bash
   python -m pip install google-auth-oauthlib
   python scripts/get_refresh_token.py client_secret.json
   ```

5. Authorize the Google account that owns the backup. The script prints `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN`.
6. Create or choose a Drive folder and copy its ID from the URL after `/folders/`. Set that value as
   `GOOGLE_DRIVE_FOLDER_ID`.
7. Add these values to `.env` and set `ENABLE_DRIVE_BACKUP=true`. Recreate the containers so they load the new
   environment: `docker compose up -d`.

The script requests the full `drive` scope because the worker must upload to the selected folder. While an external
OAuth app is in **Testing**, Google refresh tokens may expire after seven days. For longer-term personal use, review
the publishing status and move the app to production if appropriate; Google may show an unverified-app warning or
require verification, especially for public use. Generate a new token after changing OAuth settings.

Treat `client_secret.json` and all OAuth values as passwords. Do not commit or share them. The backend `.gitignore`
excludes `.env`; keep the downloaded client JSON outside source control as well.

## Run with Docker

```bash
cp .env.example .env     # edit API_KEY and, optionally, Drive credentials
docker compose up --build
```

This starts `api` (port 8000), `backup-worker`, `mongo`, and `redis`. Interactive API docs:
http://localhost:8000/docs. If YouTube downloads start failing, update yt-dlp with
`docker compose build --no-cache`, since YouTube changes frequently.

## Tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Tests do not need MongoDB, Redis, ffmpeg, or Google. They use `fakeredis`, an in-memory repository, and fakes for the
downloader, processor, and backup service.

## Endpoint examples

```bash
H='-H X-API-Key:replace-with-your-secret'

# 1) The phone submits a link
curl -X POST localhost:8000/api/v1/downloads $H -H 'Content-Type: application/json' \
  -d '{"url":"https://youtu.be/dQw4w9WgXcQ","device_id":"pixel-8"}'
# -> 202 {"id":"3f2a...","status":"PENDING", ...}

# 2) Check status (download, delivery, and backup)
curl localhost:8000/api/v1/downloads/3f2a... $H

# 3) Signal reconnection: "I'm ready to receive pending items"
curl -X POST localhost:8000/api/v1/devices/pixel-8/ready $H
# -> {"device_id":"pixel-8","count":1,"items":[{"download_id":"3f2a...","file_url":"/api/v1/downloads/3f2a.../file", ...}]}

# 4) Download the file
curl -o audio.mp3 localhost:8000/api/v1/downloads/3f2a.../file $H

# 5) Confirm receipt (it will not be resent)
curl -X POST localhost:8000/api/v1/downloads/3f2a.../ack $H

# Extras
curl 'localhost:8000/api/v1/downloads?device_id=pixel-8' $H
curl -X POST localhost:8000/api/v1/downloads/3f2a.../backup/retry $H   # retry backup
curl localhost:8000/health
```

## Design decisions and limitations

- Downloads are processed by the API in the background with a semaphore. If the container restarts, incomplete
  downloads resume on startup. To scale later, the work could be moved to a separate worker.
- `requeue_processing()` at worker startup assumes there is only **one** backup worker.
- This is a local backend protected by a simple API key; do not expose it to the Internet without HTTPS and a
  suitable proxy.
