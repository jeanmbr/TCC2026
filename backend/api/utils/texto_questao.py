import base64
import binascii
import hashlib
import re
from html.parser import HTMLParser


LIMITE_ENUNCIADO = 7000
LIMITE_ALTERNATIVA = 2000
LIMITE_IMAGENS = 3


class _ContadorConteudoHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.caracteres = 0
        self.imagens = 0
        self.fontes = []
        self.ignorar = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignorar = True
        elif tag == "img" and not self.ignorar:
            self.imagens += 1
            self.fontes.append(dict(attrs).get("src") or "")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.ignorar = False

    def handle_data(self, data):
        if not self.ignorar:
            self.caracteres += len(data)


class _ContadorTexto(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []
        self.imagens = 0

    def handle_starttag(self, tag, attrs):
        if tag == "img" and any(nome == "src" and valor for nome, valor in attrs):
            self.imagens += 1

    def handle_data(self, data):
        self.partes.append(data)


def _ler_conteudo(html):
    contador = _ContadorConteudoHTML()
    # O parser HTML do navegador normaliza quebras de linha desta mesma forma.
    contador.feed(html.replace("\r\n", "\n").replace("\r", "\n"))
    contador.close()
    return contador


def conteudo_preenchido(html):
    """Texto visível ou ao menos uma imagem: uma questão pode ser só uma figura."""
    if not isinstance(html, str):
        return False
    contador = _ContadorTexto()
    contador.feed(html)
    contador.close()
    return bool("".join(contador.partes).strip()) or contador.imagens > 0


def contar_caracteres(html):
    return _ler_conteudo(html).caracteres


def validar_conteudo_questao(html, limite, campo):
    conteudo = _ler_conteudo(html)
    if conteudo.caracteres > limite:
        raise ValueError(
            f"{campo} deve ter no máximo {limite} caracteres de texto, incluindo espaços e pontuação"
        )
    if conteudo.imagens > LIMITE_IMAGENS:
        raise ValueError(f"{campo} deve ter no máximo {LIMITE_IMAGENS} imagens")
    for fonte in conteudo.fontes:
        if fonte.strip().lower().startswith("data:") and not _imagem_embutida_valida(fonte):
            raise ValueError(f"{campo} tem uma imagem corrompida ou em formato não suportado (use PNG, JPEG, GIF ou WebP)")


# Assinaturas dos formatos aceitos pelo editor (PNG, JPEG, GIF e WebP).
_ASSINATURAS = {
    "png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n") and b"IEND\xaeB`\x82" in b[-64:],
    "jpeg": lambda b: b.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in b[-64:],
    "jpg": lambda b: b.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in b[-64:],
    "gif": lambda b: b[:6] in (b"GIF87a", b"GIF89a") and b.rstrip(b"\x00").endswith(b";"),
    "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP" and len(b) >= int.from_bytes(b[4:8], "little") + 8,
}
_DATA_URI = re.compile(r"data:image/([a-z]+);base64,(.*)", re.IGNORECASE | re.DOTALL)


def _imagem_embutida_valida(fonte):
    """Imagem embutida (data URI) completa: base64 íntegro e arquivo inteiro do formato declarado."""
    achado = _DATA_URI.fullmatch(fonte.strip())
    if not achado or achado.group(1).lower() not in _ASSINATURAS:
        return False
    try:
        dados = base64.b64decode(re.sub(r"\s+", "", achado.group(2)), validate=True)
    except (binascii.Error, ValueError):
        return False
    return bool(dados) and _ASSINATURAS[achado.group(1).lower()](dados)


# O Quill 2 grava cada espaço como &nbsp;, o que impede a quebra de linha.
# Mantém o &nbsp; apenas onde ele preserva espaços consecutivos; <pre> fica intacto.
_ESPACO_DURO = " "
_NBSP = re.compile("&nbsp;|&#160;|&#xa0;|" + _ESPACO_DURO, re.IGNORECASE)
_ESPACOS = re.compile("[ " + _ESPACO_DURO + "]+")
_TRECHO_PRE = re.compile(r"(<pre\b.*?</pre>)", re.IGNORECASE | re.DOTALL)


def _normalizar_trecho(html):
    html = _NBSP.sub(_ESPACO_DURO, html)
    return _ESPACOS.sub(
        lambda m: " " if len(m.group(0)) == 1 else " " + "&nbsp;" * (len(m.group(0)) - 1),
        html,
    )


def normalizar_espacos(html):
    if not isinstance(html, str):
        return html
    partes = _TRECHO_PRE.split(html)
    return "".join(parte if i % 2 else _normalizar_trecho(parte) for i, parte in enumerate(partes))


class _ExtratorTexto(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []

    def handle_data(self, data):
        self.partes.append(data)


def resumo_texto(html, limite=80):
    extrator = _ExtratorTexto()
    extrator.feed(html or "")
    texto = " ".join("".join(extrator.partes).split())
    return texto if len(texto) <= limite else texto[:limite].rstrip() + "…"


HASH_ENUNCIADO_VERSAO = 3
_ESPACO_EM_TAG = re.compile(r"\s*(<[^>]+>)\s*")


def hash_enunciado(html):
    """Chave curta e estável para o índice único: o HTML com imagens não cabe no índice.
    Espaços repetidos, &nbsp; e espaços junto às tags não diferenciam enunciados."""
    texto = _NBSP.sub(" ", str(html or ""))
    texto = " ".join(texto.split())
    texto = _ESPACO_EM_TAG.sub(lambda m: m.group(1), texto)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


# Todo texto de questão é gravado justificado, independentemente do alinhamento escolhido
# no editor. Só os atributos de alinhamento dos blocos mudam: negrito, itálico etc. ficam.
_BLOCO = re.compile(r"<(p|li|h[1-6]|blockquote|div)(\s[^>]*)?>", re.IGNORECASE)
_ATRIBUTO_CLASSE = re.compile(r"""\sclass\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
_ATRIBUTO_ESTILO = re.compile(r"""\sstyle\s*=\s*(["'])(.*?)\1""", re.IGNORECASE | re.DOTALL)
_TEXT_ALIGN = re.compile(r"(^|;)\s*text-align\s*:[^;]*", re.IGNORECASE)


def _justificar_tag(m):
    tag, atributos = m.group(1), m.group(2) or ""

    classe = _ATRIBUTO_CLASSE.search(atributos)
    classes = [c for c in (classe.group(2).split() if classe else []) if not c.startswith("ql-align-")]
    classes.append("ql-align-justify")
    atributos = _ATRIBUTO_CLASSE.sub("", atributos)

    estilo = _ATRIBUTO_ESTILO.search(atributos)
    declaracoes = _TEXT_ALIGN.sub(r"\1", estilo.group(2)) if estilo else ""
    declaracoes = "; ".join(d.strip() for d in declaracoes.split(";") if d.strip())
    declaracoes = (declaracoes + "; " if declaracoes else "") + "text-align: justify;"
    atributos = _ATRIBUTO_ESTILO.sub("", atributos)

    return f'<{tag} class="{" ".join(classes)}" style="{declaracoes}"{atributos.rstrip()}>'


def justificar_html(html):
    if not isinstance(html, str) or not html.strip():
        return html
    partes = _TRECHO_PRE.split(html)
    convertido = "".join(parte if i % 2 else _BLOCO.sub(_justificar_tag, parte) for i, parte in enumerate(partes))
    # Texto solto, sem parágrafo (ex.: enviado por outro cliente), também é justificado.
    if not _BLOCO.search(convertido):
        convertido = f'<p class="ql-align-justify" style="text-align: justify;">{convertido}</p>'
    return convertido
