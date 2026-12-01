<template>
  <div class="modal-overlay" @click.self="fechar">
    <div class="modal-container" role="dialog" aria-modal="true" aria-labelledby="titulo-importar">
      <div class="modal-header">
        <h3 id="titulo-importar">Importar turmas, matérias e alunos</h3>
        <button type="button" class="modal-close" :disabled="importando" aria-label="Fechar" @click="fechar">&times;</button>
      </div>

      <div class="modal-body">
        <p class="info-text">
          Aceita planilhas Excel ou CSV ({{ extensoes }}). Importe primeiro os alunos: a lista de cada turma
          é usada ao vincular as matérias. A planilha de alunos substitui toda a base anterior:
          alunos ausentes do arquivo serão removidos. A planilha inteira precisa ser válida para efetuar a troca.
          Professores e matérias são importados por diferenças: novos cadastros são acrescentados,
          nomes e vínculos são atualizados e os docentes ausentes permanecem cadastrados.
          A exclusão de professores é feita manualmente pelo Processo pedagógico.
          REGISTRO_DOCENTE é opcional e aceita números. Sem ele, o professor é cadastrado sem registro e acessa pelo e-mail.
          Os demais campos são obrigatórios e as linhas incompletas ou com registros conflitantes são ignoradas.
        </p>

        <section v-for="etapa in etapas" :key="etapa.id" class="etapa">
          <h4>{{ etapa.titulo }}</h4>
          <p class="colunas">Colunas: <code>{{ etapa.colunas }}</code></p>
          <div class="linha-arquivo">
            <input :id="`arquivo-${etapa.id}`" type="file" :accept="extensoes" :disabled="importando"
              @change="escolher(etapa.id, $event)" />
            <button type="button" class="btn-importar" :disabled="importando || !arquivos[etapa.id]" @click="importar(etapa)">
              {{ enviando === etapa.id ? "Importando..." : "Importar" }}
            </button>
          </div>
          <p v-if="mensagens[etapa.id]?.erro" class="mensagem-erro" role="alert">{{ mensagens[etapa.id].erro }}</p>
          <ul v-if="mensagens[etapa.id]?.detalhes?.length" class="lista-erros">
            <li v-for="(linha, indice) in mensagens[etapa.id].detalhes" :key="indice">{{ linha }}</li>
          </ul>
          <p v-if="mensagens[etapa.id]?.sucesso" class="mensagem-sucesso" role="status">{{ mensagens[etapa.id].sucesso }}</p>
          <details v-if="mensagens[etapa.id]?.criados?.length" class="avisos criados" open>
            <summary>{{ mensagens[etapa.id].criados.length }} professor(es) cadastrado(s) automaticamente</summary>
            <p class="info-text">
              Cargo: Professor. Login pelo e-mail (ou pelo registro abaixo) e senha inicial igual ao e-mail;
              a troca de senha é obrigatória no primeiro acesso.
            </p>
            <button type="button" class="btn-baixar" @click="baixarCriados(mensagens[etapa.id].criados)">Baixar lista (CSV)</button>
            <table class="tabela-criados">
              <thead><tr><th>Registro</th><th>Nome</th><th>E-mail</th></tr></thead>
              <tbody>
                <tr v-for="professor in mensagens[etapa.id].criados" :key="professor.email">
                  <td>{{ professor.registro ?? 'Não informado' }}</td><td>{{ professor.nome }}</td><td>{{ professor.email }}</td>
                </tr>
              </tbody>
            </table>
          </details>
          <details v-if="mensagens[etapa.id]?.ignoradas?.length" class="avisos">
            <summary>{{ mensagens[etapa.id].totalIgnoradas }} linha(s) com campo faltando ou inválido não foram incluídas</summary>
            <ul>
              <li v-for="item in mensagens[etapa.id].ignoradas" :key="item.linha">Linha {{ item.linha }}: {{ item.motivo }}</li>
            </ul>
            <p v-if="mensagens[etapa.id].totalIgnoradas > mensagens[etapa.id].ignoradas.length" class="info-text">
              Mostrando {{ mensagens[etapa.id].ignoradas.length }} de {{ mensagens[etapa.id].totalIgnoradas }}.
            </p>
          </details>
        </section>
      </div>

      <div class="modal-footer">
        <button type="button" class="btn-fechar" :disabled="importando" @click="fechar">Fechar</button>
      </div>
    </div>
  </div>
