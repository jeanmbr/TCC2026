#!/usr/bin/env bash
# Testa a sequencia do instalar-tcc.sh com ferramentas simuladas (nao instala nada).
set -Eeuo pipefail
PROJECT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "${1:-}" == --child ]]; then
    # shellcheck disable=SC1091
    source "$PROJECT/instalar-tcc.sh"
    TCC_ROOT="$TCC_TEST_ROOT"
    log() { printf '%s\n' "$*" >> "$TCC_TEST_LOG"; }
    uname() { echo Linux; }
    ldd() { echo 'ldd (GNU libc) 2.39'; }
    tcc_system() { log "root $*"; }
    for f in tcc_system_dependencies tcc_python tcc_node tcc_pm2 tcc_ambientes_python \
             tcc_frontend_publicar tcc_nginx tcc_comando tcc_primeiro_usuario; do
        eval "$f() { log $f; }"
    done
    tcc_testar_banco() { [[ "$TCC_TEST_SCENARIO" != banco ]] || return 5; }
    npm() {
        log "npm $*"
        if [[ "$1" == run ]]; then
            [[ "$TCC_TEST_SCENARIO" != build ]] || return 1
            mkdir -p dist; echo ok > dist/index.html
        fi
    }
    python3() { log "python3 ${1##*/}"; }
    ss() { [[ "$TCC_TEST_SCENARIO" != porta ]] || echo 'LISTEN 127.0.0.1:5000'; }
    sleep() { :; }
    pm2() {
        log "pm2 $*"
        [[ "$1" == jlist ]] || return 0
        case "$TCC_TEST_SCENARIO" in
            primeira) printf '[PM2] Spawning PM2 daemon\n[]\n' ;;
            json) echo invalido ;;
            *) echo '[{"name":"corretor_frontend"},{"name":"corretor_api"},{"name":"faltas"}]' ;;
        esac
    }
    tcc_start --dominio teste.local < /dev/null
    exit 0
fi

TEMP="$(mktemp -d)"
trap 'rm -rf -- "$TEMP"' EXIT
export TCC_TEST_ROOT="$TEMP/pasta com espaco"
mkdir -p "$TCC_TEST_ROOT/backend" "$TCC_TEST_ROOT/frontend"
echo 'URI_BD=x' > "$TCC_TEST_ROOT/backend/.env"

for cenario in existente primeira banco build porta json; do
    export TCC_TEST_SCENARIO="$cenario" TCC_TEST_LOG="$TEMP/$cenario.log"
    bash "$0" --child > "$TEMP/$cenario.out" 2>&1 || true
    log="$TCC_TEST_LOG"
    case "$cenario" in
        existente|primeira)
            grep -q '^pm2 start .*/ecosystem.config.js$' "$log" || { cat "$TEMP/$cenario.out"; exit 1; }
            grep -q '^tcc_comando$' "$log"
            if grep -q 'delete faltas' "$log"; then exit 1; fi
            if [[ "$cenario" == existente ]]; then
                [[ "$(grep -c '^pm2 delete' "$log")" == 2 ]]
            fi ;;
        porta)
            if grep -q '^pm2 start\|tcc_nginx' "$log"; then exit 1; fi ;;
        *)
            # Falhou antes: o sistema que estava no ar nao pode ser tocado.
            if grep -q '^pm2 delete\|^pm2 start\|tcc_nginx\|tcc_frontend_publicar' "$log"; then cat "$log"; exit 1; fi ;;
    esac
    printf 'PASS: %s\n' "$cenario"
done
