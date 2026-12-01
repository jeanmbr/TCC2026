import { api } from "./api";

// Formatos aceitos pela API: Excel (atual, 97-2003, modelos e macros), LibreOffice e CSV.
export const EXTENSOES_PLANILHA = [".xlsx", ".xlsm", ".xltx", ".xltm", ".xls", ".ods", ".csv"];

export const planilhaValida = (arquivo) =>
  Boolean(arquivo?.name) && EXTENSOES_PLANILHA.some((extensao) => arquivo.name.toLowerCase().endsWith(extensao));

const enviar = (rota, arquivo) => {
  const form = new FormData();
  form.append("arquivo", arquivo);
  return api(rota, { method: "POST", body: form });
};

// Formato alunos.csv: ALUNO, NOME_ALUNO, TURMA_PREF, SERIE, SIT, ALUNO_EMAIL, LEGAL_EMAIL.
export const importarAlunos = (arquivo) => enviar("/alunos/excel", arquivo);

// Formato: TURMA; DISCIPLINA; NOME_DISCIPLINA; REGISTRO_DOCENTE; NOME_DOCENTE; E_MAIL.
export const importarDisciplinas = (arquivo) => enviar("/disciplinas/excel", arquivo);
