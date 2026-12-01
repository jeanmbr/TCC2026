<template>
  <div class="gestao-usuarios-container">
    <div class="page-header">
      <h2>Gestão de Usuários</h2>
      <div class="header-line"></div>
    </div>

    <div class="actions-bar">
      <button @click="abrirModalCriar" class="btn-criar" :disabled="Boolean(tipoExclusaoMassa) || excluindoEmMassa">+ Novo Usuário</button>
      <!-- Importação exclusiva do processo pedagógico (a API também exige esse perfil). -->
      <button v-if="authStore.isProcessoPedagogico" type="button" class="btn-importar-planilhas" :disabled="Boolean(tipoExclusaoMassa) || excluindoEmMassa" @click="modalImportarAberto = true">
        Importar planilhas
      </button>
      <button v-if="authStore.isProcessoPedagogico" type="button" class="btn-excluir-todos"
        :disabled="bloquearExclusaoMassa" @click="abrirExclusaoMassa('professores')">Excluir todos os professores</button>
      <button v-if="authStore.isProcessoPedagogico" type="button" class="btn-excluir-todos"
        :disabled="bloquearExclusaoMassa" @click="abrirExclusaoMassa('alunos')">Excluir todos os alunos</button>
    </div>
    <p v-if="sucessoExclusaoMassa" class="resultado-exclusao-massa" role="status">{{ sucessoExclusaoMassa }}</p>
    <ImportarPlanilhas v-if="modalImportarAberto" @fechar="modalImportarAberto = false" @importado="recarregarDisciplinas" />

    <div class="tabs-container">
      <button
        @click="abaAtiva = 'professores'"
        class="tab-btn"
        :class="{ ativo: abaAtiva === 'professores' }" 
      >
        Professores ({{ professores.length }})
      </button>
      <button
        @click="abaAtiva = 'processo'"
        class="tab-btn"
        :class="{ ativo: abaAtiva === 'processo' }"
      >
        Processo Pedagógico ({{ processo.length }})
      </button>
    </div>

    <!-- Filtros para Professores -->
    <div v-if="abaAtiva === 'professores'" class="filtros-container">
      <div class="filtro-row">
        <div class="filtro-group">
          <label>Registro</label>
          <input
            type="text"
            v-model="filtrosProfessores.registro"
            placeholder="Buscar por registro..."
            @input="buscarPorRegistroProfessor"
          />
          <div
            v-if="
              sugestoesRegistroProfessor && sugestoesRegistroProfessor.length
            "
            class="sugestoes"
          >
            <div
              v-for="(sug, idx) in sugestoesRegistroProfessor"
              :key="idx"
              @click="selecionarSugestaoRegistroProfessor(sug)"
              class="sugestao-item"
            >
              {{ sug.registro }} - {{ sug.nome }}
            </div>
          </div>
        </div>

        <div class="filtro-group">
          <label>Nome</label>
          <input
            type="text"
            v-model="filtrosProfessores.nome"
            placeholder="Buscar por nome..."
            @input="buscarPorNomeProfessor"
          />
          <div
            v-if="sugestoesNomeProfessor && sugestoesNomeProfessor.length"
            class="sugestoes"
          >
            <div
              v-for="(sug, idx) in sugestoesNomeProfessor"
              :key="idx"
              @click="selecionarSugestaoNomeProfessor(sug)"
              class="sugestao-item"
            >
              {{ sug.nome }} ({{ sug.registro }})
            </div>
          </div>
        </div>

        <div class="filtro-group">
          <label>Email</label>
          <input
            type="text"
            v-model="filtrosProfessores.email"
            placeholder="Buscar por email..."
            @input="filtrarProfessores"
          />
        </div>

        <div class="filtro-group">
          <label>Disciplina</label>
          <CampoBusca id="filtro-professor-disciplina" :model-value="filtrosProfessores.disciplina" :opcoes="opcoesNomesDisciplinas"
            placeholder="Todas as disciplinas (digite para filtrar)" texto-vazio="Nenhuma disciplina encontrada com o texto digitado."
            @update:model-value="filtrosProfessores.disciplina = $event || ''; filtrarProfessores()" />
        </div>

        <button @click="limparFiltrosProfessores" class="btn-limpar">
          Limpar Filtros
        </button>
      </div>
    </div>

    <!-- Filtros para Processo Pedagógico -->
    <div v-if="abaAtiva === 'processo'" class="filtros-container">
      <div class="filtro-row">
        <div class="filtro-group">
          <label>Registro</label>
          <input
            type="text"
            v-model="filtrosProcesso.registro"
            placeholder="Buscar por registro..."
            @input="buscarPorRegistroProcesso"
          />
          <div
            v-if="sugestoesRegistroProcesso && sugestoesRegistroProcesso.length"
            class="sugestoes"
          >
            <div
              v-for="(sug, idx) in sugestoesRegistroProcesso"
              :key="idx"
              @click="selecionarSugestaoRegistroProcesso(sug)"
              class="sugestao-item"
            >
              {{ sug.registro }} - {{ sug.nome }}
            </div>
          </div>
        </div>

        <div class="filtro-group">
          <label>Nome</label>
          <input
            type="text"
            v-model="filtrosProcesso.nome"
            placeholder="Buscar por nome..."
            @input="buscarPorNomeProcesso"
          />
          <div
            v-if="sugestoesNomeProcesso && sugestoesNomeProcesso.length"
            class="sugestoes"
          >
            <div
              v-for="(sug, idx) in sugestoesNomeProcesso"
              :key="idx"
              @click="selecionarSugestaoNomeProcesso(sug)"
              class="sugestao-item"
            >
              {{ sug.nome }} ({{ sug.registro }})
            </div>
          </div>
        </div>

        <div class="filtro-group">
          <label>Email</label>
          <input
            type="text"
            v-model="filtrosProcesso.email"
            placeholder="Buscar por email..."
            @input="filtrarProcesso"
          />
        </div>

        <button @click="limparFiltrosProcesso" class="btn-limpar">
          Limpar Filtros
        </button>
      </div>
    </div>

    <!-- Lista de Professores -->
    <div v-if="abaAtiva === 'professores'" class="lista-usuarios">
      <div
        v-if="!professoresFiltrados || professoresFiltrados.length === 0"
        class="sem-resultados"
      >
        Nenhum professor encontrado.
      </div>
      <div v-else>
        <div
          v-for="user in professoresFiltrados"
          :key="user.id"
          class="usuario-card"
        >
          <div class="usuario-info">
            <div class="usuario-header">
              <h3>{{ user.nome }}</h3>
              <span class="badge professor">Professor</span>
            </div>
            <div class="usuario-detalhes">
              <p><strong>Registro:</strong> {{ user.registro ?? 'Não informado' }}</p>
              <p><strong>Email:</strong> {{ user.email }}</p>
              <p>
                <strong>Disciplina(s):</strong> {{ user.disciplinas.join(", ") || "Nenhuma" }}
              </p>
              <p>
                <strong>Status: </strong>
                <span :class="user.ativo ? 'status-ativo' : 'status-inativo'">
                  {{ user.ativo ? "Ativo" : "Inativo" }}
                </span>
              </p>
            </div>
          </div>
          <div class="usuario-actions">
            <button @click="abrirModalEditar(user)" class="btn-editar">
              Editar
            </button>
            <button v-if="user.ativo && !ehContaAtual(user)" @click="confirmarExcluir(user)" class="btn-excluir">
              Excluir
            </button>
            <button v-if="!user.ativo" @click="reativar(user)" class="btn-editar">
              Reativar
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Lista de Processo Pedagógico -->
    <div v-if="abaAtiva === 'processo'" class="lista-usuarios">
      <div
        v-if="!processoFiltrados || processoFiltrados.length === 0"
        class="sem-resultados"
      >
        Nenhum usuário do processo pedagógico encontrado.
      </div>
      <div v-else>
        <div
          v-for="user in processoFiltrados"
          :key="user.id"
          class="usuario-card"
        >
          <div class="usuario-info">
            <div class="usuario-header">
              <h3>{{ user.nome }}</h3>
              <span class="badge processo">Processo Pedagógico</span>
            </div>
            <div class="usuario-detalhes">
              <p><strong>Registro:</strong> {{ user.registro ?? 'Não informado' }}</p>
              <p><strong>Email:</strong> {{ user.email }}</p>
              <p>
                <strong>Status: </strong>
                <span :class="user.ativo ? 'status-ativo' : 'status-inativo'">
                  {{ user.ativo ? "Ativo" : "Inativo" }}
                </span>
              </p>
            </div>
          </div>
          <div class="usuario-actions">
            <button @click="abrirModalEditar(user)" class="btn-editar">
              Editar
            </button>
            <button v-if="user.ativo && !ehContaAtual(user)" @click="confirmarExcluir(user)" class="btn-excluir">
              Excluir
            </button>
            <button v-if="!user.ativo" @click="reativar(user)" class="btn-editar">
              Reativar
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal Criar/Editar Usuário -->
    <div v-if="modalUsuarioAberto" class="modal-overlay">
      <div class="modal-container modal-horizontal">
        <div class="modal-header">
          <h3>{{ modoEdicao ? "Editar Usuário" : "Novo Usuário" }}</h3>
          <button @click="fecharModalUsuario" class="modal-close" :disabled="ocupadoUsuario">
            &times;
          </button>
        </div>
        <div class="modal-body">
          <form @submit.prevent="salvarUsuario">
            <fieldset class="campos-usuario" :disabled="ocupadoUsuario">
            <div class="form-grid">
              <div class="form-group-modal">
                <label>Registro *</label>
                <input
                  type="number"
                  min="1"
                  step="1"
                  v-model="formUsuario.registro"
                  :disabled="modoEdicao"
                  required
                  placeholder="Número de registro"
                  @click.stop
                />
              </div>

              <div class="form-group-modal">
                <label>Nome Completo *</label>
                <input
                  type="text"
                  v-model="formUsuario.nome"
                  required
                  placeholder="Nome e sobrenome"
                  @click.stop
                />
              </div>

              <div class="form-group-modal">
                <label>Email *</label>
                <input
                  type="email"
                  v-model="formUsuario.email"
                  required
                  placeholder="email@escola.com"
                  @click.stop
                />
              </div>

              <div class="form-group-modal">
                <label>Data de Nascimento</label>
                <input
                  type="date"
                  v-model="formUsuario.dataNascimento"
                  @click.stop
                />
                <small class="helper-text"
                  >Se a senha temporária ficar em branco, ela será Aa@DDMMAAAA
                  (ex.: 25/03/1990 → Aa@25031990)</small
                >
              </div>

              <div class="form-group-modal">
                <label>Tipo de Usuário *</label>
                <select
                  v-model="formUsuario.role"
                  required
                  @change="onRoleChange"
                  @click.stop
                >
                  <option value="Professor">Professor</option>
                  <option value="Processo pedagógico">
                    Processo Pedagógico
                  </option>
                </select>
              </div>

              <div
                class="form-group-modal"
                v-if="formUsuario.role === 'Professor'"
              >
                <label>Disciplinas</label>
                <small class="helper-text"
                  >As disciplinas e turmas do professor são vinculadas pela importação da planilha de matérias.</small
                >
              </div>

              <div class="form-group-modal" v-if="modoEdicao && !ehContaAtual(formUsuario)">
                <label><input type="checkbox" v-model="formUsuario.ativo" @click.stop /> Usuário ativo</label>
              </div>

              <div class="form-group-modal" v-if="!modoEdicao">
                <label>Senha Temporária</label>
                <input
                  type="text"
                  v-model="formUsuario.senha"
                  placeholder="Deixe em branco para usar data de nascimento"
                  @click.stop
                />
              </div>
            </div>

            <section v-if="podeRedefinirSenha" class="redefinicao-senha" aria-labelledby="titulo-redefinir-senha">
              <h4 id="titulo-redefinir-senha">Redefinir senha do professor</h4>
              <p class="helper-text">A senha será alterada imediatamente. O professor deverá definir uma nova senha no próximo acesso.</p>
              <div class="form-grid">
                <div class="form-group-modal">
                  <label for="nova-senha-professor">Nova senha temporária</label>
                  <input id="nova-senha-professor" v-model="novaSenhaProfessor" type="password" autocomplete="new-password" />
                  <small class="helper-text">Use ao menos 6 caracteres, uma maiúscula, um número e um símbolo.</small>
                </div>
                <div class="form-group-modal">
                  <label for="confirmar-senha-professor">Confirmar nova senha</label>
                  <input id="confirmar-senha-professor" v-model="confirmacaoSenhaProfessor" type="password" autocomplete="new-password" />
                </div>
                <div class="form-group-modal">
                  <label for="senha-processo">Sua senha do Processo pedagógico</label>
                  <input id="senha-processo" v-model="senhaProcesso" type="password" autocomplete="current-password" />
                </div>
              </div>
              <p v-if="erroRedefinicao" class="mensagem-redefinicao erro-redefinicao" role="alert">{{ erroRedefinicao }}</p>
              <p v-if="sucessoRedefinicao" class="mensagem-redefinicao sucesso-redefinicao" role="status">{{ sucessoRedefinicao }}</p>
              <button type="button" class="btn-modal-salvar" :disabled="ocupadoUsuario" @click="redefinirSenhaProfessor">
                {{ redefinindoSenha ? 'Redefinindo...' : 'Redefinir senha' }}
              </button>
            </section>
            </fieldset>

            <div class="modal-footer">
              <button type="submit" class="btn-modal-salvar" :disabled="ocupadoUsuario">{{ salvandoUsuario ? 'Salvando...' : 'Salvar' }}</button>
              <button
                type="button"
                @click="fecharModalUsuario"
                class="btn-modal-cancelar"
                :disabled="ocupadoUsuario"
              >
                Cancelar
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <div v-if="tipoExclusaoMassa" class="modal-overlay" @click.self="fecharExclusaoMassa" @keydown.esc="fecharExclusaoMassa">
      <div class="modal-container" role="alertdialog" aria-modal="true" aria-labelledby="titulo-exclusao-massa" aria-describedby="descricao-exclusao-massa">
        <div class="modal-header"><h3 id="titulo-exclusao-massa">Excluir todos os {{ tipoExclusaoMassa }}</h3></div>
        <form @submit.prevent="executarExclusaoMassa">
          <div class="modal-body">
            <p id="descricao-exclusao-massa">Todos os {{ tipoExclusaoMassa }}, inclusive os inativos, serão excluídos permanentemente do banco. Esta ação não pode ser desfeita.</p>
            <p class="info-text">As contas do Processo pedagógico, as provas e as correções existentes serão preservadas.</p>
            <div class="form-group-modal">
              <label for="confirmacao-exclusao-massa">Digite <strong>{{ fraseExclusaoMassa }}</strong> para confirmar:</label>
              <input id="confirmacao-exclusao-massa" ref="confirmacaoMassa" v-model="confirmacaoExclusaoMassa"
                type="text" autocomplete="off" :spellcheck="false" :disabled="excluindoEmMassa" required />
            </div>
            <p v-if="erroExclusaoMassa" class="mensagem-redefinicao erro-redefinicao" role="alert">{{ erroExclusaoMassa }}</p>
          </div>
          <div class="modal-footer">
            <button type="submit" class="btn-modal-excluir" :disabled="!podeExcluirMassa">{{ excluindoEmMassa ? 'Excluindo...' : 'Confirmar exclusão permanente' }}</button>
            <button type="button" class="btn-modal-cancelar" :disabled="excluindoEmMassa" @click="fecharExclusaoMassa">Cancelar</button>
          </div>
        </form>
      </div>
    </div>

    <!-- Modal Confirmar Exclusão -->
    <div v-if="modalExcluirAberto" class="modal-overlay">
      <div class="modal-container">
        <div class="modal-header">
          <h3>Confirmar Exclusão</h3>
        </div>
        <div class="modal-body">
          <p>
            Tem certeza que deseja excluir o usuário
            <strong>{{
              usuarioParaExcluir ? usuarioParaExcluir.nome : ""
            }}</strong>
            ?
          </p>
          <p class="info-text">
            O usuário será desativado, mas seus dados permanecerão no sistema.
          </p>
        </div>
        <div class="modal-footer">
          <button @click="excluirUsuario" class="btn-modal-excluir">
            Excluir
          </button>
          <button @click="fecharModalExcluir" class="btn-modal-cancelar">
            Cancelar
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { useUsersStore } from "@/stores/users";
import { useAuthStore } from "@/stores/auth";
import { listarDisciplinas } from "@/services/disciplinas";
import { mesmoProfessor } from "@/utils/identidadeProfessor";
import ImportarPlanilhas from "@/components/ImportarPlanilhas.vue";
import CampoBusca from "@/components/CampoBusca.vue";
import { excluirTodosProfessores, excluirTodosAlunos } from "@/services/exclusoes";

