const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { transformSync } = require('@babel/core');
const { parse } = require('@vue/compiler-sfc');

const filename = path.join(__dirname, '../src/components/LoginFormulario.vue');
const { descriptor } = parse(fs.readFileSync(filename, 'utf8'));
const moduleLogin = { exports: {} };
const code = transformSync(descriptor.script.content, {
  babelrc: false, configFile: false,
  plugins: ['@babel/plugin-transform-modules-commonjs'],
}).code;
vm.runInNewContext(code, {
  module: moduleLogin, exports: moduleLogin.exports,
  require: (name) => ({ '@/stores/auth': {}, 'vue-router': {} })[name],
});
const component = moduleLogin.exports.default;

test('digitar o identificador preserva letras antes do @, acentos e símbolos', () => {
  const state = component.data();
  for (const texto of ['maria.silva+teste@example.com', 'José _-!#%&()[]', '001234567890123']) {
    state.registro_usuario = '';
    for (const caractere of texto) {
      state.registro_usuario += caractere;
      const antes = state.registro_usuario;
      state.erroRegistro = 'Erro anterior';
      component.methods.limparErroRegistro.call(state);
      assert.equal(state.registro_usuario, antes);
      assert.equal(state.erroRegistro, '');
    }
  }
});

test('envia registro ou e-mail completos, removendo espaços apenas nas extremidades', async () => {
  for (const identificador of ['  maria.silva+teste@example.com  ', '  123456  ']) {
    const state = component.data();
    state.registro_usuario = identificador;
    state.senha_usuario = ' Senha123! ';
    const calls = [];
    state.authStore = { loading: false, login: async (...args) => {
      calls.push(args); return { success: true };
    } };
    state.router = { push: (destino) => calls.push(destino) };
    await component.methods.processarLogin.call(state);
    assert.deepEqual(calls, [[identificador.trim(), ' Senha123! '], '/provas']);
  }
});

test('identificador contendo apenas espaços não envia autenticação', async () => {
  const state = component.data();
  state.registro_usuario = '   ';
  state.authStore = { loading: false, login: () => assert.fail('Não deve enviar') };
  await component.methods.processarLogin.call(state);
  assert.equal(state.erroRegistro, 'Informe o registro ou e-mail.');
});
