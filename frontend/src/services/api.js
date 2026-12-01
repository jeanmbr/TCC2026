import { notificarExpiracao, obterToken } from "./sessao";

const baseUrl = (process.env.VUE_APP_API_BASE_URL || "/corretor/api/v1").replace(/\/$/, "");
const ROTAS_PUBLICAS = ["/usuarios/login"];

export class ApiError extends Error {
  constructor(message, status, details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

const MENSAGENS_STATUS = {
  413: "O conteúdo enviado é grande demais. Reduza o tamanho ou a quantidade de imagens e tente novamente.",
  502: "O servidor está indisponível no momento. Tente novamente em instantes.",
  503: "O servidor está indisponível no momento. Tente novamente em instantes.",
  504: "O servidor demorou para responder. Tente novamente.",
};

export async function api(path, options = {}) {
  const headers = { Accept: "application/json", ...options.headers };
  const requestOptions = { ...options, headers };
  const publica = ROTAS_PUBLICAS.some((rota) => path.startsWith(rota));

  if (!publica) {
    const token = obterToken();
    if (!token) {
      notificarExpiracao();
      throw new ApiError("Sessão expirada. Entre novamente.", 401);
    }
    headers.Authorization = `Bearer ${token}`;
  }

  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    requestOptions.body = JSON.stringify(options.body);
  }

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, requestOptions);
  } catch (error) {
    throw new ApiError("Não foi possível conectar ao servidor.", 0, error.message);
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch (_) {
    throw new ApiError(MENSAGENS_STATUS[response.status] || "O servidor retornou uma resposta inválida.", response.status);
  }

  if (response.status === 401 && !publica) {
    notificarExpiracao();
    throw new ApiError(payload?.mensagem || "Sessão expirada. Entre novamente.", 401);
  }

  if (!response.ok || !payload.sucesso) {
    const details = payload?.erro?.detalhes || payload?.erro?.mensagem || payload?.erro || null;
    throw new ApiError(payload?.mensagem || MENSAGENS_STATUS[response.status] || "Não foi possível concluir a operação.", response.status,
      typeof details === "object" && details?.codigo && Object.keys(details).length === 1 ? null : details);
  }

  return payload.data;
}