// A mesma matéria existe em várias turmas: os filtros mostram cada nome uma vez.
const nomesDisciplinas = (disciplinas) =>
  [...new Set(disciplinas.map((disciplina) => disciplina.nome_disciplina).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));

export default {
  name: "GestaoUsuarios",
  components: { ImportarPlanilhas, CampoBusca },
  setup() {
    return { usersStore: useUsersStore(), authStore: useAuthStore() };
  },
  data: () => ({
    modalImportarAberto: false,
    tipoExclusaoMassa: "",
    confirmacaoExclusaoMassa: "",
    excluindoEmMassa: false,
    erroExclusaoMassa: "",
    sucessoExclusaoMassa: "",
    abaAtiva: "professores",
    filtrosProfessores: { registro: "", nome: "", email: "", disciplina: "" },
    filtrosProcesso: { registro: "", nome: "", email: "" },
    sugestoesRegistroProfessor: [],
    sugestoesNomeProfessor: [],
    sugestoesRegistroProcesso: [],
    sugestoesNomeProcesso: [],
    modalUsuarioAberto: false,
    modalExcluirAberto: false,
    modoEdicao: false,
    usuarioParaExcluir: null,
    usuarioEdicao: null,
    salvandoUsuario: false,
    redefinindoSenha: false,
    novaSenhaProfessor: "",
    confirmacaoSenhaProfessor: "",
    senhaProcesso: "",
    erroRedefinicao: "",
    sucessoRedefinicao: "",
    disciplinaSelecionada: "",
    formUsuario: { registro: null, nome: "", email: "", role: "Professor", disciplina: "", dataNascimento: "", senha: "", ativo: true },
    disciplinas: [],
    vinculos: [],
    erro: "",
  }),
  computed: {
    bloquearExclusaoMassa() {
      return this.excluindoEmMassa || this.ocupadoUsuario || this.modalUsuarioAberto || this.modalImportarAberto;
    },
    fraseExclusaoMassa() {
      return { professores: "EXCLUIR PROFESSORES", alunos: "EXCLUIR ALUNOS" }[this.tipoExclusaoMassa] || "";
    },
    podeExcluirMassa() {
      return this.authStore.isProcessoPedagogico && !this.excluindoEmMassa
        && !this.ocupadoUsuario && !this.modalUsuarioAberto && !this.modalImportarAberto
        && Boolean(this.fraseExclusaoMassa) && this.confirmacaoExclusaoMassa === this.fraseExclusaoMassa;
    },
    ocupadoUsuario() { return this.salvandoUsuario || this.redefinindoSenha; },
    podeRedefinirSenha() {
      return this.modoEdicao && this.authStore.isProcessoPedagogico
        && this.usuarioEdicao?.role === "Professor" && this.formUsuario.role === "Professor";
    },
    opcoesNomesDisciplinas() {
      return this.disciplinas.map((nome) => ({ valor: nome, rotulo: nome }));
    },
    professores() {
      // Inclui inativos para que possam ser reativados; as disciplinas vêm dos vínculos importados.
      return this.usersStore.users.filter((user) => user.role === "Professor").map((user) => ({
        ...user, id: user.registro ?? user.email,
        disciplinas: [...new Set(this.vinculos.filter((v) => mesmoProfessor(v.professor, user)).map((v) => v.nome_disciplina).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR")),
      }));
    },
    processo() {
      return this.usersStore.users.filter((user) => user.role === "Processo pedagógico").map((user) => ({ ...user, id: user.registro ?? user.email }));
    },
    professoresFiltrados() {
      return this.professores.filter((user) => {
        const registro = String(user.registro).includes(this.filtrosProfessores.registro);
        const nome = user.nome.toLowerCase().includes(this.filtrosProfessores.nome.toLowerCase());
        const email = user.email.toLowerCase().includes(this.filtrosProfessores.email.toLowerCase());
        const disciplina = !this.filtrosProfessores.disciplina || user.disciplinas.includes(this.filtrosProfessores.disciplina);
        return registro && nome && email && disciplina;
      });
    },
    processoFiltrados() {
      return this.processo.filter((user) => String(user.registro).includes(this.filtrosProcesso.registro) && user.nome.toLowerCase().includes(this.filtrosProcesso.nome.toLowerCase()) && user.email.toLowerCase().includes(this.filtrosProcesso.email.toLowerCase()));
    },
  },
  async mounted() {
    try {
      const [, data] = await Promise.all([this.usersStore.fetchUsers(), listarDisciplinas()]);
      this.vinculos = data.disciplinas;
      this.disciplinas = nomesDisciplinas(data.disciplinas);
    } catch (error) {
      this.erro = error.details || error.message;
    }
  },
  methods: {
    abrirExclusaoMassa(tipo) {
      if (!this.authStore.isProcessoPedagogico || this.bloquearExclusaoMassa || !['professores', 'alunos'].includes(tipo)) return;
      this.tipoExclusaoMassa = tipo;
      this.confirmacaoExclusaoMassa = "";
      this.erroExclusaoMassa = "";
      this.sucessoExclusaoMassa = "";
      this.$nextTick?.(() => this.$refs.confirmacaoMassa?.focus());
    },
    fecharExclusaoMassa() {
      if (this.excluindoEmMassa) return;
      this.tipoExclusaoMassa = "";
      this.confirmacaoExclusaoMassa = "";
      this.erroExclusaoMassa = "";
    },
    async executarExclusaoMassa() {
      if (!this.podeExcluirMassa) return;
      const tipo = this.tipoExclusaoMassa;
      const enviar = tipo === 'professores' ? excluirTodosProfessores : excluirTodosAlunos;
      this.excluindoEmMassa = true;
      this.erroExclusaoMassa = "";
      try {
        const dados = await enviar(this.confirmacaoExclusaoMassa);
        if (tipo === 'professores') this.usersStore.users = this.usersStore.users.filter((user) => user.role !== 'Professor');
        this.sucessoExclusaoMassa = `${dados.excluidos} ${tipo} excluídos permanentemente.`;
        this.tipoExclusaoMassa = "";
        this.confirmacaoExclusaoMassa = "";
      } catch (error) {
        this.erroExclusaoMassa = typeof error.details === 'string' ? error.details
          : error.details?.mensagem || error.message || 'Não foi possível concluir a exclusão.';
      } finally { this.excluindoEmMassa = false; }
    },
    async recarregarDisciplinas(etapa) {
      if (etapa !== "disciplinas") return;
      // A importação de matérias também cadastra professores: recarrega as duas listas.
      try {
        const [, data] = await Promise.all([this.usersStore.fetchUsers(), listarDisciplinas()]);
        this.vinculos = data.disciplinas;
      this.disciplinas = nomesDisciplinas(data.disciplinas);
        this.filtrarProfessores?.();
      }
      catch (error) { this.erro = error.details || error.message; }
    },
    buscarPorRegistroProfessor() {
      this.sugestoesRegistroProfessor = this.usersStore.getByRegistro(this.filtrosProfessores.registro).filter((user) => user.role === "Professor").slice(0, 3);
    },
    buscarPorNomeProfessor() {
      this.sugestoesNomeProfessor = this.usersStore.getByNome(this.filtrosProfessores.nome).filter((user) => user.role === "Professor").slice(0, 3);
    },
    buscarPorRegistroProcesso() {
      this.sugestoesRegistroProcesso = this.usersStore.getByRegistro(this.filtrosProcesso.registro).filter((user) => user.role === "Processo pedagógico").slice(0, 3);
    },
    buscarPorNomeProcesso() {
      this.sugestoesNomeProcesso = this.usersStore.getByNome(this.filtrosProcesso.nome).filter((user) => user.role === "Processo pedagógico").slice(0, 3);
    },
    selecionarSugestaoRegistroProfessor(user) { this.filtrosProfessores.registro = String(user.registro); this.sugestoesRegistroProfessor = []; },
    selecionarSugestaoNomeProfessor(user) { this.filtrosProfessores.nome = user.nome; this.sugestoesNomeProfessor = []; },
    selecionarSugestaoRegistroProcesso(user) { this.filtrosProcesso.registro = String(user.registro); this.sugestoesRegistroProcesso = []; },
    selecionarSugestaoNomeProcesso(user) { this.filtrosProcesso.nome = user.nome; this.sugestoesNomeProcesso = []; },
    filtrarProfessores() {},
    filtrarProcesso() {},
    limparFiltrosProfessores() { this.filtrosProfessores = { registro: "", nome: "", email: "", disciplina: "" }; },
    limparFiltrosProcesso() { this.filtrosProcesso = { registro: "", nome: "", email: "" }; },
    onRoleChange() { if (this.formUsuario.role !== "Professor") this.disciplinaSelecionada = ""; },
    abrirModalCriar() {
      this.limparRedefinicao();
      this.usuarioEdicao = null;
      this.modoEdicao = false;
      this.formUsuario = { registro: null, nome: "", email: "", role: "Professor", disciplina: "", dataNascimento: "", senha: "", ativo: true };
      this.disciplinaSelecionada = "";
      this.modalUsuarioAberto = true;
    },
    abrirModalEditar(user) {
      this.limparRedefinicao();
      this.usuarioEdicao = { ...user, id: user.id ?? user.registro ?? user.email };
      this.modoEdicao = true;
      this.formUsuario = { ...user, senha: "", dataNascimento: "", ativo: user.ativo };
      this.disciplinaSelecionada = user.disciplina || "";
      this.modalUsuarioAberto = true;
    },
    async salvarUsuario() {
      if (this.ocupadoUsuario) return;
      this.salvandoUsuario = true;
      try {
        if (this.modoEdicao) {
          await this.usersStore.updateUser(this.formUsuario.id, { ...this.formUsuario, ativo: this.formUsuario.ativo !== false });
        } else {
          let senha = this.formUsuario.senha;
          // O campo de data entrega AAAA-MM-DD; a senha informada ao usuário é Aa@DDMMAAAA.
          const nascimento = /^(\d{4})-(\d{2})-(\d{2})$/.exec(this.formUsuario.dataNascimento || "");
          if (!senha && nascimento) senha = `Aa@${nascimento[3]}${nascimento[2]}${nascimento[1]}`;
          if (!senha) {
            window.$modal.abrir({ titulo: "Atenção", mensagem: "Informe a senha temporária ou a data de nascimento.", tipo: "alerta" });
            return;
          }
          await this.usersStore.createUser({ ...this.formUsuario, senha });
        }
        this.modalUsuarioAberto = false;
        this.limparRedefinicao();
        this.usuarioEdicao = null;
        window.$modal.abrir({ titulo: "Sucesso", mensagem: "Usuário salvo com sucesso.", tipo: "alerta" });
      } catch (error) {
        window.$modal.abrir({ titulo: "Erro", mensagem: error.details || error.message, tipo: "alerta" });
      }
      finally { this.salvandoUsuario = false; }
    },
    limparRedefinicao() {
      this.novaSenhaProfessor = "";
      this.confirmacaoSenhaProfessor = "";
      this.senhaProcesso = "";
      this.erroRedefinicao = "";
      this.sucessoRedefinicao = "";
    },
    async redefinirSenhaProfessor() {
      if (this.ocupadoUsuario || !this.podeRedefinirSenha) return;
      this.erroRedefinicao = "";
      this.sucessoRedefinicao = "";
      if (!this.novaSenhaProfessor || !this.senhaProcesso) {
        this.erroRedefinicao = "Informe a nova senha e sua senha do Processo pedagógico.";
        return;
      }
      if (this.novaSenhaProfessor !== this.confirmacaoSenhaProfessor) {
        this.erroRedefinicao = "A confirmação da nova senha não confere.";
        return;
      }
      this.redefinindoSenha = true;
      try {
        await this.usersStore.resetarSenha(this.usuarioEdicao.id, this.novaSenhaProfessor, {
          registro: this.authStore.user.registro, senha: this.senhaProcesso,
        });
        this.limparRedefinicao();
        this.formUsuario.deve_alterar_senha = true;
        this.sucessoRedefinicao = "Senha redefinida. O professor deverá trocá-la no próximo acesso.";
      } catch (error) {
        this.senhaProcesso = "";
        this.erroRedefinicao = typeof error.details === "string" ? error.details
          : error.details?.mensagem || error.message || "Não foi possível redefinir a senha.";
      } finally { this.redefinindoSenha = false; }
    },
    ehContaAtual(user) {
      return mesmoProfessor(user, this.authStore.user);
    },
    async reativar(user) {
      try {
        await this.usersStore.updateUser(user.id, { ...user, ativo: true });
        window.$modal.abrir({ titulo: "Sucesso", mensagem: `${user.nome} foi reativado.`, tipo: "alerta" });
      } catch (error) {
        window.$modal.abrir({ titulo: "Erro", mensagem: error.details || error.message, tipo: "alerta" });
      }
    },
    confirmarExcluir(user) {
      this.usuarioParaExcluir = user;
      window.$modal.abrir({ titulo: "Confirmar Exclusão", mensagem: `Tem certeza que deseja excluir o usuário ${user.nome}?`, tipo: "confirmacao", onConfirm: this.excluirUsuario });
    },
    async excluirUsuario() {
      if (!this.usuarioParaExcluir) return;
      try {
        await this.usersStore.softDeleteUser(this.usuarioParaExcluir.id);
        this.fecharModalExcluir();
      } catch (error) {
        window.$modal.abrir({ titulo: "Erro", mensagem: error.details || error.message, tipo: "alerta" });
      }
    },
    fecharModalUsuario() {
      if (this.ocupadoUsuario) return;
      this.modalUsuarioAberto = false;
      this.usuarioEdicao = null;
      this.limparRedefinicao();
    },
    fecharModalExcluir() { this.modalExcluirAberto = false; this.usuarioParaExcluir = null; },
  },
};
</script>

<style scoped>
.gestao-usuarios-container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 20px;
}

.page-header {
  margin-bottom: 30px;
}

.page-header h2 {
  font-size: 28px;
  font-weight: 600;
  margin-bottom: 15px;
  margin-top: 20px;
  color: inherit;
}

.header-line {
  height: 2px;
  background: linear-gradient(90deg, #00488b 0%, #00488b 50%, transparent 100%);
  width: 100%;
}

.actions-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  margin-bottom: 20px;
}

.btn-criar {
  padding: 10px 20px;
  background: #28a745;
  color: white;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.3s ease;
}

.btn-importar-planilhas {
  padding: 10px 20px;
  background: #00488b;
  color: white;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
}

.btn-importar-planilhas:hover { background: #003a70; }
.btn-excluir-todos { padding: 8px 16px; border: 1px solid #b52b2b; border-radius: 6px; background: white; color: #b52b2b; cursor: pointer; font-size: 14px; }
.btn-excluir-todos:hover:not(:disabled) { background: #fff0f0; }
.btn-excluir-todos:disabled { opacity: .6; cursor: not-allowed; }
.resultado-exclusao-massa { margin: 12px 0; color: #1e7e34; }

.btn-criar:hover {
  background: #218838;
  transform: scale(1.02);
}

.tabs-container {
  display: flex;
  gap: 10px;
  margin-bottom: 20px;
  border-bottom: 1px solid #e0e0e0;
}

.tab-btn {
  padding: 10px 20px;
  background: transparent;
  border: none;
  font-size: 16px;
  cursor: pointer;
  color: #666;
  transition: all 0.3s ease;
}

.tab-btn.ativo {
  color: #00488b;
  border-bottom: 2px solid #00488b;
}

.filtros-container {
  background: #f5f5f5;
  padding: 20px;
  border-radius: 12px;
  margin-bottom: 20px;
}

.tema-escuro .filtros-container {
  background: #2a2a2a;
}

.filtro-row {
  display: flex;
  flex-wrap: wrap;
  gap: 15px;
  align-items: flex-end;
}

.filtro-group {
  flex: 1;
  min-width: 150px;
  position: relative;
}

.filtro-group label {
  display: block;
  margin-bottom: 5px;
  font-size: 12px;
  font-weight: 500;
}

.filtro-group input,
.filtro-group select {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 14px;
  background: white;
}

.tema-escuro .filtro-group input,
.tema-escuro .filtro-group select {
  background: #1a1a1a;
  border-color: #404040;
  color: #e5e5e5;
}

.sugestoes {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  background: white;
  border: 1px solid #ddd;
  border-radius: 6px;
  max-height: 200px;
  overflow-y: auto;
  z-index: 100;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
}

.tema-escuro .sugestoes {
  background: #2a2a2a;
  border-color: #404040;
}

.sugestao-item {
  padding: 8px 12px;
  cursor: pointer;
  border-bottom: 1px solid #eee;
}

.sugestao-item:hover {
  background: #f0f0f0;
}

.tema-escuro .sugestao-item:hover {
  background: #3a3a3a;
}

.btn-limpar {
  padding: 8px 16px;
  background: #6c757d;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}

.btn-limpar:hover {
  background: #5a6268;
}

.lista-usuarios {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.usuario-card {
  background: white;
  border-radius: 12px;
  padding: 20px;
  border: 1px solid #e0e0e0;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  transition: all 0.3s ease;
}

.tema-escuro .usuario-card {
  background: #2a2a2a;
  border-color: #404040;
}

.usuario-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.usuario-info {
  flex: 1;
}

.usuario-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.usuario-header h3 {
  font-size: 18px;
  margin: 0;
}

.badge {
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 500;
}

.badge.professor {
  background: #00488b20;
  color: #00488b;
}

.badge.processo {
  background: #6c757d20;
  color: #6c757d;
}

.usuario-detalhes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 8px;
  font-size: 14px;
}

.usuario-detalhes p {
  margin: 0;
  color: #666;
}

.tema-escuro .usuario-detalhes p {
  color: #aaa;
}

.status-ativo {
  color: #28a745;
  font-weight: 500;
}

.status-inativo {
  color: #dc3545;
  font-weight: 500;
}

.usuario-actions {
  display: flex;
  gap: 10px;
}

.btn-editar,
.btn-excluir {
  padding: 8px 16px;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  transition: all 0.3s ease;
}

.btn-editar {
  background: #ffc107;
  color: #333;
}

.btn-editar:hover {
  background: #e0a800;
}

.btn-excluir {
  background: #dc3545;
  color: white;
}

.btn-excluir:hover {
  background: #c82333;
}

.sem-resultados {
  text-align: center;
  padding: 40px;
  color: #888;
}

/* Modal */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 10000;
}

.modal-container {
  background: white;
  border-radius: 12px;
  max-width: 500px;
  width: 90%;
  box-shadow: 0 20px 40px rgba(0, 0, 0, 0.2);
  max-height: 90vh;
  overflow-y: auto;
}

.modal-horizontal {
  max-width: 700px;
}

.tema-escuro .modal-container {
  background: #2a2a2a;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 24px;
  border-bottom: 1px solid #e0e0e0;
}

.tema-escuro .modal-header {
  border-bottom-color: #404040;
}

.modal-header h3 {
  font-size: 18px;
  font-weight: 600;
  margin: 0;
}

.modal-close {
  background: none;
  border: none;
  font-size: 24px;
  cursor: pointer;
  color: #999;
}

.modal-body {
  padding: 24px;
}

.campos-usuario { border: 0; margin: 0; padding: 0; min-width: 0; }
.redefinicao-senha { margin-top: 24px; padding-top: 18px; border-top: 1px solid #ccc; }
.redefinicao-senha h4 { margin: 0 0 8px; }
.redefinicao-senha > .helper-text { display: block; margin-bottom: 14px; }
.redefinicao-senha > button { margin-top: 14px; }
.mensagem-redefinicao { margin: 12px 0 0; font-size: 13px; }
.erro-redefinicao { color: #c0392b; }
.sucesso-redefinicao { color: #1e7e34; }
.campos-usuario:disabled { opacity: .7; }
.modal-container button:disabled { cursor: wait; opacity: .7; }

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.form-group-modal {
  margin-bottom: 0;
}

.form-group-modal label {
  display: block;
  margin-bottom: 8px;
  font-weight: 500;
  font-size: 14px;
}

.form-group-modal input,
.form-group-modal select {
  width: 100%;
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 14px;
}

.tema-escuro .form-group-modal input,
.tema-escuro .form-group-modal select {
  background: #1a1a1a;
  border-color: #404040;
  color: #e5e5e5;
}

.helper-text {
  display: block;
  margin-top: 5px;
  font-size: 11px;
  color: #888;
}

.info-text {
  font-size: 12px;
  color: #888;
  margin-top: 8px;
}

.modal-footer {
  display: flex;
  gap: 12px;
  padding: 20px 24px;
  border-top: 1px solid #e0e0e0;
  justify-content: flex-end;
  margin-top: 20px;
}

.tema-escuro .modal-footer {
  border-top-color: #404040;
}

.btn-modal-salvar {
  padding: 10px 20px;
  background: #28a745;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.3s ease;
}

.btn-modal-salvar:hover {
  background: #218838;
}

.btn-modal-cancelar {
  padding: 10px 20px;
  background: transparent;
  border: 1px solid #ddd;
  border-radius: 6px;
  cursor: pointer;
}

.btn-modal-excluir {
  padding: 10px 20px;
  background: #dc3545;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}

.btn-modal-excluir:hover {
  background: #c82333;
}

@media (max-width: 768px) {
  .filtro-row {
    flex-direction: column;
  }

  .usuario-card {
    flex-direction: column;
  }

  .usuario-actions {
    margin-top: 15px;
    width: 100%;
    justify-content: flex-end;
  }

  .form-grid {
    grid-template-columns: 1fr;
  }

  .modal-horizontal {
    max-width: 90%;
  }
}
</style>
