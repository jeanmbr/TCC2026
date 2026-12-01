# Mapeamento: importação automática de professores e ícone do sistema

Data: 23/11/2026. Este documento só mapeia as mudanças; nenhum código foi alterado.

---

## 1. Diagnóstico: por que a importação "não aceita"

| # | Causa | Onde | Impacto |
|---|-------|------|---------|
| 1 | **A importação nunca cria professores.** A rota `/disciplinas/excel` só cria os vínculos matéria/turma. Quem não está cadastrado aparece no aviso "professor(es) sem cadastro no sistema", e a tela manda cadastrar à mão. | `backend/api/services/disciplina_service.py` (`importar_planilha`) e `frontend/src/components/ImportarPlanilhas.vue` (bloco `avisos`) | É o comportamento que você descreveu. |
| 2 | **Arquivos da importação não estão versionados.** `api/utils/planilha.py`, `api/middlewares/jwt_middleware.py`, `api/utils/jwt_token.py`, `ImportarPlanilhas.vue`, `services/importacao.js` e `services/sessao.js` aparecem como `??` no git. `PyJWT`, `xlrd` e `odfpy` só existem no `requirements.txt` local. | git / servidor | Se o servidor é atualizado por `git pull`, ele não recebe esses arquivos. O resultado é erro 500 ou 404, ou uma tela sem o componente. Também não consegue ler `.xls` e `.ods`. |
| 3 | **O nginx não define `client_max_body_size`.** O padrão é 1 MB. | `location /corretor/api/` no arquivo `default` | Arquivos `.xlsx` maiores que 1 MB voltam 413 antes de chegar ao Flask, que aceita até 50 MB. O CSV atual (~95 KB) passa. |
| 4 | **Uma linha inválida derruba a planilha inteira.** Basta uma linha com erro para o service retornar 400 com a lista de erros, e nada é importado. | `disciplina_service.py` (`if erros: raise ...`) | Isso contraria a regra nova: as linhas incompletas devem ser puladas e as completas importadas. |
| 5 | **A porta da API precisa ser 3005.** O nginx aponta para `127.0.0.1:3005`, mas `app.py` usa `PORTA` do `.env` (padrão 8080) e o `ecosystem.config.js` não define essa variável. | `backend/.env` no servidor | Se a porta não bater, toda chamada à API cai em 502. Confirme no `.env` do servidor. |
| 6 | **`TRUSTED_PROXY_HOPS=0` atrás do nginx.** | `backend/.env` | Todo mundo chega à API como `127.0.0.1` e divide a mesma cota do rate limit. Com nginx na frente, o valor deve ser `1`. |

Para verificar no servidor antes de mexer:
`pm2 logs corretor_api-principal --lines 100`, a aba Network do navegador (status da chamada `POST /corretor/api/v1/disciplinas/excel`) e `.venv-correcao/bin/pip show openpyxl xlrd odfpy PyJWT`.

---

## 2. O que a planilha `professores_disciplinas.csv` realmente contém

| Métrica | Valor |
|---------|-------|
| Linhas de dados | 1.319 (separador `;`, UTF-8 com BOM, CRLF) |
| Linhas duplicadas idênticas | 510 |
| Linhas sem `E_MAIL` | 919 |
| Linhas sem `NOME_DOCENTE` | 10 |
| Linhas com **todos** os campos | 400 |
| **Professores únicos (por e-mail) com dados completos** | **22** |
| Docentes que só aparecem sem e-mail (serão excluídos) | 50 |
| Nomes dos 22 que a regra atual de nome **reprova** | 11 ("de", "da", "dos", "Sa"…) |
| E-mails dos 22 que a política de senha atual **reprova** | 22 (todos: nenhum tem maiúscula nem número) |

Consequências para a implementação:
- O modelo `Usuario` (`api/modelos/usuario.py`) exige que **cada parte do nome tenha 3 letras ou mais**. "Felipe Santos de Souza" falha por causa do "de". Sem mudar essa regra, metade dos professores válidos não entra.
- O setter `senha` exige maiúscula, número e caractere especial. **Nenhum e-mail passa.** A senha inicial precisa ser gravada sem passar pela política, que continua valendo para a troca obrigatória.
- O login hoje é só por **registro numérico**: `LoginFormulario.vue` remove o que não é dígito e `validar_login` exige `registro`. A planilha não tem registro, então ele precisa ser gerado, ou o login precisa aceitar e-mail (ver §3.3).

