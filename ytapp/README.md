# YT Local — Mobile App (React Native + Expo)

Mobile client for the local backend (FastAPI + Redis + MongoDB). Dark and purple theme.

## Table of contents

- [Features](#features)
- [Run the app](#run-the-app)
- [Build an Android APK with EAS](#build-an-android-apk-with-eas)
- [Project structure](#project-structure)
- [Notes and limitations](#notes-and-limitations)

## Features

1. **Add:** paste a YouTube link, choose or create a group (for example, *J-Pop*), and send it to the backend
   (`POST /api/v1/downloads`). Track its progress: queued → downloading → processing → ready. The app also shows
   phone-delivery and Google Drive backup status, with a **Retry Drive** action.
2. **Receive (queue 1):** when the app opens, returns to the foreground, is pulled to refresh, or a submission becomes
   *ready*, it signals that it is ready (`POST /devices/{id}/ready`), downloads each pending file to local storage,
   and acknowledges it with `POST /downloads/{id}/ack`. If a transfer is interrupted, no ack is sent, so the backend
   offers the item again the next time the app signals readiness.
3. **Library:** search, filter by group (*All*, *Ungrouped*, or a group), and play songs continuously. Long-press a
   song to select it, then group it (choose or create a group), remove it from a group, or delete it. A song can
   belong to multiple groups. New songs are MP3s and show their thumbnail; previously downloaded MP4s remain playable.
4. **Groups:** browse a grid of groups with item counts. Open a group to play it, add multiple songs from the library,
   or remove songs. Long-press a group to edit its name/color or delete it.
5. **Settings:** configure the server URL, API key, device ID, and test the connection.

If you select a group when submitting a link, the song is automatically added to that group when it reaches the phone.

## Run the app

```bash
npm install
npx expo install --fix      # align package versions with the Expo SDK
npx expo start
```

Open the app with **Expo Go** (the phone and computer must be on the same Wi-Fi network), or use
`npx expo run:android` / `npx expo run:ios` for a native build. In **Settings**, enter the IP address of the computer
running the backend, for example `http://192.168.1.50:8000`, the API key (if `API_KEY` is set in the backend), then
tap **Test connection**.

Native builds allow HTTP on the local network (cleartext on Android and `NSAllowsLocalNetworking` on iOS; see
`app.json`).

## Build an Android APK with EAS

The root [README](../README.md#3-build-an-apk-with-eas) contains the full instructions, including backend setup and
installation. The EAS `preview` profile in `eas.json` is configured for an installable APK. From this directory:

```bash
npm install
npx eas-cli@latest login
npx eas-cli@latest build --platform android --profile preview
```

Download the `.apk` from the build link when EAS finishes. After installing it, configure the backend URL and API key
in the app's settings. The APK contains the client only; the backend must be running separately.

## Project structure

```text
App.tsx
src/
  theme.ts, types.ts
  api/client.ts            # REST client (timeout, X-API-Key, readable errors)
  state/store.tsx          # global state + AsyncStorage persistence: settings, songs, groups, submissions
  services/
    sync.tsx               # submit URL, poll status, signal "ready", download + ack
    player.tsx             # expo-audio player and queue
    files.ts               # local file paths
  components/              # UI, SongRow, pickers, MiniPlayer
  screens/                 # Library, Add, Groups, GroupDetail, Settings
  navigation/RootNavigator.tsx
```

## Notes and limitations

- The app has not been built or tested in this environment. It targets **Expo SDK 54**. If an API does not match,
  the most likely differences are in `expo-file-system` (in SDK 54+, the classic API is in
  `expo-file-system/legacy`, used by `src/services/files.ts` and `sync.tsx`) or `expo-audio`.
- Synchronization runs while the app is open or when it returns to the foreground. There is no background sync or
  push notification support; that would require FCM/APNs and backend changes.
- Playback does not continue with the screen locked; background audio needs additional configuration.
- Only each song's ID and extension are stored in the library metadata. Audio files are kept in
  `documentDirectory/songs/{id}.{mp3|mp4}` and thumbnails in `documentDirectory/covers/{id}.jpg`.
- Groups and song-to-group assignments are stored **only on the phone**; the backend does not know about them.
