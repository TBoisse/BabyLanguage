# BabyLanguage — Android app (Kotlin + Jetpack Compose)

Native Android app talking to the BabyLanguage JSON API (`/api`, Bearer token). Same 5 tabs as the
website. Built locally with Gradle, no cloud service.

## Requirements

- JDK 17 (`java -version`).
- Android SDK: either Android Studio, or the command-line tools only:

  ```bash
  mkdir -p ~/Android/Sdk/cmdline-tools && cd ~/Android/Sdk/cmdline-tools
  curl -LO https://dl.google.com/android/repository/commandlinetools-linux-16111833_latest.zip
  unzip commandlinetools-linux-*_latest.zip && mv cmdline-tools latest
  export ANDROID_HOME=~/Android/Sdk            # add to ~/.bashrc
  yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses
  $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platform-tools" "platforms;android-36" "build-tools;36.0.0"
  ```

  Gradle finds the SDK through `ANDROID_HOME` or `sdk.dir` in `local.properties`.

## Server address

`BuildConfig.API_URL`, fixed **at build time**: production `https://bl.creafriendly.fr` by default, overridable in
`mobile/local.properties` (git-ignored):

```properties
api.url=http://10.0.2.2:8001
```

`10.0.2.2` is the host machine as seen from the Android emulator. Release builds only allow HTTPS; debug builds
also allow plain HTTP (`app/src/debug/res/xml/network_security_config.xml`).

Using a local server running in WSL2 from a phone: the phone cannot reach WSL ports by default. Either enable
mirrored networking (`[wsl2] networkingMode=mirrored` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`) or
forward the port from Windows (`netsh interface portproxy add v4tov4 listenport=8001 connectport=8001
connectaddress=<WSL IP>`), and allow port 8001 in the Windows firewall. Use the Windows machine's LAN IP in the URL.

## Build

```bash
cd mobile
./gradlew assembleDebug      # -> app/build/outputs/apk/debug/app-debug.apk
./gradlew assembleRelease    # -> app/build/outputs/apk/release/app-release.apk (minified)
./gradlew lint               # Android lint
adb install -r app/build/outputs/apk/release/app-release.apk
```

Release signing: without `keystore.properties` the release APK is signed with the debug key (fine for
side-loading, but an APK signed with another key cannot update it). To use a real key:

```bash
keytool -genkeypair -v -keystore babylanguage.jks -alias babylanguage -keyalg RSA -keysize 2048 -validity 10000
```

then `mobile/keystore.properties` (git-ignored, like the `.jks`):

```properties
storeFile=babylanguage.jks
storePassword=…
keyAlias=babylanguage
keyPassword=…
```

## Code

`app/src/main/java/com/babylanguage/app/`:

- `MainActivity.kt`: login vs. signed-in switch, bottom bar (5 icons, the active one bigger with its title),
  navigation (`planning`, `extract`, `vocabulary`, `learn`, `profile`, `extraction/{id}`, `train/{part}`).
- `data/`: `Api` (OkHttp + kotlinx.serialization, French error messages from FastAPI's `detail`), `Models`
  (API shapes, `src/babylanguage/api/schemas.py`), `Session` (token and active profile in app-private
  SharedPreferences, account/profiles/languages), `Images` (camera photos in the cache through a `FileProvider`,
  thumbnails, HEIC converted to JPEG before the upload), `Speech` (text-to-speech voice of the phone for the listening
  exercises, microphone recording for the speaking ones).
- The introduction page is on the website only: the app opens on the sign-in screen (`LoginScreen`).
- `ui/Theme.kt`: website palette and word state colours. `ui/components/`: shared widgets, line icons, word blocks, their legend and
  "⋯" menu (optimistic update), annotated text (and the readings above its kanji), ordered image list, filters and pages of the library, confirmation dialog. `ui/screens/`: one file per screen; `LearnScreen` =
  today's parts and the month, or the choice of a program, `StudyScreen` = vocabulary, `ExerciseScreen` = the four kinds of exercises.

The microphone permission is asked at the first speaking exercise. Listening needs a voice of the learned language on the
phone (Android settings, text-to-speech). The launcher icon and `drawable-nodpi/logo.png` come from `assets/logo/`.
