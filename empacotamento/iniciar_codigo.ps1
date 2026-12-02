param(
    [switch]$Preparar,
    [switch]$SomentePreparar,
    [switch]$Corpo,
    [switch]$Explorar,
    [string]$AmbientePython = (Join-Path $env:LOCALAPPDATA 'Laylay\python314')
)

$ErrorActionPreference = 'Stop'
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Python = Join-Path $AmbientePython 'Scripts\python.exe'

if ($Preparar -or $SomentePreparar) {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        $Launcher = Get-Command py.exe -ErrorAction SilentlyContinue
        if (-not $Launcher) { throw 'Instale Python 3.14 para Windows com o inicializador py.exe.' }
        & $Launcher.Source -3.14 -m venv $AmbientePython
        if ($LASTEXITCODE -ne 0) { throw 'Não consegui criar o ambiente Python 3.14.' }
    }
    & $Python -m pip install -r (Join-Path $Raiz 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar as dependências da Laylay.' }
    $Configuracao = Join-Path $Raiz 'configuracao.env'
    if (-not (Test-Path -LiteralPath $Configuracao)) {
        [IO.File]::Copy((Join-Path $Raiz 'configuracao.codigo.example.env'), $Configuracao)
    }

}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Ambiente Python ausente. Execute este script com -Preparar.'
}

if ($Explorar -and -not $Corpo) { throw 'Use -Corpo junto de -Explorar para autorizar o passeio.' }
if ($Corpo) {
    $argsCorpo = @()
    if ($Explorar) { $argsCorpo += '--explorar' }
    & $Python (Join-Path $Raiz 'scripts\preparar_perfil_corpo.py') @argsCorpo
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar o perfil corporal.' }
    if (-not $SomentePreparar -and -not (Test-Path -LiteralPath (Join-Path $Raiz 'memoria\corpo_wifi.json'))) {
        throw 'Pareie o ESP32 por USB com o configurador antes de iniciar pelo Wi-Fi. Consulte firmware/rosto_laylay/distribuicao/LEIA-ME.md.'
    }
}
if ($SomentePreparar) { return }

Push-Location -LiteralPath $Raiz
try {
    & $Python (Join-Path $Raiz 'laylay.py')
    $Codigo = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $Codigo
