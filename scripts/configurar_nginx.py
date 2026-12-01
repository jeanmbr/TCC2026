"""Publica o corretor no nginx sem mexer nos outros sistemas do servidor.

Uso (root): python3 configurar_nginx.py DOMINIO CAMINHO_DO_SNIPPET
            nginx -T | python3 configurar_nginx.py --tem-https DOMINIO
Faz copia de seguranca, valida com "nginx -t" e desfaz tudo se algo falhar.
"""
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

NGINX = Path("/etc/nginx")
SNIPPET = NGINX / "snippets" / "corretor.conf"
NOVO_SITE = NGINX / "conf.d" / "corretor.conf"
BACKUPS = Path("/var/backups/corretor-nginx")
INCLUDE = "include /etc/nginx/snippets/corretor.conf;"


def mascarar(texto):
    """Troca comentarios e textos entre aspas por espacos, sem mudar as posicoes."""
    return re.sub(r'(?:(?<=\s)|^)#[^\n]*|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'',
                  lambda m: " " * len(m.group(0)), texto, flags=re.M)


def fim_do_bloco(mascara, abre):
    nivel = 0
    for i in range(abre, len(mascara)):
        if mascara[i] == "{":
            nivel += 1
        elif mascara[i] == "}":
            nivel -= 1
            if nivel == 0:
                return i
    raise ValueError("chaves desbalanceadas na configuracao do nginx")


def blocos_server(texto, dominio):
    """[(abre, fecha, https)] dos blocos server que atendem o dominio."""
    mascara = mascarar(texto)
    achados = []
    for m in re.finditer(r"(?<![\w$-])server\s*\{", mascara):
        abre = m.end() - 1
        fecha = fim_do_bloco(mascara, abre)
        nomes = []
        for n in re.finditer(r"(?<![\w$-])server_name\s[^;]*;", mascara[abre:fecha]):
            # Le o texto original: o nome pode estar entre aspas.
            trecho = texto[abre + n.start():abre + n.end() - 1]
            nomes += [parte.strip("\"'") for parte in trecho.split()[1:]]
        if dominio in nomes:
            https = bool(re.search(r"\blisten\s[^;]*\b443\b", mascara[abre:fecha]))
            achados.append((abre, fecha, https))
    return achados


def limpar_corretor(corpo):
    """Remove locations /corretor e includes antigos do corpo de um bloco server."""
    while True:
        mascara = mascarar(corpo)
        m = re.search(r"[ \t]*(?<![\w$-])location\s+(?:(?:=|\^~)\s*)?/corretor(?:/[^\s{]*)?\s*\{", mascara)
        if not m:
            break
        fim = fim_do_bloco(mascara, m.end() - 1) + 1
        corpo = corpo[:m.start()] + re.sub(r"\A[ \t]*\r?\n", "", corpo[fim:])
    return re.sub(r"(?m)^[ \t]*include\s+\S*snippets/corretor\.conf;[ \t]*\r?\n?", "", corpo)


def transformar(texto, dominio, somente_https):
    for abre, fecha, https in reversed(blocos_server(texto, dominio)):
        if somente_https and not https:
            continue
        corpo = limpar_corretor(texto[abre + 1:fecha]).rstrip()
        texto = f"{texto[:abre + 1]}{corpo}\n\n    {INCLUDE}\n{texto[fecha:]}"
    return texto


def site_novo(dominio):
    cert = Path(f"/etc/letsencrypt/live/{dominio}")
    corpo = f"    location = / {{ return 302 /corretor/; }}\n\n    {INCLUDE}\n"
    if not (cert / "fullchain.pem").exists():
        return f"server {{\n    listen 80;\n    server_name {dominio};\n\n{corpo}}}\n"
    return (f"server {{\n    listen 80;\n    server_name {dominio};\n    return 301 https://$host$request_uri;\n}}\n\n"
            f"server {{\n    listen 443 ssl;\n    server_name {dominio};\n"
            f"    ssl_certificate {cert.as_posix()}/fullchain.pem;\n"
            f"    ssl_certificate_key {cert.as_posix()}/privkey.pem;\n\n{corpo}}}\n")


def arquivos_ativos():
    candidatos = [NGINX / "nginx.conf", *sorted((NGINX / "sites-enabled").glob("*")),
                  *sorted((NGINX / "conf.d").glob("*.conf"))]
    # resolve() segue os atalhos de sites-enabled e evita repeticoes.
    return list(dict.fromkeys(a.resolve() for a in candidatos if a.is_file()))


def nginx_ok():
    r = subprocess.run(["nginx", "-t"], capture_output=True, text=True)
    return r.returncode == 0, r.stderr


def main(dominio, origem):
    ok, erro = nginx_ok()
    if not ok:
        sys.exit(f"[ERRO] O nginx ja estava com problema antes da instalacao; nada foi alterado.\n{erro}")

    textos = {a: a.read_bytes().decode("latin-1") for a in arquivos_ativos()}
    blocos = {a: blocos_server(t, dominio) for a, t in textos.items()}
    https = any(b[2] for lista in blocos.values() for b in lista)
    mudancas = {a: transformar(t, dominio, https) for a, t in textos.items() if blocos[a]}
    mudancas = {a: t for a, t in mudancas.items() if t != textos[a]}
    if not any(blocos.values()):
        mudancas[NOVO_SITE] = site_novo(dominio)
    mudancas[SNIPPET] = Path(origem).read_text(encoding="utf-8").replace("\r\n", "\n")

    pasta = BACKUPS / time.strftime("%Y%m%d-%H%M%S")
    originais = {}
    for destino in mudancas:
        originais[destino] = destino.read_bytes() if destino.exists() else None
        if originais[destino] is not None:
            copia = pasta / destino.as_posix().replace(":", "").lstrip("/")
            copia.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destino, copia)
    try:
        for destino, texto in mudancas.items():
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(texto.encode("latin-1", "replace"))
        ok, erro = nginx_ok()
        if not ok:
            raise RuntimeError(erro)
    except Exception as falha:
        for destino, conteudo in originais.items():
            if conteudo is None:
                destino.unlink(missing_ok=True)
            else:
                destino.write_bytes(conteudo)
        sys.exit(f"[ERRO] A configuracao do nginx foi desfeita, nada mudou no servidor:\n{falha}")
    for destino in mudancas:
        print(f"[OK] nginx: {destino}")
    if pasta.exists():
        print(f"[OK] Copia de seguranca do nginx: {pasta}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if sys.argv[1] == "--tem-https":
        config = sys.stdin.buffer.read().decode("latin-1")
        sys.exit(0 if any(b[2] for b in blocos_server(config, sys.argv[2])) else 1)
    main(sys.argv[1], sys.argv[2])
