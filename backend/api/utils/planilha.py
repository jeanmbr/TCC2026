"""Leitura das planilhas de importação (.xlsx ou .csv) com cabeçalhos normalizados."""
import io
import re
import unicodedata

import pandas as pd

from api.utils.resposta_erro_http import resposta_erro_http

# Formatos do Excel (atual e 97-2003), modelos/macros, LibreOffice e CSV.
EXTENSOES = (".xlsx", ".xlsm", ".xltx", ".xltm", ".xls", ".ods", ".csv")

# Leitor do pandas para cada formato. .xls precisa de xlrd; .ods precisa de odfpy.
_MOTORES = {".xls": ("xlrd", "xlrd"), ".ods": ("odf", "odfpy")}


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c))


def normalizar_cabecalho(nome):
    """'matrícula' -> 'MATRICULA'; 'E-mail' -> 'E_MAIL'; 'Nome do aluno' -> 'NOME_DO_ALUNO'."""
    texto = sem_acento(nome).strip().upper()
    return re.sub(r"[^A-Z0-9]+", "_", texto).strip("_")


def normalizar_nome(texto):
    """Comparação de nomes de pessoas: sem acento, minúsculo e espaços simples."""
    return " ".join(sem_acento(texto).lower().split())


def _ler_csv(conteudo: bytes):
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            texto = conteudo.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise resposta_erro_http(400, "Arquivo CSV ilegível", {"mensagem": "Salve o arquivo em UTF-8 e tente novamente"})
    primeira_linha = texto.split("\n", 1)[0]
    separador = ";" if primeira_linha.count(";") > primeira_linha.count(",") else ","
    return pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, keep_default_na=False, skipinitialspace=True)


def ler_planilha(arquivo, nome_arquivo=""):
    """Aceita um arquivo enviado (FileStorage) ou um DataFrame já lido."""
    if isinstance(arquivo, pd.DataFrame):
        df = arquivo.copy()
    else:
        nome = (nome_arquivo or getattr(arquivo, "filename", "") or "").lower()
        extensao = next((ext for ext in EXTENSOES if nome.endswith(ext)), None)
        if extensao is None:
            raise resposta_erro_http(400, "Formato inválido",
                                     {"mensagem": f"Envie uma planilha {', '.join(EXTENSOES)}"})
        try:
            if extensao == ".csv":
                df = _ler_csv(arquivo.read())
            else:
                motor, pacote = _MOTORES.get(extensao, ("openpyxl", "openpyxl"))
                conteudo = io.BytesIO(arquivo.read())
                df = pd.read_excel(conteudo, dtype=str, keep_default_na=False, engine=motor)
        except resposta_erro_http:
            raise
        except ImportError:
            raise resposta_erro_http(500, "Leitor de planilha não instalado no servidor",
                                     {"mensagem": f"Instale o pacote '{pacote}' (requirements.txt) para ler arquivos {extensao}"})
        except Exception as erro:
            raise resposta_erro_http(400, "Não foi possível ler a planilha", {"mensagem": str(erro)})

    df.columns = [normalizar_cabecalho(coluna) for coluna in df.columns]
    df = df.fillna("")
    for coluna in df.columns:
        df[coluna] = df[coluna].map(lambda valor: "" if valor is None else str(valor).strip())
    # Linhas totalmente vazias (comuns no fim de planilhas) são ignoradas.
    return df[df.apply(lambda linha: any(linha.values), axis=1)] if len(df) else df


def aplicar_apelidos(df, apelidos: dict):
    """Renomeia cabeçalhos alternativos para o nome interno (o primeiro encontrado vence)."""
    renomear = {}
    for coluna in df.columns:
        destino = apelidos.get(coluna)
        if destino and destino not in renomear.values() and destino not in df.columns:
            renomear[coluna] = destino
    return df.rename(columns=renomear)


def exigir_colunas(df, obrigatorias, rotulos):
    faltantes = [rotulos.get(coluna, coluna) for coluna in obrigatorias if coluna not in df.columns]
    if faltantes:
        raise resposta_erro_http(400, "Planilha inválida", {"mensagem": f"Colunas ausentes: {', '.join(faltantes)}"})


def inteiro(valor):
    texto = str(valor).strip()
    # Excel costuma entregar números como "50230616.0".
    if re.fullmatch(r"\d+\.0+", texto):
        texto = texto.split(".")[0]
    return int(texto)
