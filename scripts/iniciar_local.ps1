# Apenas seleciona o Python; toda a execucao local fica no supervisor Python.
$ErrorActionPreference = 'Stop'
$candidatos = @(
    @{ Nome = 'py.exe'; Prefixo = @('-3.12') },
    @{ Nome = 'python.exe'; Prefixo = @() },
    @{ Nome = 'py.exe'; Prefixo = @('-3.13') }
)
foreach ($candidato in $candidatos) {
    $comando = Get-Command $candidato.Nome -ErrorAction SilentlyContinue
    if (-not $comando) { continue }
    $prefixo = $candidato.Prefixo
    try {
        $versao = & $comando.Source @prefixo -c 'import sys; print(str(sys.version_info.major)+chr(46)+str(sys.version_info.minor))' 2>$null
    } catch { continue }
    if ($LASTEXITCODE -eq 0 -and $versao -in @('3.12', '3.13')) {
        & $comando.Source @prefixo "$PSScriptRoot\iniciar_local.py" @args
        exit $LASTEXITCODE
    }
}
Write-Host 'ERRO: instale Python 3.12 (preferencial) ou 3.13 com pip e venv e adicione ao PATH.' -ForegroundColor Red
exit 1
