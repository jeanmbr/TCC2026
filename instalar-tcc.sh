#!/usr/bin/env bash
# Instala ou atualiza o sistema inteiro no servidor (pode ser repetido).
# Linux com glibc: Debian/Ubuntu ou Fedora/RHEL e derivados, x64 ou arm64.

set -Eeuo pipefail
umask 022

TCC_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TCC_TOOLS="${HOME}/.local/share/tcc"

export PATH="${TCC_TOOLS}/node/bin:${TCC_TOOLS}/npm/bin:${HOME}/.local/bin:${PATH}:/usr/sbin:/sbin"

# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

tcc_error() {
    printf '[ERRO] %s\n' "$*" >&2
    return 1
}

tcc_system() {
    if (( EUID == 0 )); then
        "$@"
    elif command -v sudo >/dev/null 2>&1; then
        sudo "$@"
    else
        tcc_error 'Instale sudo ou solicite ao administrador a instalação das bibliotecas do sistema.'
    fi
}

# ============================================================
# DEPENDÊNCIAS DO SISTEMA
# ============================================================

tcc_system_dependencies() {
    local missing=0
    local tool
    local library
    local cache
    local glib

    for tool in curl tar xz sha256sum nginx python3 ss; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            missing=1
        fi
    done

    if [[ ! -s /etc/ssl/certs/ca-certificates.crt &&
          ! -s /etc/pki/tls/certs/ca-bundle.crt ]]; then
        missing=1
    fi

    cache="$(/sbin/ldconfig -p 2>/dev/null || true)"

    for library in \
        libGL.so.1 \
        libglib-2.0.so.0 \
        libgthread-2.0.so.0 \
        libgomp.so.1
    do
        if [[ "$cache" != *"$library"* ]]; then
            missing=1
        fi
    done

    (( missing )) || return 0

    printf '[INFO] Instalando dependências do sistema...\n'

    if command -v apt-get >/dev/null 2>&1; then

        tcc_system apt-get update

        glib="libglib2.0-0"

        if apt-cache show libglib2.0-0t64 >/dev/null 2>&1; then
            glib="libglib2.0-0t64"
        fi

        tcc_system apt-get install -y \
            ca-certificates \
            curl \
            tar \
            xz-utils \
            nginx \
            python3 \
            iproute2 \
            libgl1 \
            "$glib" \
            libgomp1

    elif command -v dnf >/dev/null 2>&1; then

        tcc_system dnf install -y \
            ca-certificates \
            curl \
            tar \
            xz \
            nginx \
            python3 \
            iproute \
            mesa-libGL \
            glib2 \
            libgomp

    else
        tcc_error 'Instalação automática suportada em Debian/Ubuntu (apt) e Fedora/RHEL (dnf).'
        return 1
    fi
}

# ============================================================
# PYTHON 3.13
# ============================================================

tcc_python() {
    local installer

    printf '\n[INFO] Verificando Python 3.13...\n'

    if command -v python3.13 >/dev/null 2>&1 &&
       python3.13 -c 'import venv, ensurepip' >/dev/null 2>&1; then

        TCC_PYTHON="$(command -v python3.13)"

        printf '[OK] Python encontrado: %s\n' "$TCC_PYTHON"
        return 0
    fi

    printf '[INFO] Python 3.13 não encontrado. Utilizando uv...\n'

    if ! command -v uv >/dev/null 2>&1; then

        installer="$(mktemp)"

        curl --fail --show-error --location \
            --proto '=https' --tlsv1.2 \
            https://astral.sh/uv/install.sh \
            -o "$installer"

        UV_INSTALL_DIR="${HOME}/.local/bin" \
        UV_NO_MODIFY_PATH=1 \
            sh "$installer"

        rm -f -- "$installer"

        hash -r
    fi

    command -v uv >/dev/null 2>&1 || {
        tcc_error 'Não foi possível instalar o uv.'
        return 1
    }

    uv python install 3.13

    TCC_PYTHON="$(uv python find --managed-python 3.13)"

    "$TCC_PYTHON" -c 'import venv, ensurepip'

    printf '[OK] Python instalado: %s\n' "$TCC_PYTHON"
}

# ============================================================
# NODE.JS 24
# ============================================================

