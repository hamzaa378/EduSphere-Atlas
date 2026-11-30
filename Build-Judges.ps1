param([switch]$TeachingLibraries,[switch]$DataScience)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install the project Python environment first.' }
$context=Join-Path $PSScriptRoot 'Backend\quiz\judge'
$base='edusphere-quiz-judge:atlas-preview3'
$reports=Join-Path $env:USERPROFILE ('Downloads\Atlas_Preview3_Judge_' + (Get-Date -Format yyyyMMdd_HHmmss))
New-Item -ItemType Directory -Path $reports | Out-Null
function Build-And-Test([string]$Image,[string]$Profile,[string]$File) {
    $argsList=@('build','--tag',$Image,'--file',(Join-Path $context $File))
    if ($Profile -ne 'standard') { $argsList+=@('--build-arg',"ATLAS_JUDGE_BASE=$base") }
    $argsList+=@($context)
    & docker @argsList
    if ($LASTEXITCODE -ne 0) { throw "$Profile build failed. Previous image remains unchanged." }
    & $python scripts/test_judge_native.py --image $Image --profile $Profile --report (Join-Path $reports "$Profile.json")
    if ($LASTEXITCODE -ne 0) { throw "$Profile native acceptance failed. Do not activate the new image." }
}
Build-And-Test $base 'standard' 'Dockerfile'
if ($TeachingLibraries) { Build-And-Test 'edusphere-quiz-judge:atlas-preview3-libs' 'teaching-libraries' 'Dockerfile.libraries' }
if ($DataScience) { Build-And-Test 'edusphere-quiz-judge:atlas-preview3-ds' 'data-science' 'Dockerfile.datascience' }
Write-Host "PASS: Selected judge images. Evidence: $reports" -ForegroundColor Green
Write-Host 'Update private .env image tags only after successful checks. Older images are not removed.'
