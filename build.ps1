# Arma el programa en ..\Programa. Necesita Python 3.12 de 64 bits.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# los temporales de la compilacion, en esta carpeta y no en el disco de Windows
$temporal = Join-Path $PSScriptRoot 'build\temporal'; New-Item -ItemType Directory -Force $temporal | Out-Null
$env:TEMP = $temporal; $env:TMP = $temporal; $env:PIP_CACHE_DIR = "$temporal\pip"; $env:PYINSTALLER_CONFIG_DIR = "$temporal\pyinstaller"
if (Get-Process 'GHWoR UE Animation Studio' -ErrorAction SilentlyContinue) { throw 'Cerra el Studio antes de compilar.' }
python -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE) { throw 'Error instalando dependencias' }
if (-not (Test-Path animation_studio/vendor/qbc/qbc.exe)) {
    # solo si falta: hace falta la consola de desarrollador x64 de Visual Studio (C++)
    New-Item -ItemType Directory -Force animation_studio/vendor/qbc | Out-Null
    Push-Location tools/qbc
    cl /nologo /O2 /EHsc /std:c++20 /utf-8 /MT qbc.cpp qb_script.cpp /Fe:../../animation_studio/vendor/qbc/qbc.exe
    $malo = $LASTEXITCODE; Remove-Item *.obj -ErrorAction SilentlyContinue; Pop-Location
    if ($malo) { throw 'Error compilando QBC' }
}
if (-not (Test-Path animation_studio/vendor/ffmpeg/ffmpeg.exe)) {
    # GitHub no acepta archivos de mas de 100 MB: en una copia recien bajada hay que ponerlo
    $f = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if (-not $f) { throw 'Falta animation_studio\vendor\ffmpeg\ffmpeg.exe (version completa y estatica de Windows).' }
    Copy-Item -LiteralPath $f.Source -Destination animation_studio/vendor/ffmpeg/ffmpeg.exe
}
Set-Location animation_studio
python -m PyInstaller --noconfirm --distpath ../.. --workpath ../build 'GHWoR UE Animation Studio.spec'
if ($LASTEXITCODE) { throw 'Error compilando el Studio' }
Set-Location ..
Remove-Item -Recurse -Force build
if (-not (Test-Path ../Programa/_internal/vendor/ffmpeg/ffmpeg.exe)) { throw 'El programa quedo sin FFmpeg' }
Write-Host 'Listo: Programa\GHWoR UE Animation Studio.exe'
