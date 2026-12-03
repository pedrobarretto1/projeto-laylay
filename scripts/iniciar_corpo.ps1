$ErrorActionPreference = 'Stop'
$raiz = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$ambiente = Join-Path $env:LOCALAPPDATA 'Laylay\python314'
$candidatos = @((Join-Path $raiz '.venv314\Scripts\python.exe'), (Join-Path $ambiente 'Scripts\python.exe'))
$py = Get-Command py.exe -ErrorAction SilentlyContinue
if ($py) {
    $pythonGlobal = & $py.Source -3.14 -c 'import sys; print(sys.executable)' 2>$null
    if ($LASTEXITCODE -eq 0 -and $pythonGlobal) { $candidatos += ($pythonGlobal | Select-Object -Last 1) }
}
$python = $null
foreach ($c in $candidatos) {
    if (Test-Path -LiteralPath $c -PathType Leaf) {
        & $c -c 'import sys, PySide6, serial, psutil, requests, segno; assert sys.version_info[:2] == (3, 14)' 2>$null
        if ($LASTEXITCODE -eq 0) { $python = $c; break }
    }
}
if (-not $python) {
    & (Join-Path $raiz 'empacotamento\iniciar_codigo.ps1') -SomentePreparar -AmbientePython $ambiente
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $python = Join-Path $ambiente 'Scripts\python.exe'
}
Push-Location -LiteralPath $raiz
try {
    & $python -m scripts.iniciar_corpo
    $codigo = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $codigo