---

## 3. Regras de negócio propostas

### 3.1 Linha válida
A linha só é importada se `TURMA`, `DISCIPLINA`, `NOME_DISCIPLINA`, `NOME_DOCENTE` e `E_MAIL` estiverem preenchidos, o e-mail for válido e o nome for válido.
- Linha incompleta ou inválida: **ignorada** (não cria o professor nem o vínculo), sem abortar o resto. Ela entra no relatório com o número da linha e o motivo.
- Linhas duplicadas: ignoradas sem gerar erro.
- **Efeito colateral:** hoje as disciplinas sem docente (ex.: Estágio) e as com docente sem e-mail são importadas. Com a regra nova, elas deixam de ser. Os vínculos que já foram importados antes **continuam no banco**, porque o upsert não apaga nada.

### 3.2 Professor
- **Chave do professor = e-mail** (minúsculo, sem espaços). O mesmo e-mail em várias turmas gera um usuário e vários vínculos.
- Se já existe um usuário com esse e-mail, ele **não é recriado** e **a senha não é resetada**. Só o vínculo da matéria é feito.
- Cargo (`role`) = `"Professor"`, fixo.
- `ativo = true`, `deve_alterar_senha = true`.
- Senha inicial = o e-mail exatamente como foi normalizado (minúsculo), em hash bcrypt.
- Nome: espaços normalizados e capitalização com as partículas em minúsculo ("de", "da", "do", "das", "dos", "e").

### 3.3 Registro e login (decisão necessária)
O sistema autentica por `registro` (inteiro) e o JWT usa `sub = registro`. Há duas opções:
- **A (recomendada): gerar o registro e permitir login por e-mail.** O registro é gerado em sequência, em uma faixa reservada (ex.: a partir de `900000`) para não colidir com matrículas reais de funcionários. O login passa a aceitar "Registro ou e-mail". O professor entra com e-mail + e-mail e é levado direto à troca de senha.
- **B: só gerar o registro.** O login continua só por registro. O relatório da importação mostra nome, e-mail e registro gerado, e alguém precisa repassar esse dado a cada professor.

### 3.4 Ordem do processamento
1. Ler e normalizar a planilha (já existe).
2. Separar as linhas válidas das ignoradas.
3. Consolidar os professores únicos por e-mail.
4. Buscar os usuários existentes por e-mail e criar os que faltam em lote (upsert com `$setOnInsert`, chave e-mail).
5. Montar os vínculos de disciplina já com o `registro` resolvido.
6. Fazer o upsert dos vínculos (já existe em `disciplina_dao.importar_planilha`).
7. Devolver o relatório.

---

## 4. Mapeamento por arquivo: importação de professores

### Backend

