const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { transformSync } = require('@babel/core');

function load(file, mocks = {}, globals = {}) {
  const mod = { exports: {} };
  const source = fs.readFileSync(path.join(__dirname, '../src', file), 'utf8');
  const code = transformSync(source, { babelrc: false, configFile: false,
    plugins: ['@babel/plugin-transform-modules-commonjs'] }).code;
  vm.runInNewContext(code, { module: mod, exports: mod.exports,
    require: (name) => mocks[name] || require(name), ...globals });
  return mod.exports;
}

test('professores sem registro são distinguidos pelo e-mail', () => {
  const { mesmoProfessor, identificadorProfessor } = load('utils/identidadeProfessor.js');
  const ana = { registro: null, email: 'ana@example.com' };
  const bruno = { registro: null, email: 'bruno@example.com' };
  assert.equal(mesmoProfessor(ana, bruno), false);
  assert.equal(mesmoProfessor(ana, { email: 'ANA@example.com' }), true);
  assert.equal(mesmoProfessor({ registro: null }, { registro: null }), false);
  assert.equal(identificadorProfessor(ana), 'ana@example.com');
  assert.equal(identificadorProfessor({ registro: 123 }), 123);
});

test('sessão sem registro permite login, restauração e troca de senha por e-mail', async () => {
  const usuario = { registro: null, nome: 'Ana Silva', email: 'ana@example.com',
    role: 'Professor', deve_alterar_senha: true };
  const storage = new Map([['tcc.usuario', JSON.stringify(usuario)]]);
  const chamadas = [];
  const store = load('stores/auth.js', {
    pinia: { defineStore: (_, options) => options },
    '@/services/usuarios': {
      autenticarUsuario: async () => ({ usuario, token: 'token-login', expira_em: 123 }),
      alterarSenha: async (...args) => { chamadas.push(args); return { usuario: { token: 'token-novo', expira_em: 456 } }; },
    },
    '@/services/sessao': { sessaoValida: () => true, limparSessao: () => {},
      salvarSessao: (...args) => chamadas.push(args) },
  }, { sessionStorage: { getItem: (key) => storage.get(key), setItem: (key, value) => storage.set(key, value) } }).useAuthStore;
  const state = store.state();
  assert.equal(state.user.email, usuario.email);
  assert.equal(state.user.registro, null);
  assert.equal((await store.actions.login.call(state, usuario.email, usuario.email)).success, true);
  assert.equal((await store.actions.trocarSenha.call(state, usuario.email, 'Nova123!')).success, true);
  assert.equal(chamadas[1][0], usuario.email);
  assert.equal(state.user.registro, null);
  assert.equal(state.user.deve_alterar_senha, false);
});
