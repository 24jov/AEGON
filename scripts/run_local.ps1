param(
    [int]$Port = 8080,
    [switch]$NoReload
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPython) { $venvPython } else { "python" }

$env:PYTHONPATH = Join-Path $root "src"
$arguments = @("-m", "uvicorn", "aegon.main:app", "--host", "127.0.0.1", "--port", "$Port")
if (-not $NoReload) {
    $arguments += "--reload"
}

Write-Host "AEGON -> http://127.0.0.1:$Port/app"
& $python @arguments
