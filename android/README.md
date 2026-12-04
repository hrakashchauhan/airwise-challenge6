# AIRWISE Android

This is the Android host for the tested AIRWISE application. It packages the production Vite bundle in a native WebView so the Android build and the web application share one UI, one authentication flow, one map implementation, and the same live API contracts.

The bundle is built with:

- `VITE_DATA_MODE=live`
- `VITE_API_BASE_URL=https://airwise-api-ixcr.onrender.com`

Demo fixtures are not bundled as runtime data. They remain test-only in the source application.

## Build

From this directory:

```powershell
& 'D:/AGY/AQI Project/.tooling/gradle-8.9/bin/gradle.bat' assembleDebug
```

APK output:

`app/build/outputs/apk/debug/app-debug.apk`

## Install on a USB-debugging device

```powershell
& 'E:/Android/Sdk/platform-tools/platform-tools/adb.exe' devices -l
& 'E:/Android/Sdk/platform-tools/platform-tools/adb.exe' install -r app/build/outputs/apk/debug/app-debug.apk
```

The device must appear as `device` (not `unauthorized` or absent) before installation can proceed.
