import { defineStore } from "pinia";
import {
  atualizarUsuario,
  criarUsuario,
  excluirUsuario,
  listarUsuarios,
  redefinirSenhaProfessor,
} from "@/services/usuarios";
import { filtrarPorPrefixo } from "@/utils/busca";

export const useUsersStore = defineStore("users", {
  state: () => ({ users: [], loading: false, error: null }),
  getters: {
    activeUsers: (state) => state.users.filter((user) => user.ativo),
    professores: (state) => state.users.filter((user) => user.role === "Professor" && user.ativo),
    processoPedagogico: (state) => state.users.filter((user) => user.role === "Processo pedagógico" && user.ativo),
    getByRegistro: (state) => (registro) =>
      state.users.filter((user) => String(user.registro).includes(String(registro)) && user.ativo),
    getByNome: (state) => (nome) =>
      // Sugestões como no Chrome: nome ou sobrenome que começa com o texto digitado.
      filtrarPorPrefixo(state.users.filter((user) => user.ativo).map((user) => ({ ...user, rotulo: user.nome })), nome)
        .map(({ rotulo, ...user }) => user),
    getByEmail: (state) => (email) =>
      state.users.filter((user) => user.email.toLowerCase().includes(email.toLowerCase()) && user.ativo),
  },
  actions: {
    async fetchUsers() {
      this.loading = true;
      this.error = null;
      try {
        const data = await listarUsuarios();
        this.users = data.usuarios;
      } catch (error) {
        this.error = error.details || error.message;
        this.users = [];
        throw error;
      } finally {
        this.loading = false;
      }
    },
    async createUser(userData) {
      const data = await criarUsuario({
        registro: Number(userData.registro),
        nome: userData.nome,
        email: userData.email,
        senha: userData.senha,
        role: userData.role,
      });
      await this.fetchUsers();
      return data.usuario;
    },
    async updateUser(registro, updates) {
      const data = await atualizarUsuario(registro, {
        nome: updates.nome,
        email: updates.email,
        role: updates.role,
        ativo: updates.ativo,
      });
      await this.fetchUsers();
      return data.usuario;
    },
    async softDeleteUser(registro) {
      await excluirUsuario(registro);
      await this.fetchUsers();
    },
    async resetarSenha(identificador, novaSenha, solicitante) {
      const data = await redefinirSenhaProfessor(identificador, novaSenha, solicitante);
      const usuario = this.users.find((item) => (item.registro ?? item.email) === identificador);
      if (usuario) usuario.deve_alterar_senha = true;
      return data.usuario;
    },
  },
});
