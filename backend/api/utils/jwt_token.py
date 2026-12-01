"""Geração e validação dos tokens JWT (HS256) da API."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from api.utils.resposta_erro_http import resposta_erro_http

ALGORITMO = "HS256"
EMISSOR = "corretor-api"

_segredo_gerado = None


def _segredo():
    global _segredo_gerado
    segredo = os.getenv("JWT_SECRET")
    if segredo:
        return segredo
    if _segredo_gerado is None:
        # Sem JWT_SECRET, os tokens deixam de valer quando a API reinicia.
        print(" AVISO: JWT_SECRET não configurado; usando um segredo temporário.")
        _segredo_gerado = secrets.token_urlsafe(48)
    return _segredo_gerado


def _horas_validade():
    try:
        horas = float(os.getenv("JWT_EXPIRACAO_HORAS", "8"))
    except ValueError:
        horas = 8
    return horas if horas > 0 else 8


def versao_senha(hash_senha):
    """Impressão digital curta do hash da senha: trocar a senha invalida os tokens antigos."""
    return hashlib.sha256(str(hash_senha or "").encode()).hexdigest()[:16]


def gerar_token(usuario: dict) -> dict:
    agora = datetime.now(timezone.utc)
    expira = agora + timedelta(hours=_horas_validade())
    payload = {
        "sub": (str(usuario["registro"]) if usuario.get("registro") is not None
                else "email:" + usuario["email"].strip().lower()),
        "nome": usuario["nome"],
        "role": usuario["role"],
        "sv": versao_senha(usuario.get("senha")),
        "iss": EMISSOR,
        "iat": agora,
        "exp": expira,
    }
    return {
        "token": jwt.encode(payload, _segredo(), algorithm=ALGORITMO),
        "expira_em": int(expira.timestamp()),
    }


def decodificar_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, _segredo(), algorithms=[ALGORITMO], issuer=EMISSOR,
            options={"require": ["sub", "role", "exp", "iat", "iss"]},
        )
    except jwt.ExpiredSignatureError:
        raise resposta_erro_http(401, "Sessão expirada. Entre novamente.", {"codigo": "TOKEN_EXPIRADO"})
    except jwt.InvalidTokenError:
        raise resposta_erro_http(401, "Token inválido. Entre novamente.", {"codigo": "TOKEN_INVALIDO"})
