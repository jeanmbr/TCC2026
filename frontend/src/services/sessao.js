// Token JWT da sessão. Fica separado da store para o cliente HTTP usá-lo sem dependência circular.
const CHAVE_SESSAO = "tcc.sessao";

let sessao = restaurar();
let aoExpirar = null;

function valida(dados) {
  return dados && typeof dados.token === "string" && Number.isFinite(dados.expira_em) ? dados : null;
}

function restaurar() {
  try { return valida(JSON.parse(sessionStorage.getItem(CHAVE_SESSAO))); }
  catch (_) { return null; }
}

export function salvarSessao(token, expiraEm) {
  sessao = valida({ token, expira_em: Number(expiraEm) });
  try {
    if (sessao) sessionStorage.setItem(CHAVE_SESSAO, JSON.stringify(sessao));
    else sessionStorage.removeItem(CHAVE_SESSAO);
  } catch (_) {
    // Armazenamento bloqueado: a sessão vale só enquanto a página estiver aberta.
  }
}

export const limparSessao = () => salvarSessao(null, null);

// Considera expirado alguns segundos antes, para não enviar um token prestes a vencer.
export const sessaoValida = () => Boolean(sessao && sessao.expira_em * 1000 > Date.now() + 5000);

export const obterToken = () => (sessaoValida() ? sessao.token : null);

export function definirAoExpirar(callback) { aoExpirar = callback; }

export function notificarExpiracao() {
  limparSessao();
  if (typeof aoExpirar === "function") aoExpirar();
}
