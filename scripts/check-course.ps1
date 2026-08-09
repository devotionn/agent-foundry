param(
    [ValidateSet('phase1', 'phase2', 'phase3', 'all')]
    [string]$Phase = 'all'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repoRoot '.venv-course\Scripts\python.exe'
if (-not (Test-Path $python)) { throw '未找到课程虚拟环境，请先运行 python -m venv .venv-course' }

$targets = if ($Phase -eq 'all') { @('tests/phase1', 'tests/phase2', 'tests/phase3') } else { @("tests/$Phase") }
Push-Location $repoRoot
try {
    & $python -m pytest @targets -q
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
