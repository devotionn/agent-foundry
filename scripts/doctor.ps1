param(
    [switch]$Strict
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$errors = [System.Collections.Generic.List[string]]::new()
$warnings = [System.Collections.Generic.List[string]]::new()

function Report([string]$level, [string]$message) {
    $color = if ($level -eq 'OK') { 'Green' } elseif ($level -eq 'WARN') { 'Yellow' } else { 'Red' }
    Write-Host ("[{0}] {1}" -f $level, $message) -ForegroundColor $color
}

Report 'OK' "仓库：$repoRoot"

$pythonCandidates = @(
    (Join-Path $repoRoot '.venv-course\Scripts\python.exe'),
    (Join-Path $repoRoot '.venv\Scripts\python.exe')
)
$python = $pythonCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $python) {
    $errors.Add('未找到 .venv-course 或 .venv。运行：python -m venv .venv-course')
} else {
    $version = & $python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"
    Report 'OK' "Python $version ($python)"
    $majorMinor = & $python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($majorMinor -notin @('3.11', '3.12')) {
        $warnings.Add("课程验证目标是 Python 3.11/3.12，当前为 $majorMinor")
    }

    $required = @('dotenv', 'openai', 'fastapi', 'pytest')
    foreach ($module in $required) {
        & $python -c "import $module" 2>$null
        if ($LASTEXITCODE -ne 0) { $errors.Add("缺少 Python 模块：$module") }
    }

    $pipCheck = & $python -m pip check 2>&1
    if ($LASTEXITCODE -ne 0) {
        $warnings.Add('当前环境存在依赖冲突。课程与 workspace 应使用不同虚拟环境。')
        $pipCheck | Select-Object -First 6 | ForEach-Object { Report 'WARN' $_ }
    } else {
        Report 'OK' 'pip check 未发现依赖冲突'
    }
}

$envFile = Join-Path $repoRoot '.env'
if (Test-Path $envFile) {
    Report 'OK' '.env 存在（doctor 不读取或显示密钥）'
} else {
    $warnings.Add('未找到 .env；离线实验可继续，真实 API Track 需要从 .env.example 创建')
}

$encoding = [Console]::OutputEncoding.WebName
if ($encoding -ne 'utf-8') {
    $warnings.Add("终端输出编码为 $encoding；中文异常时执行 [Console]::OutputEncoding=[Text.UTF8Encoding]::new()")
} else {
    Report 'OK' '终端输出编码为 UTF-8'
}

foreach ($message in $warnings) { Report 'WARN' $message }
foreach ($message in $errors) { Report 'ERROR' $message }

if ($errors.Count -gt 0 -or ($Strict -and $warnings.Count -gt 0)) { exit 1 }
Report 'OK' '基础环境诊断完成'
