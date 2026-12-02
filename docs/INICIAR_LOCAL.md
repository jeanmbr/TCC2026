# Desenvolvimento local no Windows

Na raiz do **TCC-2026**, abra `INICIAR_LOCAL.cmd`.

Requer Python 3.12 (versao de referencia dos requisitos) ou 3.13 e Node.js/npm no PATH. O script prefere `py -3.12`, depois `python` e `py -3.13`. Nao instala Python/Node automaticamente. No Python 3.13, a instalacao, `pip check` e os imports precisam passar antes de iniciar os servicos.

Mantenha a configuracao real do MongoDB em `backend/.env`, com `URI_BD` e `NOME_BD`. O inicializador nao modifica nenhum `.env`, nao cria banco substituto e nao mostra esses valores. A API continua dependendo da conectividade com esse MongoDB.

Na primeira execucao, instala os requisitos separados em `backend/.venv-correcao` e `backend/.venv-leitor`, e executa `npm ci --include=dev` em `frontend`. Execucoes seguintes reaproveitam as dependencias quando os manifestos e as versoes dos runtimes nao mudaram; os ambientes Python passam novamente por `pip check` e imports. Uma instalacao interrompida sera tentada novamente. A primeira instalacao requer acesso aos repositorios de pacotes.

| Servico | Endereco | Verificacao de prontidao |
| --- | --- | --- |
| Frontend | http://localhost:3004/ | HTTP 200 |
| API | http://localhost:3005/api/v1 | GET `/api/v1/provas/`: HTTP 200 ou 401 |
| Leitor | http://127.0.0.1:5000 | GET `/health`: HTTP 200 |

As variaveis `PORTA=3005`, `VUE_APP_API_BASE_URL=/api/v1` (o servidor do Vue repassa `/api` para a porta 3005), `CORRECAO_URL=http://127.0.0.1:5000` e `TRUSTED_PROXY_HOPS=0` valem somente para os processos filhos. O leitor usa Flask CLI para ficar restrito a `127.0.0.1`, sem alterar seu `app.py`. O frontend usa `npm run serve`. Nao ha nginx, Gunicorn nem PM2: o projeto roda somente nos servidores de desenvolvimento do Flask e do Vue.

O navegador abre somente quando os tres servicos estiverem atendendo. A janela permanece como controle: **Ctrl+C encerra os processos desta execucao e seus descendentes**, incluindo os filhos de npm. Se um servico encerrar ou nao ficar pronto no prazo, os demais tambem sao encerrados e o erro indica os logs. Uma porta ocupada impede a inicializacao; o script nao encerra seu ocupante.

Logs por servico e etapa de instalacao: `logs/local/AAAAMMDD-HHMMSS-PID/`. Temporarios e caches tambem ficam em `logs/local/`, ignorado pelo Git. Falhas da API podem ser examinadas em `api.log`; falhas do leitor, em `leitor.log`; compilacao Vue, em `frontend.log`. URIs MongoDB sao omitidas dos logs pelo supervisor.

Opcoes em um terminal aberto na raiz:

```bat
INICIAR_LOCAL.cmd --sem-navegador
INICIAR_LOCAL.cmd --tempo-limite 300
INICIAR_LOCAL.cmd --somente-preparar
```

`--somente-preparar` instala/verifica dependencias sem iniciar servicos nem testar a conexao com MongoDB. Para testar o supervisor sem dependencias do projeto: `python scripts/test_iniciar_local.py`. Os testes usam sockets locais e requerem permissao de loopback.

Falha de DNS ao baixar pacotes impede verificar a compatibilidade. Falha de consulta SRV do MongoDB impede validar a API; ela nao demonstra, por si so, credenciais incorretas. Em caso de incompatibilidade confirmada com Python 3.13, instale Python 3.12 e recrie somente os dois ambientes virtuais locais; os requisitos permanecem os do projeto.

## Verificacao realizada

Em 26/11/2026, com Python 3.13.13, Node.js 24.21.0 e npm 11.19.0: instalacao dos dois ambientes, `pip check`, imports e `npm ci` concluidos. A inicializacao conjunta retornou frontend HTTP 200, API HTTP 401 e leitor HTTP 200 nos endpoints acima, com a configuracao existente do MongoDB. Ctrl+C encerrou a execucao e as tres portas ficaram livres. Os cinco testes do supervisor passaram, incluindo preservacao de um processo externo e limpeza na interrupcao. A verificacao valida a inicializacao; login, criacao de provas e correcao de imagens nao foram exercitados.
