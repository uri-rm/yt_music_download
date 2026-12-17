# YT Local

A personal app for organizing and playing a local audio library on a phone. It combines a mobile app with a backend
that processes links, stores files, and synchronizes them when the phone is available.

## Table of contents

- [Motivation and responsible use](#motivation-and-responsible-use)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Personal deployment](#personal-deployment)
  - [Start the backend](#1-start-the-backend)
  - [Connect the mobile app](#2-connect-the-mobile-app)
  - [Build an APK with EAS](#3-build-an-apk-with-eas)
  - [Set up Google Drive credentials](#4-set-up-google-drive-credentials)
  - [Remote access](#5-remote-access)
- [Development and testing](#development-and-testing)

## Motivation and responsible use

The project started as a practical personal need: I did not want to take on the cost of a Spotify or YouTube Premium
subscription. Previously, collecting music through YouTube-to-MP3 conversion sites and then sending it through
WhatsApp was a manual, inconvenient process. With YT Local, the phone sends a link to a home server and receives the
file in a library with search, groups, and playback.

The app does not provide a subscription or grant rights to copy content. Use it only with material you own, that is
in the public domain, or that the rights holder permits you to download and keep. Downloads may be restricted by
copyright law and by the source service's terms; make sure you have authorization before using the app.

## Architecture

```text
┌──────────────────────────────┐       HTTP / REST        ┌─────────────────────────┐
│ Expo mobile app              │ ───────────────────────▶ │ FastAPI                  │
│ React Native + TypeScript    │ ◀─────────────────────── │                         │
│ Library, groups, player      │   status, audio, ack     │ yt-dlp → FFmpeg → MP3   │
└──────────────────────────────┘                          └────────────┬────────────┘
                                                                       │
                                              ┌────────────────────────┴────────────┐
                                              ▼                                     ▼
                                     MongoDB: download                  Redis: reliable queues
                                     metadata                            for delivery and backup
                                                                                     │
                                                                                     ▼
                                                                         Optional worker → Drive
```

- **Mobile app:** sends links, checks progress, and requests pending items when opened or brought to the foreground.
  It downloads files to the phone, confirms receipt, and keeps the library, groups, and preferences locally.
- **API:** validates and records requests, orchestrates processing, and exposes the REST API. Downloads and
  reconstruction run in the background.
- **Media processing:** `yt-dlp` obtains the media and thumbnail; `FFmpeg` prepares the MP3. Final and temporary
  files are stored in persistent Docker volumes.
- **Persistence and queues:** MongoDB stores download states and metadata. Redis maintains delivery and backup
  queues; AOF persistence helps preserve them across restarts.
- **Phone delivery:** the backend uses a pull model. The app announces that it is ready, downloads each pending
  file, and confirms receipt. An unconfirmed item can be offered again.
- **Optional backup:** a separate process consumes the backup queue and uploads to Google Drive when enabled. A
  backup failure should not prevent local delivery.

Queue behavior, API endpoints, backend configuration, and tests are described in
[ytbackend/README.md](./ytbackend/README.md). The mobile screens, synchronization, and app commands are described in
[ytapp/README.md](./ytapp/README.md).

## Technology stack

| Component | Technologies |
|---|---|
| Mobile app | React Native, Expo SDK 54, TypeScript, React 19 |
| Mobile audio and storage | `expo-audio`, `expo-file-system`, AsyncStorage |
| API | Python 3.12, FastAPI, Uvicorn, Pydantic |
| Data access | MongoDB 7, Beanie, Motor |
| Queues | Redis 7, Python `redis` client |
| Media processing | `yt-dlp`, FFmpeg |
| Optional backup | Google Drive API and OAuth 2.0 |
| Backend runtime | Docker and Docker Compose |

## Personal deployment

### 1. Start the backend

Requirements: Docker Desktop with Docker Compose. For local phone access, the phone and the computer running the
backend must be on the same Wi-Fi network.

In PowerShell, from the repository root:

```powershell
Set-Location .\ytbackend
Copy-Item .env.example .env
notepad .env
```

In `.env`, replace `API_KEY` with your own secret. The key is technically optional, but it is recommended even on a
private network. Google Drive backup is disabled by default, so no Drive credentials are needed for local delivery.

Start the services:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api
```

Compose starts the API on port `8000`, MongoDB, Redis, and the backup worker. Check the service at
`http://localhost:8000/health` and the interactive API documentation at `http://localhost:8000/docs`. To stop the
containers without deleting data:

```powershell
docker compose down
```

Data is stored in Docker volumes. Do not use `docker compose down -v` unless you intend to delete those volumes and
their data.

### 2. Connect the mobile app

Open another terminal:

```powershell
Set-Location .\ytapp
npm install
npx expo start
```

Open the project with Expo Go, or build a native app as described in
[ytapp/README.md](./ytapp/README.md). In the app settings, configure:

- **Server URL:** the computer's local IPv4 address and port, for example `http://192.168.1.50:8000`. From the
  phone, `localhost` refers to the phone itself, not the computer.
- **API key:** the same value configured as `API_KEY` in the backend `.env`.
- **Device ID:** an identifier for this phone.

Use **Test connection** before sending links. If it cannot connect, check that both devices are on the same network,
the backend is running, and the firewall allows local connections to port `8000`. If the computer's IP address
changes, update it in the app settings.

### 3. Build an APK with EAS

EAS is already configured: the `preview` profile in [ytapp/eas.json](./ytapp/eas.json) uses internal distribution
and sets `android.buildType` to `apk`. No configuration change is needed to generate an APK.

You need Node.js/npm, an Expo account, and access to the EAS project configured in `app.json`. From a terminal:

```powershell
Set-Location .\ytapp
npm install
npx eas-cli@latest login
npx eas-cli@latest build --platform android --profile preview
```

If prompted to configure Android signing credentials, let EAS generate and manage a keystore for this personal
build. The build runs on EAS servers. When it finishes, open the link shown by the CLI or the build page in Expo and
download the `.apk`. Transfer it to the phone and install it; Android may ask permission to install apps from that
source.

After installation, open the app and configure the backend's local URL and the same API key from `.env` under
**Settings**. The phone must be able to reach the computer running Docker. The APK does not include the backend or
audio files; those are provided by your server.

### 4. Set up Google Drive credentials

Google Drive backup is optional. Leave `ENABLE_DRIVE_BACKUP=false` if you do not need it. To enable it, create OAuth
credentials for a Google account you control:

1. In [Google Cloud Console](https://console.cloud.google.com/), create or select a project.
2. Open **APIs & Services → Library**, find **Google Drive API**, and enable it for the project.
3. Configure the **OAuth consent screen**. For personal use, choose **External**, provide the required app and
   contact details, and add your Google account under **Test users** while the app is in testing.
4. Open **APIs & Services → Credentials → Create credentials → OAuth client ID**. Choose **Desktop app** and
   download the client JSON file.
5. Keep that JSON file private. From the `ytbackend` directory, install the OAuth helper and run the project's
   token script in a browser-enabled environment:

   ```powershell
   python -m pip install google-auth-oauthlib
   python .\scripts\get_refresh_token.py .\client_secret.json
   ```

   Sign in with the Google account that will own the backup. The script prints
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN`.
6. In Google Drive, create or choose the destination folder. Copy the folder ID from its URL (the text after
   `/folders/`) into `GOOGLE_DRIVE_FOLDER_ID`.
7. Put the printed values and folder ID in `ytbackend/.env`, then set `ENABLE_DRIVE_BACKUP=true`. Restart the
   Compose services so they load the new environment:

   ```dotenv
   GOOGLE_CLIENT_ID=your-client-id
   GOOGLE_CLIENT_SECRET=your-client-secret
   GOOGLE_REFRESH_TOKEN=your-refresh-token
   GOOGLE_DRIVE_FOLDER_ID=your-folder-id
   ENABLE_DRIVE_BACKUP=true
   ```

   Replace the placeholders with the actual values; do not use them literally. Then run:

   ```powershell
   docker compose up -d
   ```

   The command in step 5 expects `client_secret.json` to be in the current `ytbackend` directory; provide another
   path if you store it elsewhere.

The token script requests the full Google Drive scope (`drive`) so the worker can upload to the chosen folder. While
an OAuth app is in **Testing**, Google refresh tokens for these external apps may expire after seven days. For
longer-term personal use, review the publishing status in the consent-screen settings and move the app to production
if appropriate; Google may show an unverified-app warning or require verification, particularly for public use.
Reauthorize and generate a new token after changing the OAuth configuration.

Treat the client JSON and OAuth values as passwords: do not commit, publish, or send them to anyone. The backend
`.gitignore` excludes `.env`; keep the client JSON out of source control as well.

### 5. Remote access

The default setup is intended for personal use on a local network. Do not expose port `8000` directly to the
Internet. Remote access requires a secure setup, such as a reverse proxy with HTTPS, authentication, and suitable
network rules; that infrastructure is not included in this project.

## Development and testing

- Backend setup and tests: [ytbackend/README.md](./ytbackend/README.md).
- Mobile app commands and notes: [ytapp/README.md](./ytapp/README.md).
- The running API provides interactive OpenAPI documentation at `/docs`.
