# BabyLanguage — Android app (Expo)

Expo SDK 58 / Expo Router app talking to the BabyLanguage JSON API (`/api`, Bearer token).
Android only for now.

## Server address

The URL is `EXPO_PUBLIC_API_URL`, inlined **at build time**:

- APK built by EAS: the `env` block of the profile in `eas.json` — the production server
  `https://15.235.198.251` (`.env` is git-ignored and not uploaded to EAS);
- dev (`npx expo start`): `mobile/.env` (copy `.env.example`), production server or a local one.

Using a local server running in WSL2 from a phone: the phone cannot reach WSL ports by default. Either enable mirrored
networking (`[wsl2] networkingMode=mirrored` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`)
or forward the port from Windows
(`netsh interface portproxy add v4tov4 listenport=8000 connectport=8000 connectaddress=<WSL IP>`),
and allow port 8000 in the Windows firewall. Use the Windows machine's LAN IP in the URL.

## Develop

```bash
npm install
cp .env.example .env               # set EXPO_PUBLIC_API_URL
npx expo start                     # scan the QR code with Expo Go (Android)
npx tsc --noEmit && npx expo lint  # typecheck + lint
npx expo-doctor                    # dependency / config checks
```

Browser preview (`npx expo start --web`): the API must allow the origin, e.g.
`BL_CORS_ORIGINS='["http://localhost:8081"]' docker compose up -d app`.

## Build an installable APK

```bash
npx eas-cli@latest login                                   # free Expo account
npx eas-cli@latest build -p android --profile preview      # cloud build -> link to the .apk
```

Open the link on the phone (or `adb install file.apk`). The `production` profile builds an
`.aab` for the Play Store.
