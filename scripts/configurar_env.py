"""Completa o backend/.env sem apagar o que ja existe. Le os dados do banco do ambiente."""
import os
import re
import secrets
import sys
from pathlib import Path


def completar(texto, uri="", nome=""):
    def valor(chave):
        # Como no python-dotenv, vale a ultima ocorrencia.
        achados = re.findall(rf"(?m)^[ \t]*(?:export[ \t]+)?{chave}[ \t]*=[ \t]*(.*?)[ \t]*$", texto)
        return achados[-1].strip("'\"") if achados else None

    def definir(texto, chave, novo):
        linha = f"{chave}={novo}"
        padrao = rf"(?m)^[ \t]*(?:export[ \t]+)?{chave}[ \t]*=.*$"
        if re.search(padrao, texto):
            return re.sub(padrao, lambda _: linha, texto)
        return (texto.rstrip("\n") + "\n" + linha + "\n").lstrip("\n")

    for dado in (uri, nome):
        if any(c in dado for c in "'\\\n\r"):
            raise ValueError("Os dados do banco nao podem conter apostrofo, barra invertida ou quebra de linha")
    for chave, dado in (("URI_BD", uri), ("NOME_BD", nome)):
        if dado:
            texto = definir(texto, chave, f"'{dado}'")
    texto = definir(texto, "PORTA", "3005")
    if not valor("JWT_SECRET"):
        texto = definir(texto, "JWT_SECRET", secrets.token_urlsafe(48))
    if valor("TRUSTED_PROXY_HOPS") in (None, "", "0"):
        texto = definir(texto, "TRUSTED_PROXY_HOPS", "1")
    return texto


if __name__ == "__main__":
    arquivo = Path(sys.argv[1])
    atual = arquivo.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    try:
        novo = completar(atual, os.environ.get("TCC_URI_BD", ""), os.environ.get("TCC_NOME_BD", ""))
    except ValueError as erro:
        sys.exit(f"[ERRO] {erro}")
    # Grava de uma vez (arquivo temporario + troca) e so o dono consegue ler.
    temporario = arquivo.with_name(".env.novo")
    temporario.unlink(missing_ok=True)
    descritor = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as saida:
        saida.write(novo)
    temporario.replace(arquivo)
