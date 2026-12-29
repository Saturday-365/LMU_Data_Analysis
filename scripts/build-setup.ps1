param(
    [string]$Dist = 'dist',
    [string]$Build = 'build',
    [string]$Compiler,
    [string]$ChineseMessages,
    [switch]$TestInstall
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    if (-not $Compiler) {
        $Compiler = @(
            "$env:USERPROFILE\AppData\Local\Programs\Inno Setup 6\ISCC.exe"
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
            (Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe')
        ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $Compiler) { throw 'Install Inno Setup 6 or specify -Compiler.' }
    $destination = (Resolve-Path -LiteralPath $Dist).Path
    $folder = Join-Path $destination 'LMU-Data-Analysis-Qt'
    $icon = (Resolve-Path -LiteralPath (Join-Path $Build 'lmu.ico')).Path
    $exe = Join-Path $folder 'LMU-Data-Analysis-Qt.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Build the directory edition first.' }
    $private = Get-ChildItem -LiteralPath $folder -File -Recurse -Force | Where-Object {
        $_.Name -match '\.(duckdb|wal|sqlite3?|db|csv|log|upload|pdb)$|^(desktop.ini|auto-import.json)$'
    }
    if ($private) { throw 'Private or debugging files found in the application directory.' }
    if ($TestInstall) { $destination = (Resolve-Path -LiteralPath $Build).Path }
    $options = @("/DAppFolder=$folder", "/DAppIcon=$icon", "/DDestination=$destination")
    if ($ChineseMessages) {
        $options += '/DChineseMessages=' + (Resolve-Path -LiteralPath $ChineseMessages).Path
    }
    if ($TestInstall) { $options += '/DTestInstall=1' }
    & $Compiler @options (Join-Path $PSScriptRoot 'desktop.iss')
    if ($LASTEXITCODE -ne 0) { throw 'Installer build failed.' }
}
finally {
    Pop-Location
}
