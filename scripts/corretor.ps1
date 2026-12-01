param(
    [ValidateSet('Iniciar', 'Instalar', 'MobaXterm', 'Configurar')][string]$Acao = 'Iniciar',
    [switch]$Reinstalar
)

$ErrorActionPreference = 'Stop'
$script:Raiz = Split-Path -Parent $PSScriptRoot
$script:ArquivoConf = Join-Path $script:Raiz 'servidor.conf'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Write-Passo($Texto) { Write-Host "`n>> $Texto" -ForegroundColor Cyan }
function Write-Ok($Texto) { Write-Host "[OK] $Texto" -ForegroundColor Green }
function Write-Aviso($Texto) { Write-Host "[AVISO] $Texto" -ForegroundColor Yellow }

# ---------------------------------------------------------------- configuração

function Test-Campo([string]$Nome, [string]$Valor) {
    # Os valores vão para a linha de comando do ssh: só caracteres seguros.
    switch ($Nome) {
        'SERVIDOR'  { return $Valor -match '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$' }
        'DOMINIO'   { return $Valor -match '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$' }
        'USUARIO'   { return $Valor -match '^[A-Za-z0-9_][A-Za-z0-9._-]*$' }
        'PORTA_SSH' { return ($Valor -match '^\d{1,5}$') -and ([int]$Valor -ge 1) -and ([int]$Valor -le 65535) }
        'PASTA'     { return $Valor -match '^[A-Za-z0-9_][A-Za-z0-9_.-]*$' }
    }
    return $false
}

