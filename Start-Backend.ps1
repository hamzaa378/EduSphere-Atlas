# Local development only; no database DDL.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'Backend')
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create the root .venv and install Backend/requirements.txt first.' }
if (-not (Test-Path -LiteralPath '.env')) { throw 'Configure Backend/.env first.' }
foreach ($flag in @('EDU41_REGISTRATION_ENABLED','EDU45_ACADEMIC_ENABLED','EDU47_HOLDS_ENABLED','EDU67_PERSISTENCE_ENABLED','EDU69_INSTITUTIONAL_ENABLED','EDU73_GRADE_GOVERNANCE_ENABLED','EDU75_FINAL_WORKFLOWS_ENABLED')) { [Environment]::SetEnvironmentVariable($flag,'1','Process') }
$env:EDU65_TRANSFER_WRITES_ENABLED='0'
& $python manage.py check
if ($LASTEXITCODE -ne 0) { throw 'Django check failed' }
& $python scripts\phase50_app_preflight.py --stage 34
if ($LASTEXITCODE -ne 0) { throw 'Application account / schema check failed' }
& $python manage.py runserver 127.0.0.1:8002 --noreload
if ($LASTEXITCODE -ne 0) { throw 'Backend launch failed' }
