<template>
  <div ref="raiz" class="campo-busca" @focusout="aoSairDoCampo">
    <input :id="id" ref="entrada" v-model="texto" type="text" role="combobox" autocomplete="off"
      :aria-expanded="aberta ? 'true' : 'false'" :aria-controls="`${id}-lista`" aria-autocomplete="list"
      :aria-activedescendant="aberta && filtradas[ativa] ? `${id}-opcao-${ativa}` : undefined"
      :placeholder="placeholder" :disabled="disabled" :required="required && !modelValue"
      @focus="abrir" @click="abrir" @input="digitar" @keydown="teclar" />
    <ul v-show="aberta" :id="`${id}-lista`" class="campo-busca-lista" role="listbox">
      <li v-for="(opcao, indice) in filtradas" :id="`${id}-opcao-${indice}`" :key="opcao.valor" role="option"
        :aria-selected="indice === ativa ? 'true' : 'false'" :class="{ ativa: indice === ativa }"
        @mousedown.prevent="escolher(opcao)" @mouseenter="ativa = indice">
        <span>{{ opcao.rotulo }}</span>
        <small v-if="opcao.detalhe">{{ opcao.detalhe }}</small>
      </li>
      <li v-if="!filtradas.length" class="vazio" role="presentation">{{ textoVazio }}</li>
    </ul>
  </div>
</template>

<script>
import { filtrarPorPrefixo } from "@/utils/busca";

// Caixa de texto com lista de sugestões: mostra só as opções que começam com o que foi digitado.
export default {
  name: "CampoBusca",
  props: {
    id: { type: String, required: true },
    // Valor da opção escolhida ("" quando nada foi escolhido).
    modelValue: { type: [String, Number], default: "" },
    // [{ valor, rotulo, detalhe?, termos?: [textos usados na busca] }]
    opcoes: { type: Array, default: () => [] },
    placeholder: { type: String, default: "" },
    disabled: { type: Boolean, default: false },
    required: { type: Boolean, default: false },
    // Para escolha múltipla (turmas): limpa o texto após cada escolha.
    limparAoEscolher: { type: Boolean, default: false },
    textoVazio: { type: String, default: "Nenhum resultado começa com o texto digitado." },
  },
  emits: ["update:modelValue", "escolher"],
  data: () => ({ texto: "", aberta: false, ativa: 0 }),
  computed: {
    filtradas() {
      return filtrarPorPrefixo(this.opcoes, this.texto);
    },
    selecionada() {
      return this.opcoes.find((opcao) => opcao.valor === this.modelValue) || null;
    },
  },
  watch: {
    // Escolha feita de fora (ex.: professor preenchido pela matéria) atualiza o texto;
    // limpar a escolha de fora apaga o texto só se ele ainda for o rótulo antigo.
    modelValue: {
      immediate: true,
      handler(novo, antigo) {
        if (this.limparAoEscolher) return;
        const rotulo = (valor) => this.opcoes.find((opcao) => opcao.valor === valor)?.rotulo;
        if (novo !== "" && novo !== null && novo !== undefined) this.texto = rotulo(novo) ?? this.texto;
        else if (antigo !== undefined && this.texto === rotulo(antigo)) this.texto = "";
      },
    },
    opcoes() {
      if (!this.limparAoEscolher && this.selecionada) this.texto = this.selecionada.rotulo;
    },
  },
  methods: {
    abrir() {
      if (this.disabled) return;
      this.aberta = true;
      this.ativa = 0;
    },
    digitar() {
      this.abrir();
      // Ao editar o texto, a escolha anterior deixa de valer até escolher de novo.
      if (!this.limparAoEscolher && this.modelValue !== "" && this.texto !== this.selecionada?.rotulo) {
        this.$emit("update:modelValue", "");
      }
    },
    escolher(opcao) {
      if (!opcao) return;
      this.$emit("escolher", opcao);
      if (this.limparAoEscolher) {
        this.texto = "";
      } else {
        this.texto = opcao.rotulo;
        this.$emit("update:modelValue", opcao.valor);
      }
      this.aberta = false;
    },
    teclar(evento) {
      if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
        evento.preventDefault();
        if (!this.aberta) return this.abrir();
        const total = this.filtradas.length;
        if (total) this.ativa = (this.ativa + (evento.key === "ArrowDown" ? 1 : -1) + total) % total;
      } else if (evento.key === "Enter") {
        if (this.aberta && this.filtradas.length) {
          evento.preventDefault();
          this.escolher(this.filtradas[this.ativa] || this.filtradas[0]);
        }
      } else if (evento.key === "Escape") {
        this.aberta = false;
      }
    },
    aoSairDoCampo(evento) {
      if (this.$refs.raiz?.contains(evento.relatedTarget)) return;
      this.aberta = false;
      // Texto digitado que corresponde exatamente a uma única opção é aceito ao sair.
      if (!this.limparAoEscolher && !this.modelValue && this.texto) {
        const exatas = this.filtradas.filter((opcao) => opcao.rotulo.toLowerCase() === this.texto.trim().toLowerCase());
        if (exatas.length === 1) this.escolher(exatas[0]);
      }
    },
  },
};
</script>

<style scoped>
.campo-busca { position: relative; }
.campo-busca input { width: 100%; box-sizing: border-box; }
.campo-busca-lista {
  position: absolute; z-index: 20; left: 0; right: 0; top: calc(100% + 2px);
  max-height: 220px; overflow-y: auto; margin: 0; padding: 4px 0; list-style: none;
  background: white; border: 1px solid #ccc; border-radius: 8px; box-shadow: 0 8px 20px rgba(0, 0, 0, .15);
}
.campo-busca-lista li { display: flex; flex-direction: column; gap: 2px; padding: 8px 12px; cursor: pointer; font-size: 14px; overflow-wrap: anywhere; }
.campo-busca-lista li small { color: #777; font-size: 12px; }
.campo-busca-lista li.ativa { background: #eef5fc; color: #00488b; }
.campo-busca-lista li.vazio { cursor: default; color: #888; font-style: italic; }
:global(.tema-escuro) .campo-busca-lista { background: #1f1f1f; border-color: #404040; }
:global(.tema-escuro) .campo-busca-lista li.ativa { background: #20364c; color: #8ac4ff; }
</style>
