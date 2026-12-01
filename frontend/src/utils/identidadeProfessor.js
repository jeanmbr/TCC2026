export const identificadorProfessor = (professor) => professor?.registro ?? professor?.email;

export function mesmoProfessor(a, b) {
  if (a?.registro != null && b?.registro != null) return String(a.registro) === String(b.registro);
  return Boolean(a?.email && b?.email && a.email.toLowerCase() === b.email.toLowerCase());
}

// Questões antigas guardam só o nome do autor; as novas têm registro/e-mail.
export function autorDaQuestao(questao, usuario) {
  const autor = questao?.professor;
  if (autor?.registro != null || autor?.email) return mesmoProfessor(autor, usuario);
  return Boolean(autor?.nome) && autor.nome === usuario?.nome;
}