| Arquivo | Mudança |
|---------|---------|
| `backend/api/services/disciplina_service.py` (`importar_planilha`) | Tornar o e-mail obrigatório: tirar o comentário "importadas assim mesmo" e incluir `professor` e `email` em `obrigatorias`. Trocar o `raise` de erros por coleta de `linhas_ignoradas`. Antes de montar `docs`, chamar a criação de professores (ver usuário service/DAO). Resolver o `registro` pelo e-mail, não pelo nome. No resultado, remover `professores_sem_cadastro` e `disciplinas_sem_docente` e incluir `professores_criados` [{nome, email, registro}], `professores_existentes` (qtd) e `linhas_ignoradas` [{linha, motivo}] (limitado, com o total). Só retornar 400 "Planilha vazia" quando **nenhuma** linha for válida. |
| `backend/api/services/usuario_service.py` | Novo método para criar professores importados: valida nome e e-mail, gera o hash da senha inicial a partir do e-mail **sem passar pelo setter `senha`** e define `role`, `ativo` e `deve_alterar_senha`. Na opção A, `login` aceita registro **ou** e-mail (se o identificador tiver `@`, a busca é por e-mail). |
| `backend/api/modelos/usuario.py` | Regra de `nome`: permitir partículas de 1 ou 2 letras (de, da, do, das, dos, e) e, de preferência, qualquer parte com 2 letras ou mais ("Sa"). Manter "ao menos nome e sobrenome". Ajustar `title()` para não gerar "Da", "Dos". Um método para gravar a senha inicial sem a política, ou reaproveitar `set_senha_hash` + `gerar_hash_senha`. A política continua valendo no setter normal. |
| `backend/api/DAOs/usuario_dao.py` | `buscar_por_email(email)` (só ativos, para o login). `buscar_por_emails(lista)` (lote, para a importação). `proximo_registro()` (maior registro da faixa reservada + 1, ou um contador atômico em uma coleção `contadores`). `criar_professores_importados(docs)` com `bulk_write` de upserts `$setOnInsert` por e-mail. **Índices únicos** em `registro` e `email`; antes de criar o de e-mail, conferir se já há duplicados no banco. |
| `backend/api/middlewares/usuario_middleware.py` (`validar_login`) | Opção A: aceitar `registro` **ou** `email` (ou um campo único `login`). |
| `backend/api/middlewares/rate_limit.py` | A chave de `RATE_LIMIT_LOGIN_REGISTRO` usa o registro. Passar a usar o identificador enviado (registro ou e-mail). |
| `backend/api/middlewares/jwt_middleware.py` | Sem mudança obrigatória. Ele já bloqueia o Professor com `deve_alterar_senha` (`TROCA_SENHA_PENDENTE`) e libera só a troca de senha. Conferir que a importação continua restrita ao "Processo pedagógico" (já está, na regra `POST /disciplinas/.*`). |
| `backend/api/services/usuario_service.py` (`alterar_senha`) | Já recusa uma nova senha igual à atual, o que impede manter o e-mail como senha. Sem mudança. |
| `backend/servidor.py` | Conferir que `Disciplina_service` recebe o `usuario_dao` (já recebe, por ser usado na busca de professores). |
| `backend/api/docs/Documentações de rotas/Disciplinas.md` e `Usuários.md` | Atualizar o formato da resposta de `/disciplinas/excel` e o login por e-mail. |
| `backend/tests/fakes.py`, `test_novas_funcionalidades.py`, `test_fluxos_api.py` | Fake do DAO com os métodos novos. Casos a cobrir: linha sem e-mail ignorada; e-mail repetido em várias turmas gera 1 usuário; usuário existente não tem a senha resetada; nome com "de"/"da" aceito; login por e-mail com a senha = e-mail funciona e cai em `TROCA_SENHA_PENDENTE`; planilha só com linhas inválidas retorna 400. |

### Frontend

| Arquivo | Mudança |
|---------|---------|
| `frontend/src/components/ImportarPlanilhas.vue` | Texto da etapa 2: deixar claro que as 5 colunas são obrigatórias e que os professores serão cadastrados automaticamente com senha inicial = e-mail. Trocar o `resumo()` para mostrar os professores criados e existentes, os vínculos e as linhas ignoradas. Trocar o bloco `avisos` ("Cadastre-os em Novo Usuário") por: lista dos **professores criados** (nome, e-mail, registro), com opção de copiar ou baixar CSV, e lista das **linhas ignoradas** com o motivo. |
| `frontend/src/views/GestaoUsuarios.vue` | No evento `@importado`, recarregar também a lista de usuários (hoje só chama `recarregarDisciplinas`), para os professores novos aparecerem sem F5. |
| `frontend/src/components/LoginFormulario.vue` | Opção A: label "Registro ou e-mail", `maxlength` 150, parar de remover os não dígitos e enviar `registro` (número) ou `email` conforme o conteúdo. |
| `frontend/src/stores/auth.js` | `login()` aceitar o identificador genérico. O fluxo de `deve_alterar_senha` → `TrocarSenhaView` já existe. |
| `frontend/src/views/TrocarSenhaView.vue` | Opcional: aviso de "sua senha inicial é o seu e-mail; defina uma nova". |
| `frontend/tests/auth.test.js`, `loginFormulario.test.js` e um teste da importação | Cobrir o login por e-mail e a renderização do relatório. |

### Segurança (registrar a decisão)
Usar o e-mail como senha inicial é previsível. O que já mitiga: a troca obrigatória antes de qualquer outra ação (JWT middleware) e o rate limit de login. Sugestão extra: desativar as contas importadas que não trocarem a senha em X dias.

---

## 5. Ícone (aba do navegador e barra lateral)

