import { defineStore } from "pinia";
import { alterarSenha, autenticarUsuario } from "@/services/usuarios";
import { limparSessao, salvarSessao, sessaoValida } from "@/services/sessao";

const CHAVE_USUARIO = "tcc.usuario";

function dadosDoUsuario(usuario) {
  if (!usuario || (usuario.registro == null && !usuario.email) || typeof usuario.nome !== "string" || typeof usuario.email !== "string" ||
      !["Professor", "Processo pedagógico"].includes(usuario.role)) return null;
  const { registro, nome, email, role, deve_alterar_senha } = usuario;
  return { registro, nome, email, role, deve_alterar_senha };
}

function restaurarUsuario() {
  // Sem token válido, o usuário salvo não serve: a API recusaria todas as chamadas.
  if (!sessaoValida()) return null;
  try { return dadosDoUsuario(JSON.parse(sessionStorage.getItem(CHAVE_USUARIO))); }
  catch (_) { return null; }
}

function salvarUsuario(usuario) {
  try {
    if (usuario) sessionStorage.setItem(CHAVE_USUARIO, JSON.stringify(usuario));
    else sessionStorage.removeItem(CHAVE_USUARIO);
  } catch (_) {
    // Armazenamento bloqueado não deve impedir login ou saída; nesse caso, usa só a memória.
  }
}

export const useAuthStore = defineStore("auth", {
  // A restauração é síncrona: o router já encontra o usuário na primeira navegação.
  state: () => ({ user: restaurarUsuario(), loading: false }),
  getters: {
    isProfessor: (state) => state.user?.role === "Professor",
    isProcessoPedagogico: (state) => state.user?.role === "Processo pedagógico",
    isLoggedIn: (state) => Boolean(state.user),
    // Professores precisam definir uma senha própria antes de usar o sistema.
    precisaTrocarSenha: (state) => state.user?.role === "Professor" && state.user?.deve_alterar_senha !== false,
  },
  actions: {
    async login(registro, senha) {
      this.loading = true;
      try {
        const data = await autenticarUsuario(registro, senha);
        const usuario = dadosDoUsuario(data.usuario);
        if (!usuario || typeof data.token !== "string") throw new Error("O servidor retornou dados de usuário inválidos.");
        salvarSessao(data.token, data.expira_em);
        this.user = usuario;
        salvarUsuario(usuario);
        return { success: true, user: this.user };
      } catch (error) {
        return { success: false, message: error.details || error.message };
      } finally {
        this.loading = false;
      }
    },
    logout() {
      this.user = null;
      salvarUsuario(null);
      limparSessao();
    },
    async trocarSenha(senhaAtual, novaSenha) {
      if (!this.user) return { success: false, message: "Sessão expirada. Entre novamente." };
      this.loading = true;
      try {
        const data = await alterarSenha(this.user.registro ?? this.user.email, senhaAtual, novaSenha);
        // A troca de senha revoga o token anterior; a API devolve um novo.
        if (data?.usuario?.token) salvarSessao(data.usuario.token, data.usuario.expira_em);
        this.user = { ...this.user, deve_alterar_senha: false };
        salvarUsuario(this.user);
        return { success: true };
      } catch (error) {
        return { success: false, message: error.details || error.message };
      } finally {
        this.loading = false;
      }
    },
  },
});
