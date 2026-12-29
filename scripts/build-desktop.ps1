param(
    [string]$Python,
    [string]$Dist = 'dist',
    [string]$Build = 'build',
    [switch]$OneFile
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $Python) {
    $Python = Join-Path $projectRoot '.venv/Scripts/python.exe'
}
$Python = (Resolve-Path -LiteralPath $Python).Path

Push-Location -LiteralPath $projectRoot
try {
    $buildDir = New-Item -ItemType Directory -Path $Build -Force
    $distDir = New-Item -ItemType Directory -Path $Dist -Force
    $name = 'LMU-Data-Analysis-Qt'
    $icon = Join-Path $buildDir.FullName 'lmu.ico'
    & $Python -B 'scripts/desktop_icon.py' $icon
    if ($LASTEXITCODE -ne 0) { throw 'Failed to compile the application icon' }
    $formatArgs = @('--onedir')
    if ($OneFile) {
        $name = 'LMU-Data-Analysis-Qt-Portable-x64'
        $notices = Join-Path $buildDir.FullName 'licenses'
        & $Python -B 'scripts/desktop_licenses.py' $notices
        if ($LASTEXITCODE -ne 0) { throw 'Failed to collect licenses' }
        $formatArgs = @('--onefile', '--add-data', "$notices;licenses", '--add-data', "$projectRoot/LICENSE;.",
            '--add-data', "$projectRoot/docs/third-party-notices.md;.", '--add-data', "$projectRoot/docs/desktop-qt.md;.")
    }
    & $Python -B -m PyInstaller --noconfirm @formatArgs --windowed `
        --name $name --paths 'src' --icon $icon `
        --add-data "$projectRoot/src/lmu_data_analysis/desktop/assets/lmu.svg;lmu_data_analysis/desktop/assets" `
        --exclude-module webview --exclude-module fastapi --exclude-module uvicorn `
        --specpath $buildDir.FullName --workpath $buildDir.FullName --distpath $distDir.FullName `
        'scripts/desktop_app.py'
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    if ($OneFile) { return }
    $releaseDir = Join-Path $distDir.FullName $name
    Copy-Item -LiteralPath 'docs/desktop-qt.md' -Destination (Join-Path $releaseDir 'README.md')
    Copy-Item -LiteralPath 'LICENSE' -Destination $releaseDir
    Copy-Item -LiteralPath 'docs/third-party-notices.md' -Destination (Join-Path $releaseDir 'THIRD_PARTY_NOTICES.md')
    $licenses = Join-Path $releaseDir 'licenses'
    & $Python -B 'scripts/desktop_licenses.py' $licenses
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
finally {
    Pop-Location
}