tcc_node() (
    local arch
    local directory
    local archive
    local temporary

    printf '\n[INFO] Verificando Node.js e npm...\n'

    if command -v node >/dev/null 2>&1 &&
       command -v npm >/dev/null 2>&1 &&
       node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 22 ? 0 : 1)' >/dev/null 2>&1; then

        printf '[OK] Node.js encontrado: '
        node --version

        printf '[OK] npm encontrado: '
        npm --version

        return 0
    fi

    printf '[INFO] Instalando Node.js 24 localmente...\n'

    case "$(uname -m)" in
        x86_64)
            arch="x64"
            ;;
        aarch64|arm64)
            arch="arm64"
            ;;
        *)
            tcc_error 'Arquitetura não suportada. Utilize Linux x64 ou arm64.'
            return 1
            ;;
    esac

    temporary="$(mktemp -d)"

    trap 'rm -rf -- "$temporary"' EXIT

    directory="https://nodejs.org/dist/latest-v24.x"

    curl --fail --show-error --location \
        --proto '=https' --tlsv1.2 \
        "$directory/SHASUMS256.txt" \
        -o "$temporary/SHASUMS256.txt"

    archive="$(
        awk -v suffix="-linux-${arch}.tar.xz" '
            index($2, suffix) &&
            substr($2, length($2) - length(suffix) + 1) == suffix {
                print $2
                exit
            }
        ' "$temporary/SHASUMS256.txt"
    )"

    [[ "$archive" =~ ^node-v24\.[0-9]+\.[0-9]+-linux-(x64|arm64)\.tar\.xz$ ]] || {
        tcc_error 'Arquivo oficial do Node.js não encontrado.'
        return 1
    }

    curl --fail --show-error --location \
        --proto '=https' --tlsv1.2 \
        "$directory/$archive" \
        -o "$temporary/$archive"

    (
        cd "$temporary"

        awk -v file="$archive" '$2 == file' SHASUMS256.txt |
            sha256sum --check --status
    )

    rm -rf -- "$TCC_TOOLS/node"
    mkdir -p -- "$TCC_TOOLS/node"

    tar -xJf "$temporary/$archive" \
        -C "$TCC_TOOLS/node" \
        --strip-components=1

    printf '[OK] Node.js instalado: %s\n' "$("$TCC_TOOLS/node/bin/node" --version)"
)

# ============================================================
# PM2
# ============================================================

tcc_pm2() {
    printf '\n[INFO] Verificando PM2...\n'

    if ! command -v pm2 >/dev/null 2>&1; then

        printf '[INFO] Instalando PM2...\n'

        npm install --global --prefix "$TCC_TOOLS/npm" pm2

        hash -r
    fi

    command -v pm2 >/dev/null 2>&1 || {
        tcc_error 'PM2 não encontrado após a instalação.'
        return 1
    }

    printf '[OK] PM2 encontrado: '
    pm2 --version
}

# ============================================================
# ENDERECO DO SISTEMA
# ============================================================

