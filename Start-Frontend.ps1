$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot 'Frontend')
if (-not (Test-Path 'node_modules\vite')) { throw 'Run npm ci in Frontend first.' }
$env:VITE_API_BASE_URL='http://127.0.0.1:8002/api'
& npm.cmd run dev -- --host localhost --port 5173 --strictPort
if ($LASTEXITCODE -ne 0) { throw 'Frontend launch failed' }
