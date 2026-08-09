param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('01', '04', '11', '14')]
    [string]$Unit,

    [ValidateSet('all', '0', '1', '2', '3', '4')]
    [string]$Step = 'all',

    [switch]$Explain,

    [switch]$Reference
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repoRoot '.venv-course\Scripts\python.exe'
if (-not (Test-Path $python)) { throw '未找到课程虚拟环境，请先运行 python -m venv .venv-course' }

$targets = @{
    '01' = 'labs/unit01-llm-api/tests'
    '04' = 'labs/unit04-function-calling/tests'
    '11' = 'labs/unit11-langgraph/tests'
    '14' = 'labs/unit14-rag-eval/tests'
}

$labRoots = @{
    '01' = 'labs/unit01-llm-api'
    '04' = 'labs/unit04-function-calling'
    '11' = 'labs/unit11-langgraph'
    '14' = 'labs/unit14-rag-eval'
}

$maxSteps = @{
    '01' = 3
    '04' = 4
    '11' = 3
    '14' = 3
}

if ($Step -ne 'all' -and [int]$Step -gt $maxSteps[$Unit]) {
    throw "Unit $Unit 只有 Step 0-$($maxSteps[$Unit])"
}

if ($Explain) {
    if ($Step -eq 'all') { throw '使用 -Explain 时请指定 -Step 0、1、2、3 或 4' }
    $hintPath = Join-Path $repoRoot (Join-Path $labRoots[$Unit] 'hints.md')
    $lines = Get-Content -LiteralPath $hintPath -Encoding UTF8
    $heading = "## Step $Step"
    $start = -1
    for ($index = 0; $index -lt $lines.Count; $index++) {
        if ($lines[$index].StartsWith($heading)) { $start = $index; break }
    }
    if ($start -lt 0) { throw "Unit $Unit 没有 Step $Step；请查看 $hintPath" }
    $end = $lines.Count
    for ($index = $start + 1; $index -lt $lines.Count; $index++) {
        if ($lines[$index] -match '^## Step ') { $end = $index; break }
    }
    $lines[$start..($end - 1)]
    exit 0
}

Push-Location $repoRoot
$previousImplementation = $env:LAB_IMPLEMENTATION
try {
    $env:LAB_IMPLEMENTATION = if ($Reference) { 'reference' } else { 'starter' }
    $mode = if ($Reference) { 'reference（教师维护答案）' } else { 'starter（学习者实现）' }
    $scope = if ($Step -eq 'all') { '全部步骤' } else { "Step $Step" }
    Write-Host "检查 Unit $Unit / $scope / $mode" -ForegroundColor Cyan
    $pytestArgs = @('-m', 'pytest', $targets[$Unit], '-q', '--tb=short')
    if ($Step -ne 'all') { $pytestArgs += @('-k', "step$Step") }
    & $python @pytestArgs
    $exitCode = $LASTEXITCODE
} finally {
    if ($null -eq $previousImplementation) {
        Remove-Item Env:LAB_IMPLEMENTATION -ErrorAction SilentlyContinue
    } else {
        $env:LAB_IMPLEMENTATION = $previousImplementation
    }
    Pop-Location
}
exit $exitCode
