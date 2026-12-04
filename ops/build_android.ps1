param(
  [string]$ApiBaseUrl = 'https://airwise-api-ixcr.onrender.com'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $repoRoot 'frontend'
$androidAssets = Join-Path $repoRoot 'android/app/src/main/assets'
$androidAssetFiles = Join-Path $androidAssets 'assets'

# Vite reads process environment values with higher precedence than .env. This
# prevents a local localhost URL from ever being packaged into the phone build.
$env:VITE_API_BASE_URL = $ApiBaseUrl.TrimEnd('/')
$env:VITE_DATA_MODE = 'live'
$env:VITE_SUPABASE_GOOGLE_ENABLED = 'false'

Push-Location $frontend
try {
  npm run build
} finally {
  Pop-Location
}

New-Item -ItemType Directory -Force -Path $androidAssetFiles | Out-Null
Copy-Item (Join-Path $frontend 'dist/index.html') $androidAssets -Force
Copy-Item (Join-Path $frontend 'dist/assets/*') $androidAssetFiles -Force

$entry = Get-ChildItem $androidAssetFiles -Filter 'index-*.js' |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1
if (-not $entry) { throw 'No Vite entry bundle was produced.' }
$entryText = Get-Content $entry.FullName -Raw
if ($entryText -match 'localhost:8000') {
  throw "Refusing to package $($entry.Name): it still contains localhost:8000."
}
if ($entryText -notmatch [regex]::Escape($env:VITE_API_BASE_URL)) {
  throw "Refusing to package $($entry.Name): live API URL was not embedded."
}

Write-Host "Android web assets prepared with live API: $env:VITE_API_BASE_URL"
