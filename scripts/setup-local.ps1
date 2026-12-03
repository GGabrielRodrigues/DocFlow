<#
.SYNOPSIS
    Setup local em um comando para o monorepo DocFlow (Windows PowerShell).
.DESCRIPTION
    Verifica pré-requisitos, gera .env e apps/web/.env a partir dos templates,
    sobe os serviços de apoio via docker-compose.dev.yml, aguarda os healthchecks,
    instala dependências do frontend (apps/web) e backend (apps/server) e executa
    migrações Alembic usando as variáveis do .env raiz.
.EXAMPLE
    .\scripts\setup-local.ps1
.EXAMPLE
    .\scripts\setup-local.ps1 -SkipDocker
#>

[CmdletBinding()]
param(
    [switch]$SkipDocker,
    [switch]$SkipWeb,
    [switch]$SkipServer
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RootDir

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Assert-Command {
    param(
        [string]$Name,
        [string]$Hint
    )
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Ferramenta obrigatória não encontrada no PATH: '$Name' ($Hint)."
    }
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command,
        [Parameter(Mandatory = $true)]
        [string]$Description
    )
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao executar '$Description' (exit code $LASTEXITCODE)."
    }
}

function Import-DotEnv {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return }
    foreach ($line in Get-Content $Path) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed) -or $trimmed.StartsWith("#")) { continue }
        $idx = $trimmed.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $trimmed.Substring(0, $idx).Trim()
        $val = $trimmed.Substring($idx + 1).Trim().Trim('"').Trim("'")
        [System.Environment]::SetEnvironmentVariable($key, $val, "Process")
    }
}

Write-Step "[1/5] Verificando pré-requisitos"
if (-not $SkipDocker) {
    Assert-Command -Name "docker" -Hint "instale o Docker Desktop com Compose v2"
    Invoke-Checked -Command { docker compose version | Out-Null } -Description "docker compose version"
}

if (-not $SkipWeb) {
    Assert-Command -Name "node" -Hint "instale Node.js >= 20 (recomendado 22 LTS)"
    if (-not (Get-Command "pnpm" -ErrorAction SilentlyContinue) -and -not (Get-Command "npm" -ErrorAction SilentlyContinue)) {
        throw "Instale pnpm ou npm para gerenciar dependências de apps/web."
    }
}

if (-not $SkipServer) {
    Assert-Command -Name "poetry" -Hint "instale Poetry (pipx install poetry) com Python 3.12+"
    if (-not (Get-Command "ffprobe" -ErrorAction SilentlyContinue) -or -not (Get-Command "ffmpeg" -ErrorAction SilentlyContinue)) {
        Write-Warning "ffmpeg/ffprobe não encontrado no PATH. Validação de mídia (fila io), transcrição (fila ai) e compressão (fila cpu) exigem FFmpeg."
    }
    if (-not (Get-Command "soffice" -ErrorAction SilentlyContinue)) {
        Write-Warning "LibreOffice (soffice) não encontrado no PATH. Exportação de documentos em PDF na fila cpu exige LibreOffice."
    }
}

Write-Step "[2/5] Configurando arquivos .env locais"
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Criado .env a partir de .env.example."
} else {
    Write-Host "Mantido .env existente."
}

if (-not (Test-Path "apps/web/.env") -and (Test-Path "apps/web/.env.example")) {
    Copy-Item "apps/web/.env.example" "apps/web/.env"
    Write-Host "Criado apps/web/.env a partir de apps/web/.env.example."
} else {
    Write-Host "Mantido apps/web/.env existente."
}

if (-not $SkipDocker) {
    Write-Step "[3/5] Subindo serviços de apoio (PostgreSQL, Redis, Silo S3 e Mailpit)"
    Invoke-Checked -Command { docker compose -f docker-compose.dev.yml --env-file .env up -d } -Description "docker compose up"
    Write-Host "Aguardando healthchecks de PostgreSQL, Redis e Silo..."
    foreach ($svc in @("docflow-dev-postgres", "docflow-dev-redis", "docflow-dev-silo")) {
        $healthy = $false
        for ($i = 0; $i -lt 30; $i++) {
            $status = docker inspect --format "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" $svc 2>$null
            if ($status -eq "healthy") {
                Write-Host "  [OK] $svc saudável." -ForegroundColor Green
                $healthy = $true
                break
            }
            Start-Sleep -Seconds 2
        }
        if (-not $healthy) {
            Write-Warning "O contêiner $svc não reportou status 'healthy' dentro do tempo limite. Verifique com 'docker compose -f docker-compose.dev.yml logs $svc'."
        }
    }
} else {
    Write-Step "[3/5] Serviços Docker ignorados (-SkipDocker)"
}

if (-not $SkipWeb) {
    Write-Step "[4/5] Instalando dependências do frontend (apps/web)"
    if (Get-Command "pnpm" -ErrorAction SilentlyContinue) {
        Invoke-Checked -Command { pnpm --dir apps/web install } -Description "pnpm install (apps/web)"
    } else {
        Invoke-Checked -Command { npm --prefix apps/web install } -Description "npm install (apps/web)"
    }
} else {
    Write-Step "[4/5] Frontend ignorado (-SkipWeb)"
}

if (-not $SkipServer) {
    Write-Step "[5/5] Instalando dependências do backend (apps/server) e aplicando migrações Alembic"
    Invoke-Checked -Command { poetry --directory apps/server install --no-interaction } -Description "poetry install (apps/server)"
    if (-not $SkipDocker) {
        Import-DotEnv -Path (Join-Path $RootDir ".env")
    }
    Invoke-Checked -Command { poetry --directory apps/server run alembic upgrade head } -Description "alembic upgrade head"
} else {
    Write-Step "[5/5] Backend ignorado (-SkipServer)"
}

Write-Host ""
Write-Host "=============================================================================" -ForegroundColor Green
Write-Host " Setup local do DocFlow concluído com sucesso!" -ForegroundColor Green
Write-Host "=============================================================================" -ForegroundColor Green
Write-Host " Serviços de apoio (docker-compose.dev.yml):"
Write-Host "   - PostgreSQL : localhost:5432 (db: docflow_dev | user: docflow)"
Write-Host "   - Redis      : localhost:6379"
Write-Host "   - Silo S3 API: http://localhost:9000"
Write-Host "   - Silo UI    : http://localhost:9001"
Write-Host "   - Mailpit UI : http://localhost:8025 (SMTP: localhost:1025)"
Write-Host ""
Write-Host " Próximos passos (abra terminais separados):"
Write-Host "   1) API      : `$env:DOCFLOW_DEBUG='true'; poetry --directory apps/server run docflow-api"
Write-Host "   2) Frontend : npm --prefix apps/web run dev"
Write-Host "   3) Worker   : poetry --directory apps/server run celery -A docflow.worker worker -Q io,cpu,ai --pool=solo --loglevel=info"
Write-Host "=============================================================================" -ForegroundColor Green