| # | Causa | Onde | Correção |
|---|-------|------|----------|
| 1 | **Favicon com caminho relativo.** `href="logo_univap.ico"` funciona em `/corretor/`, mas em `/corretor/provas/editor/123` o navegador busca `/corretor/provas/editor/logo_univap.ico`. O fallback de SPA devolve o `index.html` (HTML) no lugar da imagem. | `frontend/public/index.html` linha 7 | Usar `<%= BASE_URL %>logo_univap.ico`, que vira `/corretor/logo_univap.ico`. |
| 2 | **Barra lateral aponta para `public/`.** `src="public/logo_univap.ico"`, mas a pasta `public/` não existe como URL. O conteúdo dela é servido na raiz do `publicPath` (`/corretor/`). | `frontend/src/components/BarraLateral.vue` linha 10 | Usar `process.env.BASE_URL + 'logo_univap.ico'`, ou mover a imagem para `src/assets/` e importar (como o `LoginFormulario.vue` faz com `@/assets/univaplogo.png`). Importar pelo assets é o mais robusto, porque o webpack gera um nome com hash e o cache não atrapalha. |
| 3 | **O `.ico` é um PNG renomeado** (300×300 RGBA). Chrome e Firefox costumam aceitar, mas alguns navegadores e ferramentas não. | `frontend/public/logo_univap.ico` | Gerar um `.ico` real (16/32/48 px) e/ou declarar `<link rel="icon" type="image/png" href="<%= BASE_URL %>logo_univap.png">`, mais um `apple-touch-icon` de 180 px. |
| 4 | **Cache do favicon.** Os navegadores guardam o favicon por muito tempo. | — | Depois do deploy, versionar o link (`logo_univap.ico?v=2`) ou testar em aba anônima. |

**Nginx:** a configuração de `/corretor/` está correta para o dev server e não precisa mudar por causa do ícone.

**Observação de produção:** o PM2 roda `vue-cli-service serve` (servidor de desenvolvimento) na porta 3004. O ideal é fazer `npm run build` e servir o `dist/`. Atenção: o `frontend/RUN` sugere `pm2 serve ./dist 3004 --spa`, mas como o nginx repassa `/corretor/...` **sem rewrite**, o `pm2 serve` procuraria `dist/corretor/js/...` e quebraria a página. Se for migrar, faça o nginx servir o `dist` direto (`location /corretor/ { alias .../frontend/dist/; try_files $uri $uri/ /corretor/index.html; }`) ou adicione um rewrite. Essa mudança é opcional e separada.

---

## 6. Nginx (`/etc/nginx/sites-available/default`)

- Dentro de `location /corretor/api/`: adicionar `client_max_body_size 20m;` (causa #3).
- Opcional: adicionar `proxy_set_header X-Forwarded-Host $host;` ao bloco da API, por consistência com os outros blocos.
- O arquivo está em Windows-1252 (acentos dos comentários). Edite no servidor mantendo a codificação, ou remova os acentos. Depois: `sudo nginx -t && sudo systemctl reload nginx`.

---

## 7. Checklist de deploy

1. Versionar os arquivos hoje `??` e as mudanças pendentes (commit), ou garantir que eles cheguem ao servidor.
2. No servidor: `git pull` e `backend/.venv-correcao/bin/pip install -r backend/requirements.txt`.
3. Conferir `backend/.env`: `PORTA=3005`, `JWT_SECRET` fixo, `TRUSTED_PROXY_HOPS=1`.
4. Mongo: conferir se há e-mails duplicados em `usuarios` e só então criar os índices únicos (`email`, `registro`).
5. Frontend: `npm ci` (e `npm run build`, se migrar para o `dist`).
6. `pm2 restart corretor_api-principal corretor_frontend` e `pm2 save`.
7. Nginx: `client_max_body_size`, `nginx -t` e `reload`.
8. Teste: importar `alunos.csv` e depois `professores_disciplinas.csv`. O esperado é **22 professores criados** e as linhas sem e-mail listadas como ignoradas. Fazer login com um e-mail importado (senha = e-mail), ser forçado a trocar a senha e ver o ícone na aba e na barra lateral em uma rota interna (ex.: `/corretor/provas`).

---

## 8. Atenção: pasta `corretor/` duplicada

A raiz do repositório tem uma pasta `corretor/` (não versionada, criada hoje) com uma cópia do projeto. Nela já existe uma tentativa parcial desta funcionalidade: `_cadastrar_professores_da_planilha` no `disciplina_service.py` e o login por "Registro ou e-mail" no `LoginFormulario.vue`. Essa cópia diverge da árvore principal (`backend/`, `frontend/`). Defina qual das duas é a fonte da verdade antes de implementar, para não manter duas versões. A recomendação é implementar na árvore principal, usar a cópia só como referência e depois removê-la.
