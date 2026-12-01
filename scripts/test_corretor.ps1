# Testa o scripts\corretor.ps1 sem instalar nada e sem conectar a nenhum servidor.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\corretor.ps1"
function Assert($Condicao, $Mensagem) { if (-not $Condicao) { throw "FALHOU: $Mensagem" } }

$pasta = Join-Path ([IO.Path]::GetTempPath()) ('corretor teste ' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $pasta, "$pasta\backend", "$pasta\scripts", "$pasta\frontend\node_modules\x" | Out-Null
'segredo' | Set-Content "$pasta\backend\.env"
'x' | Set-Content "$pasta\backend\.env.example"
'x' | Set-Content "$pasta\frontend\.env"
'x' | Set-Content "$pasta\frontend\node_modules\x\a.js"
'x' | Set-Content "$pasta\instalar-tcc.sh"
$script:Raiz = $pasta
$script:ArquivoConf = Join-Path $pasta 'servidor.conf'

try {
    # validação
    foreach ($ruim in 'a b', 'a;rm', '-oProxyCommand=x', '$(x)', '', 'a"b') {
        Assert (-not (Test-Campo 'SERVIDOR' $ruim)) "SERVIDOR aceitou: $ruim"
        Assert (-not (Test-Campo 'USUARIO' $ruim)) "USUARIO aceitou: $ruim"
        Assert (-not (Test-Campo 'PASTA' $ruim)) "PASTA aceitou: $ruim"
    }
    Assert (Test-Campo 'SERVIDOR' '10.0.0.5') 'IP recusado'
    Assert (-not (Test-Campo 'PORTA_SSH' '70000')) 'porta 70000 aceita'

    # perguntas: Enter usa o padrão; valor inválido repete a pergunta
    $script:Respostas = [Collections.Queue]@('', 'servidor.teste', 'com espaco', 'professor', '', '')
    function Read-Host { param($Prompt) return $script:Respostas.Dequeue() }
    $conf = Get-Conf
    Assert ($conf.USUARIO -eq 'professor' -and $conf.PORTA_SSH -eq '22' -and $conf.SERVIDOR -eq 'servidor.teste') 'perguntas'
    Assert ($script:Respostas.Count -eq 0) 'sobraram respostas'
    Assert ((Get-Conf).DOMINIO -eq 'cti.colegios.fve.edu.br') 'servidor.conf não foi reaproveitado'

    # dublês
    $script:Chamadas = @(); $script:Aberto = @(); $script:NoAr = $true; $script:Saida = 0
    function Initialize-Ssh { }
    function Initialize-MobaXterm { return 'C:\Moba Teste\MobaXterm.exe' }
    function Find-Ssh { param($Nome = 'ssh.exe') return $Nome }
    function Test-Internet { return $true }
    function Find-Sistema { if ($script:NoAr) { return 'https://teste/corretor/' } }
    function Start-Process { param($FilePath, $ArgumentList) $script:Aberto += "$FilePath $ArgumentList" }
    function Invoke-Nativo { param($Programa, $Argumentos)
        $script:Chamadas += "$Programa $($Argumentos -join ' ')"
        if ($Programa -eq 'scp.exe') {
            $script:Lista = & "$env:SystemRoot\System32\tar.exe" -tzf ($Argumentos | Where-Object { $_ -match 'corretor-.*tar\.gz' } | Select-Object -First 1).Trim('"')
        }
        if ($Programa -eq 'ssh.exe' -and $script:Saida -eq 0) { $script:NoAr = $true }
        return $script:Saida }

    Start-Sistema
    Assert ($script:Chamadas.Count -eq 0 -and $script:Aberto.Count -eq 1) 'no ar: deve só abrir o navegador'

    $script:NoAr = $false; $script:Aberto = @()
    Start-Sistema
    Assert ($script:Chamadas.Count -eq 1 -and $script:Chamadas[0] -match 'professor@servidor\.teste "corretor iniciar"') 'desligado: deve ligar'
    Assert ($script:Aberto.Count -eq 1) 'desligado: deve abrir o navegador'

    $script:NoAr = $false; $script:Saida = 127; $erro = ''
    try { Start-Sistema } catch { $erro = $_.Exception.Message }
    Assert ($erro -match 'INICIAR_PM2') 'não instalado: deve orientar'

    $script:Saida = 0; $script:Chamadas = @()
    Install-Sistema
    Assert ($script:Chamadas.Count -eq 2 -and $script:Chamadas[1] -match 'instalar-tcc\.sh --dominio cti\.colegios') 'instalação'
    $lista = $script:Lista -join "`n"
    Assert ($lista -match 'instalar-tcc\.sh' -and $lista -match 'backend/\.env\.example' -and $lista -match 'frontend/\.env') "faltam arquivos: $lista"
    Assert ($lista -notmatch 'backend/\.env(\n|$)' -and $lista -notmatch 'node_modules|servidor\.conf') "pacote com arquivo proibido: $lista"
    Assert (-not (Get-ChildItem ([IO.Path]::GetTempPath()) -Filter 'corretor-*.tar.gz')) 'pacote temporário não foi apagado'

    $script:Aberto = @()
    Open-MobaXterm
    Assert ($script:Aberto[0] -match '-newtab "ssh -p 22 professor@servidor\.teste"') 'MobaXterm'
    Write-Host 'PASS: scripts do Windows'
} finally {
    Remove-Item -LiteralPath $pasta -Recurse -Force
}