function Read-Conf {
    $conf = @{}
    if (Test-Path -LiteralPath $script:ArquivoConf) {
        foreach ($linha in (Get-Content -LiteralPath $script:ArquivoConf -Encoding UTF8)) {
            if ($linha -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$') { $conf[$Matches[1]] = $Matches[2] }
        }
    }
    return $conf
}

function Get-Conf([switch]$Perguntar) {
    $conf = Read-Conf
    $campos = @(
        @('DOMINIO', 'Endereço do sistema no navegador (sem https://)', 'cti.colegios.fve.edu.br'),
        @('SERVIDOR', 'Endereço do servidor (o mesmo usado no MobaXterm)', 'cti.colegios.fve.edu.br'),
        @('USUARIO', 'Usuário do servidor (o mesmo usado no MobaXterm)', ''),
        @('PORTA_SSH', 'Porta de acesso', '22'),
        @('PASTA', 'Pasta do sistema no servidor', 'corretor')
    )
    $mudou = $false
    foreach ($campo in $campos) {
        $nome, $texto, $padrao = $campo
        $atual = $conf[$nome]
        $valido = $atual -and (Test-Campo $nome $atual)
        if ($valido -and -not $Perguntar) { continue }
        if ($valido) { $padrao = $atual }
        do {
            $dica = if ($padrao) { " [Enter = $padrao]" } else { '' }
            $valor = (Read-Host "$texto$dica").Trim()
            if (-not $valor) { $valor = $padrao }
            $bom = Test-Campo $nome $valor
            if (-not $bom) { Write-Aviso 'Valor inválido. Use somente letras, números, ponto e hífen, sem espaços.' }
        } until ($bom)
        $conf[$nome] = $valor
        $mudou = $true
    }
    if ($mudou) {
        $linhas = @('# Dados de acesso deste computador. A senha nunca é gravada.')
        $linhas += $campos | ForEach-Object { "$($_[0])=$($conf[$_[0]])" }
        Set-Content -LiteralPath $script:ArquivoConf -Value $linhas -Encoding UTF8
        Write-Ok 'Dados gravados em servidor.conf (só serão pedidos esta vez).'
    }
    return $conf
}

# ---------------------------------------------------------------- programas

function Find-Ssh([string]$Nome = 'ssh.exe') {
    $padrao = Join-Path $env:SystemRoot "System32\OpenSSH\$Nome"
    if (Test-Path -LiteralPath $padrao) { return $padrao }
    $comando = Get-Command $Nome -ErrorAction SilentlyContinue
    if ($comando) { return $comando.Source }
}

function Initialize-Ssh {
    if ((Find-Ssh) -and (Find-Ssh 'scp.exe')) { Write-Ok 'Programa de conexão (OpenSSH) pronto.'; return }
    Write-Host 'Instalando o programa de conexão do Windows. Clique em "Sim" na janela que aparecer.'
    $comando = 'Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0'
    try {
        Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "-NoProfile -Command `"$comando`""
    } catch {
        throw 'A instalação do OpenSSH foi cancelada.'
    }
    if (-not (Find-Ssh) -or -not (Find-Ssh 'scp.exe')) {
        throw 'Não foi possível instalar o OpenSSH. Ative em Configurações > Sistema > Recursos opcionais > "Cliente OpenSSH".'
    }
    Write-Ok 'OpenSSH instalado.'
}

function Find-MobaXterm {
    $pastas = @(${env:ProgramFiles(x86)}, $env:ProgramFiles, $env:LOCALAPPDATA) | Where-Object { $_ }
    foreach ($pasta in $pastas) {
        $exe = Join-Path $pasta 'Mobatek\MobaXterm\MobaXterm.exe'
        if (Test-Path -LiteralPath $exe) { return $exe }
    }
    # Versão portátil copiada para a pasta do sistema ou para a Área de Trabalho.
    foreach ($pasta in @($script:Raiz, [Environment]::GetFolderPath('Desktop'))) {
        if (-not $pasta) { continue }
        $exe = Get-ChildItem -Path (Join-Path $pasta 'MobaXterm*.exe') -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($exe) { return $exe.FullName }
    }
}

function Initialize-MobaXterm {
    $exe = Find-MobaXterm
    if ($exe) { Write-Ok 'MobaXterm pronto.'; return $exe }
    if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
        Write-Host 'Instalando o MobaXterm. Clique em "Sim" se o Windows pedir autorização.'
        & winget.exe install --id Mobatek.MobaXterm --exact --source winget --silent `
            --accept-package-agreements --accept-source-agreements | Out-Host
        $exe = Find-MobaXterm
    }
    if ($exe) { Write-Ok 'MobaXterm instalado.'; return $exe }
    Write-Aviso 'O MobaXterm não pôde ser instalado automaticamente. Baixe em https://mobaxterm.mobatek.net/download-home-edition.html'
}

# ---------------------------------------------------------------- servidor

function Get-Codigo([string]$Url) {
    try {
        $pedido = [Net.HttpWebRequest]::Create($Url)
        $pedido.Timeout = 15000
        $pedido.AllowAutoRedirect = $false
        $resposta = $pedido.GetResponse()
        $codigo = [int]$resposta.StatusCode
        $resposta.Close()
        return $codigo
    } catch {
        $erro = $_.Exception
        while ($erro -and -not ($erro -is [Net.WebException])) { $erro = $erro.InnerException }
        if ($erro -and $erro.Response) { return [int]$erro.Response.StatusCode }
        return 0
    }
}

function Find-Sistema($Conf) {
    # Telas respondem 200; a API sem login responde 401 (sinal de que está ligada).
    foreach ($esquema in 'https', 'http') {
        $base = "${esquema}://$($Conf.DOMINIO)/corretor/"
        if ((Get-Codigo $base) -eq 200 -and (Get-Codigo "${base}api/v1/provas/") -eq 401) { return $base }
    }
}

function Invoke-Nativo([string]$Programa, [string[]]$Argumentos) {
    # Sem redirecionar a saída: senha e perguntas do servidor aparecem na janela.
    $processo = Start-Process -FilePath $Programa -ArgumentList $Argumentos -NoNewWindow -Wait -PassThru
    return $processo.ExitCode
}

function Invoke-Servidor($Conf, [string]$Comando) {
    return Invoke-Nativo (Find-Ssh) @('-t', '-o', 'StrictHostKeyChecking=accept-new', '-p', $Conf.PORTA_SSH,
        "$($Conf.USUARIO)@$($Conf.SERVIDOR)", "`"$Comando`"")
}

function Test-Internet($Conf) {
    $cliente = New-Object Net.Sockets.TcpClient
    try {
        $espera = $cliente.BeginConnect($Conf.SERVIDOR, [int]$Conf.PORTA_SSH, $null, $null)
        if (-not $espera.AsyncWaitHandle.WaitOne(10000)) { return $false }
        $cliente.EndConnect($espera)
        return $true
    } catch { return $false } finally { $cliente.Close() }
}

function Assert-Conexao($Conf) {
    if (-not (Test-Internet $Conf)) {
        throw "O servidor $($Conf.SERVIDOR) (porta $($Conf.PORTA_SSH)) não respondeu. Confira a internet, a rede do colégio e os dados em servidor.conf."
    }
}

# ---------------------------------------------------------------- ações

function Start-Sistema {
    Write-Passo 'Conferindo os dados de acesso'
    $conf = Get-Conf
    Write-Passo 'Conferindo os programas deste computador'
    Initialize-Ssh
    $null = Initialize-MobaXterm

    Write-Passo 'Verificando o sistema no servidor'
    $endereco = Find-Sistema $conf
    if (-not $endereco) {
        Write-Aviso 'O sistema não respondeu. Vamos ligá-lo no servidor.'
        Assert-Conexao $conf
        Write-Host "Digite a senha de '$($conf.USUARIO)' quando pedido. Ela NÃO aparece na tela enquanto você digita."
        $codigo = Invoke-Servidor $conf 'corretor iniciar'
        if ($codigo -eq 127) { throw 'O sistema ainda não foi instalado neste servidor. Execute INICIAR_PM2.cmd.' }
        $endereco = Find-Sistema $conf
    }
    if (-not $endereco) {
        throw 'O sistema não pôde ser aberto. Entre em contato com o responsável e informe as mensagens acima.'
    }
    Write-Ok "Sistema no ar: $endereco"
    Start-Process $endereco
}

function Install-Sistema {
    Write-Passo 'Conferindo os dados de acesso'
    $conf = Get-Conf
    Write-Passo 'Conferindo os programas deste computador'
    Initialize-Ssh
    $null = Initialize-MobaXterm
    $tar = Join-Path $env:SystemRoot 'System32\tar.exe'
    if (-not (Test-Path -LiteralPath $tar)) { throw 'É necessário o Windows 10 (versão 1803) ou mais recente.' }
    Assert-Conexao $conf

    Write-Passo 'Preparando os arquivos'
    $pacote = Join-Path ([IO.Path]::GetTempPath()) ("corretor-" + [guid]::NewGuid().ToString('N') + '.tar.gz')
    try {
        # Senhas (.env), bibliotecas instaladas e histórico do git não são enviados.
        & $tar -czf $pacote -C $script:Raiz --exclude '.git' --exclude 'node_modules' --exclude '.venv*' `
            --exclude '__pycache__' --exclude './frontend/dist' --exclude './backend/.env' `
            --exclude './servidor.conf' --exclude '.env.local' --exclude '.env.*.local' `
            --exclude 'MobaXterm*' --exclude '*.docx' .
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar os arquivos.' }

        Write-Passo 'Enviando para o servidor'
        Write-Host 'A senha será pedida algumas vezes. Ela NÃO aparece na tela: digite e tecle Enter.'
        $remoto = 'corretor-envio.tar.gz'
        $codigo = Invoke-Nativo (Find-Ssh 'scp.exe') @('-o', 'StrictHostKeyChecking=accept-new', '-P', $conf.PORTA_SSH,
            "`"$pacote`"", "$($conf.USUARIO)@$($conf.SERVIDOR):$remoto")
        if ($codigo -ne 0) { throw 'Não foi possível enviar os arquivos. Confira o usuário e a senha.' }

        Write-Passo 'Instalando no servidor (pode levar vários minutos)'
        $opcoes = "--dominio $($conf.DOMINIO)"
        if ($Reinstalar) { $opcoes += ' --reinstalar' }
        $pasta = $conf.PASTA
        # tr: arquivos baixados no Windows podem vir com fim de linha incompatível com o Linux.
        $comando = "set -e; mkdir -p $pasta; tar -xzf $remoto -C $pasta; rm -f $remoto; cd $pasta; " +
            "for f in *.sh scripts/*.sh run; do tr -d '\r' < `$f > .corretor-lf; cat .corretor-lf > `$f; done; rm -f .corretor-lf; " +
            "chmod +x *.sh run; ./instalar-tcc.sh $opcoes"
        $codigo = Invoke-Servidor $conf $comando
        if ($codigo -ne 0) { throw 'A instalação não terminou. Leia a mensagem acima e execute este arquivo novamente.' }
    } finally {
        Remove-Item -LiteralPath $pacote -Force -ErrorAction SilentlyContinue
    }

    $endereco = Find-Sistema $conf
    if ($endereco) {
        Write-Ok "Instalação concluída: $endereco"
        Start-Process $endereco
    } else {
        Write-Aviso "Instalado, mas $($conf.DOMINIO) ainda não abre neste computador. Confira o domínio (DNS), o certificado e o firewall."
    }
}

function Open-MobaXterm {
    $conf = Get-Conf
    $exe = Initialize-MobaXterm
    if (-not $exe) { throw 'Instale o MobaXterm e execute novamente.' }
    Write-Host "Abrindo o servidor no MobaXterm. Digite a senha de '$($conf.USUARIO)' na janela preta."
    Start-Process -FilePath $exe -ArgumentList "-newtab `"ssh -p $($conf.PORTA_SSH) $($conf.USUARIO)@$($conf.SERVIDOR)`""
}

# Permite carregar as funções nos testes sem executar nada.
if ($MyInvocation.InvocationName -ne '.') {
    try {
        switch ($Acao) {
            'Iniciar' { Start-Sistema }
            'Instalar' { Install-Sistema }
            'MobaXterm' { Open-MobaXterm }
            'Configurar' { $null = Get-Conf -Perguntar }
        }
        exit 0
    } catch {
        Write-Host "`n[ERRO] $($_.Exception.Message)" -ForegroundColor Red
        exit 1
    }
}
