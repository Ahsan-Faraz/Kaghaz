# Sets up and starts Kaghaz on Windows. Run start.cmd. Safe to run again.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$model = 'qwen3:8b'

function Stop-WithMessage([string]$Message) {
    Write-Host "`n$Message" -ForegroundColor Red
    exit 1
}

function Invoke-Step([string]$Name, [scriptblock]$Command) {
    Write-Host "`n$Name" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage "This step failed: $Name. Fix the problem shown above, then run start.cmd again." }
}

function New-Secret([int]$Bytes = 32) {
    $buffer = New-Object byte[] $Bytes
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    $generator.GetBytes($buffer)
    $generator.Dispose()
    return , $buffer
}

function New-HexSecret { return [BitConverter]::ToString((New-Secret)).Replace('-', '').ToLower() }

# Every password in .env.example gets its own random value. An existing .env is never touched.
function New-EnvFile {
    $ErrorActionPreference = 'Stop'
    $values = @{}
    foreach ($name in 'POSTGRES_PASSWORD', 'KAGHAZ_OWNER_DB_PASSWORD', 'KAGHAZ_APP_DB_PASSWORD', 'KAGHAZ_INGEST_DB_PASSWORD', 'REDIS_PASSWORD', 'KAGHAZ_JWT_SECRET') {
        $values[$name] = New-HexSecret
    }
    # Fernet keys are URL-safe base64.
    $values['KAGHAZ_PII_ENCRYPTION_KEYS'] = [Convert]::ToBase64String((New-Secret)).Replace('+', '-').Replace('/', '_')
    foreach ($name in $values.Keys) {
        if ($values[$name].Length -lt 40) { Stop-WithMessage "Could not create a random value for $name." }
    }
    $lines = foreach ($line in [IO.File]::ReadAllLines("$PSScriptRoot\.env.example")) {
        $name = $line.Split('=')[0]
        if ($values.ContainsKey($name)) { "$name=$($values[$name])" }
        else {
            $line.Replace('kaghaz_app:change-me@', "kaghaz_app:$($values['KAGHAZ_APP_DB_PASSWORD'])@").
                Replace('kaghaz_ingest:change-me@', "kaghaz_ingest:$($values['KAGHAZ_INGEST_DB_PASSWORD'])@").
                Replace('redis://:change-me@', "redis://:$($values['REDIS_PASSWORD'])@")
        }
    }
    [IO.File]::WriteAllText("$PSScriptRoot\.env", ($lines -join "`n") + "`n")  # UTF-8 without BOM
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Stop-WithMessage 'Docker is missing. Install Docker Desktop from https://www.docker.com, start it, then run start.cmd again.' }
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Stop-WithMessage 'Ollama is missing. Install it from https://ollama.com, then open a new window and run start.cmd again.' }
$ErrorActionPreference = 'Continue'  # these programs write progress to stderr
docker info *> $null
if ($LASTEXITCODE -ne 0) { Stop-WithMessage "Docker isn't running. Open Docker Desktop, wait until it's ready, then run start.cmd again." }
ollama list *> $null
if ($LASTEXITCODE -ne 0) { Stop-WithMessage "Ollama isn't running. Open Ollama, then run start.cmd again." }

if (-not (Test-Path .env)) {
    New-EnvFile
    Write-Host 'Wrote .env with new random passwords.'
}
Invoke-Step '1 of 4  Getting the language model (5.2 GB the first time)' {
    ollama show $model *> $null
    if ($LASTEXITCODE -eq 0) { Write-Host 'Already here.' } else { ollama pull $model }
}
Invoke-Step '2 of 4  Building the app (several minutes the first time)' { docker compose build api web }
Invoke-Step '3 of 4  Loading the law and the search models (about 5 GB the first time)' { docker compose run --rm setup }
Invoke-Step '4 of 4  Starting' { docker compose up -d --wait --wait-timeout 600 db redis api web }
Write-Host "`nKaghaz is ready: http://localhost:3000" -ForegroundColor Green
Write-Host 'To stop it: docker compose stop. To start it again: docker compose up -d'
