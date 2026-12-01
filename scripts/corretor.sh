#!/usr/bin/env bash
# Comando "corretor" do servidor. Instalado em /usr/local/bin pelo instalar-tcc.sh.
set -uo pipefail

# Preenchidos na instalacao: RAIZ, DONO, CASA, DOMINIO, ESQUEMA.
# shellcheck disable=SC1090
source "${CORRETOR_CONF:-/etc/corretor.conf}" || { echo 'Sistema não instalado. Execute instalar-tcc.sh.'; exit 1; }

PASTAS="$CASA/.local/share/tcc/node/bin:$CASA/.local/share/tcc/npm/bin:$CASA/.local/bin"
SERVICOS=(corretor_correcao corretor_api)

como_dono() {
    if [[ "$(id -un)" == "$DONO" ]]; then
        env PATH="$PASTAS:$PATH" HOME="$CASA" "$@"
    else
        sudo -H -u "$DONO" env PATH="$PASTAS:$PATH" HOME="$CASA" "$@"
    fi
}

codigo() { curl --silent --output /dev/null --max-time 15 --write-out '%{http_code}' "$@" || true; }

linha() {
    if [[ "$2" == "$3" ]]; then
        printf '[OK]    %s\n' "$1"
    else
        printf '[FALHA] %s (resposta: %s)\n' "$1" "$2"
        return 1
    fi
}

testar() {
    local falhas=0 porta=80 base="$ESQUEMA://$DOMINIO"
    if [[ "$ESQUEMA" == https ]]; then porta=443; fi
    # --resolve testa o nginx deste servidor mesmo se o DNS ainda nao apontar para ca.
    local ir=(--insecure --noproxy '*' --resolve "$DOMINIO:$porta:127.0.0.1")
    linha 'Leitor de cartões' "$(codigo --noproxy '*' http://127.0.0.1:5000/health)" 200 || falhas=1
    # Sem login a API deve recusar com 401: isso mostra que ela esta no ar.
    linha 'API do sistema' "$(codigo --noproxy '*' http://127.0.0.1:3005/api/v1/provas/)" 401 || falhas=1
    linha 'Telas pelo nginx' "$(codigo "${ir[@]}" "$base/corretor/")" 200 || falhas=1
    linha 'API pelo nginx' "$(codigo "${ir[@]}" "$base/corretor/api/v1/provas/")" 401 || falhas=1
    return "$falhas"
}

esperar() {
    local _
    for _ in {1..30}; do
        if testar >/dev/null 2>&1; then break; fi
        sleep 2
    done
    if testar; then
        printf '\nSistema no ar: %s://%s/corretor/\n' "$ESQUEMA" "$DOMINIO"
    else
        printf '\nO sistema ainda não respondeu. Veja o motivo com: corretor logs\n'
        return 1
    fi
}

case "${1:-ajuda}" in
    iniciar|reiniciar)
        if ! sudo nginx -t; then
            echo '[FALHA] Não foi possível validar o nginx (veja a mensagem acima).'
            exit 1
        fi
        sudo systemctl is-active --quiet nginx || sudo systemctl start nginx
        como_dono pm2 startOrRestart "$RAIZ/ecosystem.config.js" &&
            como_dono pm2 save >/dev/null && esperar ;;
    parar)
        como_dono pm2 stop "${SERVICOS[@]}" && como_dono pm2 save >/dev/null &&
            echo 'Sistema parado. Para ligar: corretor iniciar' ;;
    status)
        como_dono pm2 status
        testar ;;
    testar) testar ;;
    logs)
        como_dono pm2 logs corretor_api --lines 60 --nostream
        como_dono pm2 logs corretor_correcao --lines 60 --nostream
        sudo tail -n 20 /var/log/nginx/error.log ;;
    criar-usuario)
        como_dono "$RAIZ/backend/.venv-correcao/bin/python" "$RAIZ/backend/scripts/criar_primeiro_usuario.py" ;;
    atualizar)
        shift
        if [[ "$(id -un)" != "$DONO" ]]; then
            echo "Entre no servidor com o usuário $DONO para atualizar."
            exit 1
        fi
        exec bash "$RAIZ/instalar-tcc.sh" "$@" ;;
    *)
        printf '%s\n' \
            'Comandos do sistema:' \
            '  corretor iniciar        liga (ou reinicia) o sistema' \
            '  corretor parar          desliga o sistema' \
            '  corretor status         mostra a situação dos serviços' \
            '  corretor testar         testa cada parte do sistema' \
            '  corretor logs           mostra as últimas mensagens e erros' \
            '  corretor criar-usuario  cria uma conta do Processo pedagógico' \
            "  corretor atualizar      reinstala a partir da pasta $RAIZ" ;;
esac
