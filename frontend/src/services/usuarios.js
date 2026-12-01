import { api } from "./api";

export const listarUsuarios = (params = {}) => {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== "" && value !== null && value !== undefined),
  );
  return api(`/usuarios/${query.size ? `?${query.toString()}` : ""}`);
};

// Aceita o registro (número) ou o e-mail cadastrado.
export const autenticarUsuario = (identificador, senha) => {
  const texto = String(identificador ?? "").trim();
  const usuario = texto.includes("@") ? { email: texto.toLowerCase(), senha } : { registro: Number(texto), senha };
  return api("/usuarios/login", { method: "POST", body: { usuario } });
};

export const alterarSenha = (registro, senha_atual, nova_senha) =>
  api(`/usuarios/${encodeURIComponent(registro)}/alterar-senha`, { method: "PATCH", body: { usuario: { senha_atual, nova_senha } } });

export const redefinirSenhaProfessor = (identificador, nova_senha, solicitante) =>
  api(`/usuarios/${encodeURIComponent(identificador)}/alterar-senha`, {
    method: "PATCH", body: { usuario: { nova_senha, solicitante } },
  });

export const criarUsuario = (usuario) => api("/usuarios/", { method: "POST", body: { usuario } });

export const atualizarUsuario = (registro, usuario) =>
  api(`/usuarios/${encodeURIComponent(registro)}`, { method: "PUT", body: { usuario } });

export const excluirUsuario = (registro) => api(`/usuarios/${encodeURIComponent(registro)}`, { method: "DELETE" });
