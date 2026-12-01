# Relatório: importação de professores

## Resultado

Erro reproduzido e corrigido em 26/11/2026, no sistema local em `http://localhost:3004/corretor/usuarios`, com a sessão de Processo Pedagógico já aberta. Após a correção, a importação pela interface criou três professores fictícios e três vínculos de disciplinas. A reimportação do mesmo arquivo não duplicou os registros. A API respondeu HTTP 200 nas duas solicitações.

## Reprodução e causa

1. Abrir **Gestão de Usuários → Importar planilhas**.
2. Tentar selecionar o arquivo na etapa **Matérias, turmas e professores**.
3. O campo **Escolher arquivo** aparece desabilitado, assim como os dois botões **Fechar**, mesmo sem nenhum envio em andamento. O problema também afeta a seleção da planilha de alunos.

A inspeção da página confirmou `disabled=""` e `isEnabled() === false` no campo `#arquivo-disciplinas`. O bloqueio ocorre no frontend, antes de qualquer envio de planilha para a API.

Em `frontend/src/components/ImportarPlanilhas.vue`, `enviando` identifica a etapa em andamento (`"alunos"` ou `"disciplinas"`) e vale `""` quando o modal está ocioso. Esse estado era usado diretamente em `:disabled="enviando"`. No Vue, a string vazia ativa um atributo booleano. Portanto, o estado ocioso gerava `disabled`, bloqueando a escolha do arquivo e o fechamento do modal. O mesmo bloqueio voltaria após o `finally` de um envio, tanto em caso de sucesso quanto de erro.

Não foi necessário alterar o leitor de Excel, a API, o MongoDB ou os requisitos para corrigir esse erro.

## Correção

Foi adicionada a propriedade computada `importando`, que retorna `Boolean(this.enviando)`. Os campos de arquivo e botões agora recebem esse booleano. O identificador da etapa permanece disponível para mostrar **Importando...** e impedir envios simultâneos.

Comportamento resultante:

- Modal ocioso: permite escolher arquivos e fechar; importar ainda exige um arquivo selecionado.
- Envio em andamento: bloqueia os campos, o fechamento e um segundo envio.
- Envio concluído ou recusado: libera novamente os controles.

## Planilha e verificação pela interface

Arquivo: [professores_teste.xlsx](testes-importacao/professores_teste.xlsx), aba **Professores**. O cabeçalho segue o formato existente: `TURMA`, `DISCIPLINA`, `NOME_DISCIPLINA`, `NOME_DOCENTE`, `E_MAIL`.

Foram usados exclusivamente nomes fictícios e e-mails em `example.com`, com a turma `TESTE-IMPORT-26` e códigos de disciplina próprios do teste.

| Verificação | Resultado observado |
| --- | --- |
| Seleção do XLSX | Arquivo escolhido pela interface após a correção |
| Primeiro envio | HTTP 200; 3 professores e 3 vínculos novos |
| Lista de professores | Contagem passou de 6 para 9 |
| Segundo envio do mesmo XLSX | HTTP 200; 0 professores e 0 vínculos novos; 3 professores já existentes |
| Controles durante o envio | Desabilitados somente enquanto a solicitação estava pendente |
| Fechar após o envio | Modal fechado normalmente |

O aviso de uma turma sem alunos é esperado: este teste importou somente professores e disciplinas, sem uma planilha de alunos.

Os três professores permanecem no banco configurado, para permitir a conferência:

| Registro | Nome | Código da disciplina |
| --- | --- | --- |
| 900000 | Ana Teste Importação | TESTEIMP26-MAT |
| 900001 | Bruno Teste Importação | TESTEIMP26-FIS |
| 900002 | Carla Teste Importação | TESTEIMP26-POR |

## Testes automatizados

Em `frontend/tests/importacao.test.js`, três testes compilam o componente Vue real e verificam o HTML renderizado, além do método assíncrono de importação: estado ocioso, conclusão com sucesso e conclusão com erro. Todos os três falharam antes da correção, reproduzindo o atributo `disabled` indevido, e passaram depois dela. O teste de envio também impede uma segunda solicitação simultânea.

Validações executadas:

```text
cd frontend
npm test
node node_modules/eslint/bin/eslint.js src/components/ImportarPlanilhas.vue tests/importacao.test.js

cd ../backend
.venv-correcao/Scripts/python.exe -m unittest tests.test_novas_funcionalidades.ImportacaoPlanilhasTest -v
```

Resultado: **3 testes de frontend e 6 testes existentes de importação do backend passaram; ESLint sem erros nos arquivos alterados.** O backend foi validado sem modificações. A suíte simula a falha de envio; não foi provocada uma indisponibilidade real do servidor.

## Evidências

- [Modal bloqueado antes da correção](testes-importacao/antes.jpg).
- [Primeira importação com três professores criados](testes-importacao/depois-primeira-importacao.jpg).
- [Reimportação sem duplicação](testes-importacao/depois-reimportacao.jpg).
- Registro local das solicitações: `logs/local/20261126-002902-2036/api.log`, com dois `POST /api/v1/disciplinas/excel` retornando HTTP 200.

A verificação cobre o bloqueio reproduzido e a importação/reimportação desse XLSX. Não foram exercitados todos os formatos aceitos pela interface nem o primeiro login dos professores gerados.
