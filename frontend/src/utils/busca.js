// Comparação para buscas: ignora maiúsculas, acentos e espaços repetidos.
export const normalizarBusca = (texto) =>
  String(texto ?? "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();

const palavras = (texto) => normalizarBusca(texto).split(/[^a-z0-9]+/).filter(Boolean);

// 0 = o termo começa com o texto; 1 = alguma palavra começa com o texto; -1 = não combina.
const relevancia = (valor, termo) => {
  const normalizado = normalizarBusca(valor);
  if (normalizado.startsWith(termo)) return 0;
  // Texto com várias palavras ("lin port"): cada palavra digitada deve iniciar uma palavra do termo, em ordem.
  const digitadas = termo.split(" ");
  const doTermo = palavras(valor);
  let posicao = 0;
  for (const digitada of digitadas) {
    while (posicao < doTermo.length && !doTermo[posicao].startsWith(digitada)) posicao += 1;
    if (posicao === doTermo.length) return -1;
    posicao += 1;
  }
  return 1;
};

// Sugestões como no Chrome: a opção aparece quando o termo ou alguma de suas palavras
// COMEÇA com o que foi digitado ("ge" acha "Geografia" e "Biologia Geral", mas não "Álgebra").
// Quem começa com o texto vem primeiro; a ordem original é mantida dentro de cada grupo.
export const filtrarPorPrefixo = (opcoes, digitado) => {
  const termo = normalizarBusca(digitado);
  if (!termo) return opcoes;
  return opcoes
    .map((opcao, indice) => {
      const notas = (opcao.termos || [opcao.rotulo]).map((valor) => relevancia(valor, termo)).filter((nota) => nota >= 0);
      return { opcao, indice, nota: notas.length ? Math.min(...notas) : -1 };
    })
    .filter((item) => item.nota >= 0)
    .sort((a, b) => a.nota - b.nota || a.indice - b.indice)
    .map((item) => item.opcao);
};

// A API devolve um registro por matéria/turma/professor; nas escolhas cada código aparece uma vez só.
export const disciplinasUnicas = (disciplinas = []) => {
  const porCodigo = new Map();
  for (const disciplina of disciplinas) {
    const codigo = String(disciplina?.codigo_disciplina || "").trim().toUpperCase();
    if (!codigo || !disciplina?.nome_disciplina || porCodigo.has(codigo)) continue;
    porCodigo.set(codigo, { ...disciplina, codigo_disciplina: codigo });
  }
  return [...porCodigo.values()].sort((a, b) => a.nome_disciplina.localeCompare(b.nome_disciplina, "pt-BR"));
};

// Opções do CampoBusca para matérias: valor = código, busca por nome ou código.
export const opcoesDeDisciplinas = (disciplinas = []) =>
  disciplinasUnicas(disciplinas).map((disciplina) => ({
    valor: disciplina.codigo_disciplina,
    rotulo: disciplina.nome_disciplina,
    detalhe: `Código ${disciplina.codigo_disciplina}`,
    termos: [disciplina.nome_disciplina, disciplina.codigo_disciplina],
  }));
