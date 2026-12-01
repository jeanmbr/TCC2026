const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { transformSync } = require('@babel/core');
const { parse } = require('@vue/compiler-sfc');

function load(source, mocks) {
  const mod = { exports: {} };
  const code = transformSync(source, { babelrc: false, configFile: false,
    plugins: ['@babel/plugin-transform-modules-commonjs'] }).code;
  vm.runInNewContext(code, { module: mod, exports: mod.exports, require: (name) => mocks[name] || {} });
  return mod.exports;
}

function context() {
  const calls = [];
  let enviar = async (tipo, frase) => { calls.push([tipo, frase]); return { excluidos: 2 }; };
  const { descriptor } = parse(fs.readFileSync(path.join(__dirname, '../src/views/GestaoUsuarios.vue'), 'utf8'));
  const component = load(descriptor.script.content, { '@/services/exclusoes': {
    excluirTodosProfessores: (frase) => enviar('professores', frase),
    excluirTodosAlunos: (frase) => enviar('alunos', frase),
  } }).default;
  const state = component.data();
  state.authStore = { isProcessoPedagogico: true };
  state.usersStore = { users: [{ role: 'Professor' }, { role: 'Processo pedagógico' }, { role: 'Professor', ativo: false }] };
  Object.entries(component.methods).forEach(([name, method]) => { state[name] = method.bind(state); });
  for (const name of ['ocupadoUsuario', 'bloquearExclusaoMassa', 'fraseExclusaoMassa', 'podeExcluirMassa']) {
    Object.defineProperty(state, name, { get: () => component.computed[name].call(state) });
  }
  return { state, calls, setEnviar: (handler) => { enviar = handler; } };
}

test('abrir e cancelar a confirmação não executa exclusão', async () => {
  const { state, calls } = context();
  state.abrirExclusaoMassa('professores');
  assert.equal(state.fraseExclusaoMassa, 'EXCLUIR PROFESSORES');
  assert.equal(state.podeExcluirMassa, false);
  await state.executarExclusaoMassa();
  state.confirmacaoExclusaoMassa = 'EXCLUIR PROFESSORES';
  state.fecharExclusaoMassa();
  assert.equal(state.tipoExclusaoMassa, '');
  assert.equal(state.confirmacaoExclusaoMassa, '');
  assert.equal(calls.length, 0);
});

test('frase de outro grupo e perfil Professor não autorizam a ação', async () => {
  const { state, calls } = context();
  state.abrirExclusaoMassa('alunos');
  state.confirmacaoExclusaoMassa = 'EXCLUIR PROFESSORES';
  await state.executarExclusaoMassa();
  assert.equal(state.podeExcluirMassa, false);
  state.confirmacaoExclusaoMassa = 'EXCLUIR ALUNOS';
  state.authStore.isProcessoPedagogico = false;
  await state.executarExclusaoMassa();
  assert.equal(calls.length, 0);
});

for (const tipo of ['professores', 'alunos']) {
  test(`exclui ${tipo} somente após a confirmação correspondente`, async () => {
    const { state, calls } = context();
    state.abrirExclusaoMassa(tipo);
    state.confirmacaoExclusaoMassa = state.fraseExclusaoMassa;
    assert.equal(state.podeExcluirMassa, true);
    await state.executarExclusaoMassa();
    assert.deepEqual(calls, [[tipo, `EXCLUIR ${tipo.toUpperCase()}`]]);
    assert.equal(state.tipoExclusaoMassa, '');
    assert.match(state.sucessoExclusaoMassa, /2 .* excluídos permanentemente/);
    assert.equal(state.usersStore.users.filter((user) => user.role === 'Processo pedagógico').length, 1);
    assert.equal(state.usersStore.users.length, tipo === 'professores' ? 1 : 3);
  });
}

test('bloqueia cliques repetidos, cancelamento e troca de grupo durante a exclusão', async () => {
  const { state, setEnviar } = context();
  let finish;
  let calls = 0;
  setEnviar(() => { calls++; return new Promise((resolve) => { finish = resolve; }); });
  state.abrirExclusaoMassa('alunos');
  state.confirmacaoExclusaoMassa = state.fraseExclusaoMassa;
  const pending = state.executarExclusaoMassa();
  await state.executarExclusaoMassa();
  state.fecharExclusaoMassa();
  state.abrirExclusaoMassa('professores');
  assert.equal(state.tipoExclusaoMassa, 'alunos');
  assert.equal(state.excluindoEmMassa, true);
  assert.equal(calls, 1);
  finish({ excluidos: 2 });
  await pending;
  assert.equal(state.excluindoEmMassa, false);
});

test('falha da API mantém a confirmação aberta e não anuncia sucesso', async () => {
  const { state, setEnviar } = context();
  setEnviar(async () => { throw new Error('Falha na exclusão'); });
  state.abrirExclusaoMassa('professores');
  state.confirmacaoExclusaoMassa = state.fraseExclusaoMassa;
  await state.executarExclusaoMassa();
  assert.equal(state.erroExclusaoMassa, 'Falha na exclusão');
  assert.equal(state.sucessoExclusaoMassa, '');
  assert.equal(state.tipoExclusaoMassa, 'professores');
  assert.equal(state.usersStore.users.length, 3);
});

test('serviços enviam DELETE com confirmação explícita no corpo', async () => {
  const calls = [];
  const service = load(fs.readFileSync(path.join(__dirname, '../src/services/exclusoes.js'), 'utf8'), {
    './api': { api: async (...args) => calls.push(args) },
  });
  await service.excluirTodosProfessores('EXCLUIR PROFESSORES');
  await service.excluirTodosAlunos('EXCLUIR ALUNOS');
  assert.equal(calls[0][0], '/usuarios/professores/todos');
  assert.equal(calls[1][0], '/alunos/todos');
  assert.equal(calls[0][1].method, 'DELETE');
  assert.equal(calls[0][1].body.confirmacao, 'EXCLUIR PROFESSORES');
  assert.equal(calls[1][1].body.confirmacao, 'EXCLUIR ALUNOS');
});
