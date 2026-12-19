param(
    [switch]$DownloadModels
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "=== Configurando ambiente: Energia Solar Enel CE (Windows) ===" -ForegroundColor Cyan

$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if ($uvCmd) {
    Write-Host "[1/3] Instalando dependencias com uv..." -ForegroundColor Green
    & uv sync --extra dev
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "[1/3] uv nao encontrado; usando Python + venv + pip..." -ForegroundColor Yellow

    $pythonExe = $null
    $pythonArgs = @()

    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        foreach ($ver in @("-3.12", "-3.11", "-3.13")) {
            & py $ver -c "import sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) {
                $pythonExe = "py"
                $pythonArgs = @($ver)
                break
            }
        }
    }

    if (-not $pythonExe) {
        $pyCmd = Get-Command python -ErrorAction SilentlyContinue
        if ($pyCmd) {
            & python -c "import sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) {
                $pythonExe = "python"
                $pythonArgs = @()
            }
        }
    }

    if (-not $pythonExe) {
        Write-Host "ERRO: Python 3.11, 3.12 ou 3.13 nao encontrado." -ForegroundColor Red
        Write-Host "Instale Python 3.12 em https://www.python.org/downloads/ (marque 'Add python.exe to PATH') ou instale uv em https://docs.astral.sh/uv/."
        exit 1
    }

    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        & $pythonExe @pythonArgs -m venv .venv
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    & .\.venv\Scripts\python.exe -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "[2/3] Criando pastas de dados e validando bibliotecas..." -ForegroundColor Green
$doctorArgs = @("-m", "enel_ce_solar.doctor")
if ($DownloadModels) {
    $doctorArgs += "--download-models"
}
& .\.venv\Scripts\python.exe @doctorArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/3] Concluido! Para iniciar o painel web, execute:" -ForegroundColor Cyan
Write-Host "      iniciar.bat"