</template>

<script>
import { EXTENSOES_PLANILHA, importarAlunos, importarDisciplinas, planilhaValida } from "@/services/importacao";

const ETAPAS = [
  { id: "alunos", titulo: "1. Alunos e turmas", colunas: "ALUNO, NOME_ALUNO, TURMA_PREF, SERIE, SIT, ALUNO_EMAIL, LEGAL_EMAIL", enviar: importarAlunos },
  { id: "disciplinas", titulo: "2. Matérias, turmas e professores", colunas: "TURMA; DISCIPLINA; NOME_DISCIPLINA; REGISTRO_DOCENTE; NOME_DOCENTE; E_MAIL", enviar: importarDisciplinas },
];

export default {
  name: "ImportarPlanilhas",
  emits: ["fechar", "importado"],
  data: () => ({ etapas: ETAPAS, arquivos: {}, mensagens: {}, enviando: "" }),
  computed: {
    extensoes: () => EXTENSOES_PLANILHA.join(", "),
    // Em atributos booleanos do Vue, a string vazia tambem significa habilitar o atributo.
    importando() { return Boolean(this.enviando); },
  },
  methods: {
    escolher(id, evento) {
      const arquivo = evento.target.files?.[0] || null;
      this.mensagens = { ...this.mensagens, [id]: null };
      if (arquivo && !planilhaValida(arquivo)) {
        this.arquivos = { ...this.arquivos, [id]: null };
        this.mensagens = { ...this.mensagens, [id]: { erro: `Formato não suportado. Use ${this.extensoes}.` } };
        evento.target.value = "";
        return;
      }
      this.arquivos = { ...this.arquivos, [id]: arquivo };
    },
    resumo(id, dados) {
      const r = dados.importacao || {};
      if (id === "alunos") {
        if (r.modo === "substituicao") {
          return `Base de alunos substituída: ${r.processados} alunos em ${r.turmas?.length ?? 0} turmas. A base anterior tinha ${r.anteriores} alunos.`;
        }
        return `${r.processados} alunos processados (${r.criados} novos, ${r.atualizados} atualizados) em ${r.turmas?.length ?? 0} turmas.`;
      }
      const semAlunos = r.turmas_sem_alunos?.length ? ` ${r.turmas_sem_alunos.length} turma(s) ainda sem alunos.` : "";
      return `${r.processadas} vínculos matéria/turma processados (${r.criadas} novos, ${r.atualizadas} atualizados) em ${r.turmas} turmas. `
        + `Professores: ${r.professores_criados?.length ?? 0} cadastrados, ${r.professores_existentes ?? 0} já existiam (${r.professores_atualizados ?? 0} atualizados). Nenhum docente removido.`
        + `${r.total_linhas_ignoradas ? ` ${r.total_linhas_ignoradas} linha(s) ignorada(s).` : ""}${semAlunos}`;
    },
    async importar(etapa) {
      const arquivo = this.arquivos[etapa.id];
      if (!arquivo || this.enviando) return;
      this.enviando = etapa.id;
      try {
        const dados = await etapa.enviar(arquivo);
        this.mensagens = { ...this.mensagens, [etapa.id]: {
          sucesso: this.resumo(etapa.id, dados),
          criados: dados.importacao?.professores_criados || [],
          ignoradas: dados.importacao?.linhas_ignoradas || [],
          totalIgnoradas: dados.importacao?.total_linhas_ignoradas || 0,
        } };
        this.$emit("importado", etapa.id);
      } catch (error) {
        const detalhes = Array.isArray(error.details?.erros) ? error.details.erros : [];
        const total = error.details?.total_erros;
        const texto = typeof error.details === "string" ? error.details : error.details?.mensagem;
        this.mensagens = { ...this.mensagens, [etapa.id]: {
          erro: `${error.message}${texto ? `: ${texto}` : ""}${total > detalhes.length ? ` (mostrando ${detalhes.length} de ${total})` : ""}`,
          detalhes,
        } };
      } finally {
        this.enviando = "";
      }
    },
    baixarCriados(criados) {
      const celula = (valor) => `"${String(valor ?? "").replace(/"/g, '""')}"`;
      const linhas = [["REGISTRO_DOCENTE", "NOME_DOCENTE", "E_MAIL"], ...criados.map((p) => [p.registro, p.nome, p.email])];
      const conteudo = "\ufeff" + linhas.map((linha) => linha.map(celula).join(";")).join("\r\n");
      const url = URL.createObjectURL(new Blob([conteudo], { type: "text/csv;charset=utf-8" }));
      const link = Object.assign(document.createElement("a"), { href: url, download: "professores_cadastrados.csv" });
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    },
    fechar() {
      if (!this.enviando) this.$emit("fechar");
    },
  },
};
</script>

