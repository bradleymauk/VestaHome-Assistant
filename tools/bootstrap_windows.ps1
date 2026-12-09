[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -ne 'X64') {
    throw 'This bootstrap requires 64-bit PowerShell 7 on Windows.'
}
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$toolchain = Get-Content -LiteralPath (Join-Path $repositoryRoot 'toolchain.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($toolchain.schemaVersion -ne 1 -or $toolchain.python -notmatch '^3\.14\.\d+$') {
    throw 'Unsupported toolchain definition.'
}
$archiveUrl = "https://www.python.org/ftp/python/$($toolchain.python)/python-$($toolchain.python)-amd64.zip"
if ($toolchain.windowsPythonArchive.url -cne $archiveUrl -or
    $toolchain.windowsPythonArchive.sha256 -notmatch '^[a-f0-9]{64}$') {
    throw 'Runtime URL/hash does not satisfy the reviewed distribution boundary.'
}
$toolRoot = Join-Path $repositoryRoot 'artifacts/tooling'
$pythonRoot = Join-Path $toolRoot "python-$($toolchain.python)"
$python = Join-Path $pythonRoot 'python.exe'
New-Item -ItemType Directory -Path $toolRoot -Force | Out-Null
if (-not (Test-Path -LiteralPath $python)) {
    if (Test-Path -LiteralPath $pythonRoot) {
        throw 'Partial runtime directory exists; inspect it before choosing a fresh destination.'
    }
    $archive = Join-Path $toolRoot "python-$($toolchain.python)-amd64.zip"
    if (-not (Test-Path -LiteralPath $archive)) {
        Invoke-WebRequest -Uri $archiveUrl -OutFile $archive -TimeoutSec 120
    }
    $actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -cne $toolchain.windowsPythonArchive.sha256) {
        throw 'Runtime archive integrity failed; nothing was extracted or executed.'
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $pythonRoot
}
$actualVersion = & $python -I -S -c 'import platform; print(platform.python_version())'
if ($LASTEXITCODE -ne 0 -or $actualVersion -cne $toolchain.python) {
    throw 'The local runtime is not the pinned CPython release.'
}
& $python -I -m ensurepip
if ($LASTEXITCODE -ne 0) { throw 'Private runtime pip initialization failed.' }
& $python -I -m pip --isolated --disable-pip-version-check --no-cache-dir install --require-hashes --only-binary=:all: --no-deps -r (Join-Path $repositoryRoot 'requirements/requirements-dev.lock')
if ($LASTEXITCODE -ne 0) { throw 'Hash-locked foundation-tool installation failed.' }
Write-Host "Private runtime ready: $python"
Write-Host 'No PATH, registry, system Python, HA installation or device configuration was changed.'
