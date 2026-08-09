param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('01', '04', '11', '14')]
    [string]$Unit
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonCandidates = @(
    (Join-Path $repoRoot '.venv-course\Scripts\python.exe'),
    (Join-Path $repoRoot '.venv\Scripts\python.exe')
)
$python = $pythonCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $python) { throw '未找到课程虚拟环境，请先运行 python -m venv .venv-course' }

$targets = @{
    '01' = 'labs/unit01-llm-api/tests'
    '04' = 'labs/unit04-function-calling/tests'
    '11' = 'labs/unit11-langgraph/tests'
    '14' = 'labs/unit14-rag-eval/tests'
}

Push-Location $repoRoot
try {
    Write-Host "检查 Unit $Unit：$($targets[$Unit])" -ForegroundColor Cyan
    & $python -m pytest $targets[$Unit] -q
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
