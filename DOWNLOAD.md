# AIRWISE Android download

## Download and install

Download the current universal Android package here:

**[Download AIRWISE for Android](https://github.com/hrakashchauhan/airwise-challenge6/raw/main/downloads/AIRWISE-Android-universal-v1.0.0.apk)**

The package is also stored in the repository at [`downloads/AIRWISE-Android-universal-v1.0.0.apk`](downloads/AIRWISE-Android-universal-v1.0.0.apk). The raw GitHub link downloads the APK directly when opened on a phone or desktop.

1. Download the APK.
2. Open it from the browser's Downloads notification or the Files app.
3. If Android asks, allow the browser or Files app to install an unknown app.
4. Confirm **Install**, then open **AIRWISE**.

## Compatibility

- Application ID: `com.airwise.app`
- Version: `1.0.0` (version code `1`)
- Minimum Android version: Android 6.0 / API 23
- Target Android version: API 35
- Package type: universal APK; no device-specific ABI download is required
- Required access: internet; optional coarse/fine location for “Use my location”
- Backend: live AIRWISE API (`https://airwise-api-ixcr.onrender.com`)

This is a signed debug build intended for evaluation and direct installation. It is not distributed through Google Play and it will not replace a separately signed Play Store build with the same application ID unless that build uses the same signing key.

## Release verification

The published APK was built from the `main` branch and verified with Android's APK signature verifier. The build is reproducible with:

```powershell
powershell -ExecutionPolicy Bypass -File .\ops\build_android.ps1
cd android
gradlew.bat assembleDebug
```

The build script refuses to package a local `localhost:8000` API URL and checks that the live API URL is embedded before the Android build starts.

For the web application and API links, see the [project README](README.md).
