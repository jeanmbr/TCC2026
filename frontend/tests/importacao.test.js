const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { transformSync } = require('@babel/core');
const { parse, compileTemplate } = require('@vue/compiler-sfc');
const { createSSRApp } = require('vue');
const { renderToString } = require('@vue/server-renderer');

const filename = path.join(__dirname, '../src/components/ImportarPlanilhas.vue');
const { descriptor } = parse(fs.readFileSync(filename, 'utf8'));
function loadModule(source) {
  const module = { exports: {} };
  const code = transformSync(source, {
    babelrc: false, configFile: false,
    plugins: ['@babel/plugin-transform-modules-commonjs'],
  }).code;
  vm.runInNewContext(code, {
    module, exports: module.exports,
    require: (name) => name === '@/services/importacao' ? {
      EXTENSOES_PLANILHA: ['.xlsx', '.csv'],
      importarAlunos() {}, importarDisciplinas() {},
      planilhaValida: (file) => /\.(xlsx|csv)$/i.test(file?.name || ''),
    } : require(name),
  });
  return module.exports;
}
const component = loadModule(descriptor.script.content).default;
const compiled = compileTemplate({
  source: descriptor.template.content, filename, id: 'test-importacao', ssr: true, ssrCssVars: [],
});
assert.deepEqual(compiled.errors, []);
component.ssrRender = loadModule(compiled.code).ssrRender;
const html = ({ etapas, arquivos, mensagens, enviando }) => renderToString(createSSRApp({
  ...component, data: () => ({ etapas, arquivos, mensagens, enviando }),
}));
const input = (markup, id) => markup.match(new RegExp(`<input[^>]*id="arquivo-${id}"[^>]*>`))[0];
const disabled = (tag) => /\sdisabled(?:[\s=>]|$)/.test(tag);
function context() {
  const state = component.data();
  state.resumo = component.methods.resumo;
  state.$emit = () => {};
  return state;
}

test('modal ocioso permite escolher planilhas e fechar; importar exige arquivo', async () => {
  const markup = await html(component.data());
  for (const id of ['alunos', 'disciplinas']) {
    assert.equal(disabled(input(markup, id)), false, `${id} deve permitir selecionar arquivo`);
  }
  for (const button of markup.matchAll(/<button[^>]*>[\s\S]*?<\/button>/g)) {
    if (button[0].includes('Fechar') || button[0].includes('&times;')) {
      assert.equal(disabled(button[0]), false, 'Fechar deve estar habilitado');
    } else if (button[0].includes('Importar')) {
      assert.equal(disabled(button[0]), true, 'Importar deve aguardar arquivo');
    }
  }
});

for (const success of [true, false]) {
  test(`bloqueia durante o envio e libera apos ${success ? 'sucesso' : 'erro'}`, async () => {
    const state = context();
    state.arquivos.disciplinas = { name: 'professores.xlsx' };
    let finish;
    const result = new Promise((resolve, reject) => { finish = success ? resolve : reject; });
    let calls = 0;
    const etapa = { id: 'disciplinas', enviar: () => { calls++; return result; } };
    const pending = component.methods.importar.call(state, etapa);
    assert.equal(state.enviando, 'disciplinas');
    const sending = await html(state);
    assert.equal(disabled(input(sending, 'alunos')), true);
    assert.equal(disabled(input(sending, 'disciplinas')), true);
    await component.methods.importar.call(state, etapa);
    assert.equal(calls, 1, 'nao pode enviar duas importacoes simultaneas');
    finish(success ? { importacao: { processadas: 3, criadas: 3, atualizadas: 0, turmas: 1 } }
                   : new Error('Falha de teste'));
    await pending;
    const finished = await html(state);
    assert.equal(disabled(input(finished, 'disciplinas')), false, 'deve permitir nova tentativa');
    assert.ok(state.mensagens.disciplinas[success ? 'sucesso' : 'erro']);
  });
}