tcc_dominio() {
    if [[ -z "$TCC_DOMINIO" && -r /etc/corretor.conf ]]; then
        # shellcheck disable=SC1091
        TCC_DOMINIO="$(source /etc/corretor.conf && printf '%s' "${DOMINIO:-}")"
    fi
    if [[ -z "$TCC_DOMINIO" && -t 0 ]]; then
        printf '\nEndereço do sistema, sem https:// (Enter para cti.colegios.fve.edu.br): '
        read -r TCC_DOMINIO
    fi
    TCC_DOMINIO="${TCC_DOMINIO:-cti.colegios.fve.edu.br}"
    [[ "$TCC_DOMINIO" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || {
        tcc_error "Endereço inválido: $TCC_DOMINIO"
        return 1
    }
    printf '[OK] Endereço do sistema: %s\n' "$TCC_DOMINIO"
}

# ============================================================
# AMBIENTES PYTHON
# ============================================================

tcc_venv() {
    local pasta="$TCC_ROOT/backend/$1" requisitos="$2" assinatura
    assinatura="$(sha256sum < "$requisitos" | cut -d' ' -f1)"

    if (( TCC_REINSTALAR )) || ! "$pasta/bin/python" -c 'import sys' >/dev/null 2>&1; then
        printf '[INFO] Criando ambiente %s...\n' "$1"
        "$TCC_PYTHON" -m venv --clear "$pasta"
    fi

    if [[ "$(cat "$pasta/.tcc-requisitos.sha256" 2>/dev/null || true)" == "$assinatura" ]] &&
       "$pasta/bin/python" -c 'import gunicorn, flask' >/dev/null 2>&1 &&
       "$pasta/bin/python" -m pip check >/dev/null 2>&1; then
        printf '[OK] %s já está pronto.\n' "$1"
        return 0
    fi

    printf '[INFO] Instalando dependências de %s...\n' "$1"
    "$pasta/bin/python" -m pip install --disable-pip-version-check -r "$requisitos"
    "$pasta/bin/python" -m pip check
    printf '%s\n' "$assinatura" > "$pasta/.tcc-requisitos.sha256"
}

tcc_ambientes_python() {
    printf '\n[INFO] Preparando ambientes Python...\n'
    tcc_venv .venv-correcao "$TCC_ROOT/backend/requirements.txt"
    tcc_venv .venv-leitor "$TCC_ROOT/backend/sistema-correcao/requirements.txt"
    "$TCC_ROOT/backend/.venv-leitor/bin/python" -c 'import cv2, numpy, flask'
    printf '[OK] Bibliotecas Python validadas.\n'
}

# ============================================================
# CONFIGURACAO E BANCO DE DADOS
# ============================================================

tcc_testar_banco() {
    "$TCC_ROOT/backend/.venv-correcao/bin/python" - "$TCC_ROOT/backend/.env" <<'PY'
import sys
from dotenv import dotenv_values
from pymongo import MongoClient
env = dotenv_values(sys.argv[1])
if not env.get("URI_BD") or not env.get("NOME_BD"):
    sys.exit(4)
try:
    cliente = MongoClient(env["URI_BD"], serverSelectionTimeoutMS=10000)
    cliente[env["NOME_BD"]]["usuarios"].find_one({}, {"_id": 1})
except Exception as erro:
    # So o tipo do erro: a mensagem poderia conter a senha do banco.
    print(f"[ERRO] Banco de dados: {type(erro).__name__}", file=sys.stderr)
    sys.exit(5)
PY
}

tcc_env() {
    local arquivo="$TCC_ROOT/backend/.env" antigo uri nome tentativa estado
    printf '\n[INFO] Verificando configuração e banco de dados...\n'

    if [[ ! -f "$arquivo" ]]; then
        # Reaproveita o .env de uma instalacao anterior em outra pasta.
        antigo="$(pm2 jlist 2>/dev/null | node -e '
            const t = require("fs").readFileSync(0, "utf8");
            try {
                const a = JSON.parse(t.slice(t.indexOf("[{"))).find(p => p.name === "corretor_api");
                if (a) console.log(a.pm2_env.pm_cwd + "/.env");
            } catch (_) {}' || true)"
        if [[ -n "$antigo" && -f "$antigo" ]]; then
            cp -- "$antigo" "$arquivo"
            printf '[OK] Configuração reaproveitada de %s\n' "$antigo"
        else
            cp -- "$TCC_ROOT/backend/.env.example" "$arquivo"
        fi
        chmod 600 "$arquivo"
    fi

    TCC_URI_BD="${URI_BD:-}" TCC_NOME_BD="${NOME_BD:-}" \
        python3 "$TCC_ROOT/scripts/configurar_env.py" "$arquivo"
    # A partir daqui vale somente o arquivo.
    unset URI_BD NOME_BD

    for tentativa in 1 2 3 4; do
        estado=0
        tcc_testar_banco || estado=$?
        if (( estado == 0 )); then
            printf '[OK] Banco de dados conectado.\n'
            return 0
        fi
        if [[ ! -t 0 ]] || (( tentativa == 4 )); then
            tcc_error 'Banco de dados não configurado ou inacessível. O sistema em uso não foi alterado.'
            return 1
        fi
        if (( estado == 5 )); then
            printf 'Não foi possível conectar ao MongoDB (senha, endereço ou IP não liberado no Atlas).\n'
        fi
        printf 'Endereço do MongoDB (não aparece ao colar; Enter mantém o atual): '
        read -rs uri
        printf '\n'
        if [[ -n "$uri" && ! "$uri" =~ ^mongodb(\+srv)?:// ]]; then
            printf 'O endereço deve começar com mongodb:// ou mongodb+srv://\n'
            continue
        fi
        printf 'Nome do banco (Enter mantém o atual): '
        read -r nome
        TCC_URI_BD="$uri" TCC_NOME_BD="$nome" \
            python3 "$TCC_ROOT/scripts/configurar_env.py" "$arquivo" || true
    done
}

# ============================================================
# TELAS (FRONTEND)
# ============================================================

tcc_frontend_build() {
    printf '\n[INFO] Compilando as telas (pode levar alguns minutos)...\n'
    cd -- "$TCC_ROOT/frontend"
    # O navegador usa a API pelo mesmo endereco: ignora ajustes de ambiente local.
    unset VUE_APP_API_BASE_URL NODE_ENV
    rm -rf dist
    npm ci --no-audit --no-fund
    npm run build
    [[ -s dist/index.html ]] || {
        tcc_error 'O build terminou, mas frontend/dist não foi criado.'
        return 1
    }
    cd -- "$TCC_ROOT"
    printf '[OK] Telas compiladas.\n'
}

tcc_frontend_publicar() {
    printf '\n[INFO] Publicando as telas em /var/www/corretor...\n'
    tcc_system mkdir -p /var/www
    tcc_system rm -rf /var/www/corretor.novo
    tcc_system cp -r "$TCC_ROOT/frontend/dist" /var/www/corretor.novo
    tcc_system chmod -R u=rwX,go=rX /var/www/corretor.novo
    tcc_system rm -rf /var/www/corretor.antigo
    if [[ -d /var/www/corretor ]]; then
        tcc_system mv /var/www/corretor /var/www/corretor.antigo
    fi
    tcc_system mv /var/www/corretor.novo /var/www/corretor

    # Fedora/RHEL: permissoes do SELinux.
    if command -v getenforce >/dev/null 2>&1 && [[ "$(getenforce)" != Disabled ]]; then
        tcc_system restorecon -R /var/www/corretor
        tcc_system setsebool -P httpd_can_network_connect 1
    fi
}

# ============================================================
# SERVICOS E NGINX
# ============================================================

tcc_servicos() {
    local nome nomes porta
    printf '\n[INFO] Reiniciando os serviços...\n'

    # Nomes usados por esta versao e pelas anteriores. Outros sistemas nao sao tocados.
    nomes="$(pm2 jlist | node -e '
        const t = require("fs").readFileSync(0, "utf8");
        const i = t.indexOf("[{");
        const apps = JSON.parse(t.slice(i < 0 ? t.lastIndexOf("[") : i));
        const meus = ["corretor_frontend", "corretor-vue", "corretor_correcao", "corretor_api"];
        console.log(meus.filter(n => apps.some(p => p.name === n)).join("\n"));
    ')"
    while IFS= read -r nome; do
        if [[ -n "$nome" ]]; then
            pm2 delete "$nome" >/dev/null
        fi
    done <<< "$nomes"

    sleep 1
    for porta in 5000 3005; do
        if [[ -n "$(ss -Hltn "sport = :$porta")" ]]; then
            tcc_error "A porta $porta está ocupada por outro programa. Descubra qual com: sudo ss -ltnp 'sport = :$porta'"
            return 1
        fi
    done

    pm2 start "$TCC_ROOT/ecosystem.config.js"
    pm2 save

    # Religa sozinho quando o servidor reiniciar.
    if [[ -d /run/systemd/system ]]; then
        tcc_system env PATH="$PATH" "$(command -v pm2)" startup systemd -u "$(id -un)" --hp "$HOME"
    else
        printf '[AVISO] Sem systemd: o sistema não religará sozinho.\n'
    fi
}

tcc_nginx() {
    printf '\n[INFO] Configurando o nginx...\n'
    tcc_system python3 "$TCC_ROOT/scripts/configurar_nginx.py" "$TCC_DOMINIO" "$TCC_ROOT/nginx_setup/corretor.conf"
    tcc_system systemctl enable nginx
    tcc_system systemctl reload-or-restart nginx

    if command -v ufw >/dev/null 2>&1 && [[ "$(tcc_system ufw status)" == *'Status: active'* ]]; then
        tcc_system ufw allow 80/tcp
        tcc_system ufw allow 443/tcp
    elif command -v firewall-cmd >/dev/null 2>&1 && tcc_system firewall-cmd --state >/dev/null 2>&1; then
        tcc_system firewall-cmd --permanent --add-service=http --add-service=https
        tcc_system firewall-cmd --reload
    fi
}

tcc_https() {
    printf '\n[INFO] Instalando o certificado HTTPS...\n'
    if command -v apt-get >/dev/null 2>&1; then
        tcc_system apt-get install -y certbot python3-certbot-nginx
    else
        tcc_system dnf install -y certbot python3-certbot-nginx
    fi
    tcc_system certbot --nginx -d "$TCC_DOMINIO"
    # O certbot pode ter criado um bloco 443: confere se o corretor esta nele.
    tcc_nginx
}

tcc_comando() {
    local esquema=http
    if tcc_system nginx -T 2>/dev/null | python3 "$TCC_ROOT/scripts/configurar_nginx.py" --tem-https "$TCC_DOMINIO"; then
        esquema=https
    fi
    printf 'RAIZ=%q\nDONO=%q\nCASA=%q\nDOMINIO=%q\nESQUEMA=%q\n' \
        "$TCC_ROOT" "$(id -un)" "$HOME" "$TCC_DOMINIO" "$esquema" |
        tcc_system tee /etc/corretor.conf >/dev/null
    tcc_system install -m 755 "$TCC_ROOT/scripts/corretor.sh" /usr/local/bin/corretor
}

tcc_primeiro_usuario() {
    local estado=0
    local python="$TCC_ROOT/backend/.venv-correcao/bin/python"
    local programa="$TCC_ROOT/backend/scripts/criar_primeiro_usuario.py"
    "$python" "$programa" --verificar >/dev/null 2>&1 || estado=$?
    if (( estado == 3 )); then
        if [[ -t 0 ]]; then
            printf '\nAinda não existe conta do Processo pedagógico. Vamos criar a primeira.\n'
            "$python" "$programa" || printf '[AVISO] Conta não criada. Tente depois: corretor criar-usuario\n'
        else
            printf '[AVISO] Crie a primeira conta com: corretor criar-usuario\n'
        fi
    elif (( estado != 0 )); then
        printf '[AVISO] Não foi possível consultar os usuários. Se necessário: corretor criar-usuario\n'
    fi
}

# ============================================================
# SEQUENCIA DA INSTALACAO
# ============================================================

tcc_start() {
    local https=0
    TCC_REINSTALAR=0
    TCC_DOMINIO="${TCC_DOMINIO:-}"

    while (( $# )); do
        case "$1" in
            --reinstalar) TCC_REINSTALAR=1 ;;
            --https) https=1 ;;
            --dominio)
                [[ -n "${2:-}" ]] || { tcc_error 'Informe o endereço após --dominio.'; return 1; }
                TCC_DOMINIO="$2"
                shift ;;
            -h|--help)
                printf 'Uso: ./instalar-tcc.sh [--dominio ENDERECO] [--https] [--reinstalar]\n'
                return 0 ;;
            *) tcc_error "Opção desconhecida: $1"; return 1 ;;
        esac
        shift
    done

    [[ "$(uname -s)" == Linux ]] || { tcc_error 'Este instalador é para o servidor Linux.'; return 1; }
    if [[ "$(ldd --version 2>&1 || true)" == *musl* ]]; then
        tcc_error 'Utilize uma distribuição com glibc. Alpine/musl não é suportado.'
        return 1
    fi

    cd -- "$TCC_ROOT"
    printf '\n========================================\n   INSTALAÇÃO DO SISTEMA NO SERVIDOR\n========================================\n'

    # Tudo o que costuma falhar vem antes de mexer no sistema que esta no ar.
    tcc_dominio
    tcc_system_dependencies
    tcc_python
    tcc_node
    hash -r
    tcc_pm2
    tcc_ambientes_python
    tcc_env
    tcc_frontend_build

    tcc_servicos
    tcc_frontend_publicar
    tcc_nginx
    if (( https )); then
        tcc_https
    fi
    tcc_comando
    tcc_primeiro_usuario

    printf '\n[INFO] Testando o sistema...\n'
    /usr/local/bin/corretor iniciar

    printf '\n========================================\n        INSTALAÇÃO CONCLUÍDA\n========================================\n'
    printf 'Comandos disponíveis no servidor: corretor ajuda\n\n'
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then

    # "sudo ./instalar-tcc.sh": volta ao usuario comum, que sera o dono dos servicos.
    if (( EUID == 0 )) && [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]]; then
        exec sudo -H -u "$SUDO_USER" bash "$TCC_ROOT/instalar-tcc.sh" "$@"
    fi

    trap '
        status=$?
        printf "\n[ERRO] Instalação interrompida (linha %s, código %s). Leia a mensagem acima.\n" "$LINENO" "$status" >&2
        exit "$status"
    ' ERR

    tcc_start "$@"

fi
