import { api } from "./api";

export const excluirTodosProfessores = (confirmacao) =>
  api("/usuarios/professores/todos", { method: "DELETE", body: { confirmacao } });

export const excluirTodosAlunos = (confirmacao) =>
  api("/alunos/todos", { method: "DELETE", body: { confirmacao } });