<style scoped>
.modal-overlay { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); display: flex; align-items: center; justify-content: center; z-index: 10000; }
.modal-container { background: white; border-radius: 12px; max-width: 720px; width: 92%; max-height: 90vh; overflow-y: auto; box-shadow: 0 20px 40px rgba(0, 0, 0, 0.2); }
.modal-header { display: flex; justify-content: space-between; align-items: center; padding: 20px 24px; border-bottom: 1px solid #e0e0e0; }
.modal-header h3 { font-size: 18px; font-weight: 600; margin: 0; }
.modal-close { background: none; border: none; font-size: 24px; cursor: pointer; color: #999; }
.modal-body { padding: 20px 24px; }
.modal-footer { display: flex; justify-content: flex-end; padding: 16px 24px; border-top: 1px solid #e0e0e0; }
.info-text { font-size: 13px; color: #777; margin: 0 0 12px; }
.etapa { padding: 14px 0; border-top: 1px solid #eee; }
.etapa h4 { margin: 0 0 6px; font-size: 15px; color: #00488b; }
.colunas { margin: 0 0 10px; font-size: 12px; color: #666; overflow-wrap: anywhere; }
.linha-arquivo { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.linha-arquivo input { flex: 1; min-width: 0; font-size: 14px; }
.btn-importar { padding: 8px 18px; background: #00488b; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }
.btn-fechar { padding: 10px 20px; background: transparent; border: 1px solid #ddd; border-radius: 6px; cursor: pointer; color: inherit; }
button:disabled { opacity: .6; cursor: not-allowed; }
.mensagem-erro { color: #c0392b; font-size: 13px; margin: 10px 0 4px; }
.mensagem-sucesso { color: #1e7e34; font-size: 13px; margin: 10px 0 0; }
.lista-erros { max-height: 160px; overflow-y: auto; margin: 4px 0 0; padding-left: 18px; font-size: 12px; color: #c0392b; }
.avisos { margin-top: 8px; font-size: 13px; }
.avisos summary { cursor: pointer; color: #8a6d00; }
.avisos ul { max-height: 160px; overflow-y: auto; margin: 6px 0 0; padding-left: 18px; font-size: 12px; }
.btn-baixar { margin: 4px 0 8px; padding: 6px 12px; border: 1px solid #00488b; background: transparent; color: #00488b; border-radius: 6px; cursor: pointer; font-size: 12px; }
.tabela-criados { width: 100%; border-collapse: collapse; font-size: 12px; display: block; max-height: 200px; overflow: auto; }
.tabela-criados th, .tabela-criados td { text-align: left; padding: 4px 8px; border-bottom: 1px solid #eee; }
.criados summary { color: #1e7e34; }
.tema-escuro .modal-container { background: #2a2a2a; }
.tema-escuro .modal-header, .tema-escuro .modal-footer, .tema-escuro .etapa { border-color: #404040; }
</style>
