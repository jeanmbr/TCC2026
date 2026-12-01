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
  vm.runInNewContext(code, { module: mod, exports: mod.exports,
    require: (name) => mocks[name] || {}, window: { $modal: { abrir() {} } } });
  return mod.exports;
}
const file = path.join(__dirname, '../src/views/GestaoUsuarios.vue');
const { descriptor } = parse(fs.readFileSync(file, 'utf8'));
const component = load(descriptor.script.content, {}).default;

function context(registro = 123) {
  const state = component.data();
  Object.entries(component.methods).forEach(([name, method]) => { state[name] = method.bind(state); });
  for (const name of ['ocupadoUsuario', 'podeRedefinirSenha']) {
    Object.defineProperty(state, name, { get: () => component.computed[name].call(state) });
  }
  state.authStore = { isProcessoPedagogico: true, user: { registro: 1 } };
  state.calls = [];
  state.usersStore = { resetarSenha: async (...args) => { state.calls.push(args); },
    updateUser: () => assert.fail('Redefinição não deve salvar o cadastro'),
    createUser: () => assert.fail('Redefinição não deve criar usuário') };
  state.abrirModalEditar({ registro, email: 'ana+docente@example.com', nome: 'Ana Silva', role: 'Professor', ativo: true });
  state.novaSenhaProfessor = 'Nova123!';
  state.confirmacaoSenhaProfessor = 'Nova123!';
  state.senhaProcesso = 'Processo123!';
  return state;
}

test('redefinição disponível apenas na edição de professor pelo Processo', () => {
  const state = context();
  assert.equal(state.podeRedefinirSenha, true);
  state.authStore.isProcessoPedagogico = false;
  assert.equal(state.podeRedefinirSenha, false);
  state.authStore.isProcessoPedagogico = true;
  state.usuarioEdicao.role = 'Processo pedagógico';
  assert.equal(state.podeRedefinirSenha, false);
  state.abrirModalCriar();
  assert.equal(state.podeRedefinirSenha, false);
  assert.equal(state.senhaProcesso, '');
});

test('confirmação divergente e credenciais vazias não enviam redefinição', async () => {
  const state = context();
  state.confirmacaoSenhaProfessor = 'Outra123!';
  await state.redefinirSenhaProfessor();
  assert.match(state.erroRedefinicao, /não confere/);
  state.senhaProcesso = '';
  await state.redefinirSenhaProfessor();
  assert.match(state.erroRedefinicao, /Informe/);
  assert.equal(state.calls.length, 0);
});

for (const registro of [123, null]) {
  test(`redefine por ${registro === null ? 'e-mail' : 'registro'}, limpa senhas e mantém edição aberta`, async () => {
    const state = context(registro);
    state.formUsuario.email = 'email-ainda-nao-salvo@example.com';
    await state.redefinirSenhaProfessor();
    assert.equal(state.calls[0][0], registro ?? 'ana+docente@example.com');
    assert.equal(state.calls[0][1], 'Nova123!');
    assert.equal(state.calls[0][2].registro, 1);
    assert.equal(state.calls[0][2].senha, 'Processo123!');
    assert.equal(state.novaSenhaProfessor, '');
    assert.equal(state.confirmacaoSenhaProfessor, '');
    assert.equal(state.senhaProcesso, '');
    assert.equal(state.modalUsuarioAberto, true);
    assert.equal(state.formUsuario.deve_alterar_senha, true);
    assert.match(state.sucessoRedefinicao, /Senha redefinida/);
  });
}

test('bloqueia envio repetido, salvar e fechar enquanto a redefinição está em andamento', async () => {
  const state = context();
  let finish;
  const result = new Promise((resolve) => { finish = resolve; });
  let calls = 0;
  state.usersStore.resetarSenha = () => { calls++; return result; };
  const pending = state.redefinirSenhaProfessor();
  assert.equal(state.ocupadoUsuario, true);
  state.fecharModalUsuario();
  assert.equal(state.modalUsuarioAberto, true);
  await state.redefinirSenhaProfessor();
  await state.salvarUsuario();
  assert.equal(calls, 1);
  finish({});
  await pending;
  assert.equal(state.ocupadoUsuario, false);
});

test('erro da API aparece na edição e fechar limpa os dados sensíveis', async () => {
  const state = context();
  state.usersStore.resetarSenha = async () => { throw new Error('Usuário ou senha inválidos'); };
  await state.redefinirSenhaProfessor();
  assert.equal(state.erroRedefinicao, 'Usuário ou senha inválidos');
  assert.equal(state.sucessoRedefinicao, '');
  assert.equal(state.senhaProcesso, '');
  state.fecharModalUsuario();
  assert.equal(state.novaSenhaProfessor, '');
  assert.equal(state.confirmacaoSenhaProfessor, '');
});

test('serviço envia nova senha e credenciais do Processo no endpoint existente', async () => {
  const calls = [];
  const service = load(fs.readFileSync(path.join(__dirname, '../src/services/usuarios.js'), 'utf8'), {
    './api': { api: async (...args) => calls.push(args) },
  });
  await service.redefinirSenhaProfessor('ana+docente@example.com', 'Nova123!', { registro: 1, senha: 'Processo123!' });
  assert.equal(calls[0][0], '/usuarios/ana%2Bdocente%40example.com/alterar-senha');
  assert.equal(calls[0][1].method, 'PATCH');
  assert.equal(calls[0][1].body.usuario.solicitante.registro, 1);
  assert.equal(calls[0][1].body.usuario.nova_senha, 'Nova123!');
});
