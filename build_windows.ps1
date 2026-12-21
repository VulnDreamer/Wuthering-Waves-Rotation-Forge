$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv' }
    }
    & $python -m pip install --disable-pip-version-check --only-binary=:all: -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Build dependencies unavailable' }
    & $python -X utf8 -m unittest -q
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
    & $python -m PyInstaller --noconfirm --noupx --onefile --windowed --name RotationForge --specpath build --icon "$PSScriptRoot\forge.ico" --version-file "$PSScriptRoot\version_info.txt" --add-data "$PSScriptRoot\profiles:profiles" --add-data "$PSScriptRoot\forge.ico:." desktop.py
    if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
    $exe = Join-Path $PSScriptRoot 'dist\RotationForge.exe'
    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'dist\RotationForge.exe.sha256'), "$hash  RotationForge.exe" + [Environment]::NewLine, [Text.Encoding]::ASCII)
    Write-Output "$hash  $exe"
} finally {
    Pop-Location
}
