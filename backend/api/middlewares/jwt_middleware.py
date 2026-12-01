"""Autenticação JWT global da API e autorização por perfil."""
import re

from flask import g, request
from werkzeug.exceptions import NotFound

from api.modelos.usuario import Usuario
from api.utils.jwt_token import decodificar_token, versao_senha
from api.utils.resposta_erro_http import resposta_erro_http

PROFESSOR = "Professor"
PROCESSO = "Processo pedagógico"
TODOS = (PROFESSOR, PROCESSO)

ROTAS_PUBLICAS = {("POST", "/api/v1/usuarios/login")}

# (métodos, padrão da rota, perfis permitidos). A primeira regra que casar vale.
REGRAS = [
    (("PATCH",), r"/api/v1/usuarios/[^/]+/alterar-senha", TODOS),
    (("GET", "POST", "PUT", "DELETE"), r"/api/v1/usuarios/.*", (PROCESSO,)),
    (("GET",), r"/api/v1/(alunos|disciplinas|questoes)/.*", TODOS),
    (("POST", "PUT", "DELETE"), r"/api/v1/(alunos|disciplinas)/.*", (PROCESSO,)),
    (("POST", "PUT", "DELETE"), r"/api/v1/questoes/.*", (PROFESSOR,)),
    (("PATCH",), r"/api/v1/provas/[^/]+/(adicionar-questoes|enviar)", (PROFESSOR,)),
    (("GET",), r"/api/v1/provas/", TODOS),
    (("GET", "POST", "PUT", "PATCH", "DELETE"), r"/api/v1/provas/.*", (PROCESSO,)),
]


def perfis_permitidos(metodo, caminho):
    # "/api/v1/provas" e "/api/v1/provas/" são a mesma rota de listagem.
    if re.fullmatch(r"/api/v1/[^/]+", caminho):
        caminho += "/"
    for metodos, padrao, perfis in REGRAS:
        if metodo in metodos and re.fullmatch(padrao, caminho):
            return perfis
    return ()


def configurar_jwt(app, usuario_dao):
    @app.before_request
    def validar_token():
        caminho = request.path
        if request.method == "OPTIONS" or not caminho.startswith("/api/v1/"):
            return None
        if (request.method, caminho.rstrip("/")) in ROTAS_PUBLICAS:
            return None

        cabecalho = request.headers.get("Authorization", "")
        tipo, _, token = cabecalho.partition(" ")
        if tipo.lower() != "bearer" or not token.strip():
            raise resposta_erro_http(401, "Autenticação necessária. Entre novamente.", {"codigo": "TOKEN_AUSENTE"})
        dados = decodificar_token(token.strip())

        try:
            if dados["sub"].startswith("email:"):
                usuario = usuario_dao.buscar_por_email(dados["sub"][6:])
            else:
                consulta = Usuario()
                consulta.registro = int(dados["sub"])
                usuario = usuario_dao.login(consulta)
        except (TypeError, ValueError):
            raise resposta_erro_http(401, "Token inválido. Entre novamente.", {"codigo": "TOKEN_INVALIDO"})
        # Usuário desativado, perfil alterado ou senha trocada invalidam o token.
        if (not usuario or usuario.get("role") != dados.get("role")
                or versao_senha(usuario.get("senha")) != dados.get("sv")):
            raise resposta_erro_http(401, "Sessão inválida. Entre novamente.", {"codigo": "TOKEN_REVOGADO"})

        g.usuario = {"registro": usuario.get("registro"), "email": usuario.get("email"),
                     "nome": usuario["nome"], "role": usuario["role"]}

        perfis = perfis_permitidos(request.method, caminho)
        # Endereço inexistente (ou método não suportado) responde 404/405, não "sem permissão".
        if request.routing_exception is not None:
            raise request.routing_exception
        # Os arquivos estáticos ficam na raiz (static_url_path=""): sob /api/v1 isso é rota inexistente.
        if request.endpoint == "static":
            raise NotFound()
        if usuario["role"] not in perfis:
            raise resposta_erro_http(403, "Seu perfil não tem permissão para esta operação.", {"codigo": "SEM_PERMISSAO"})

        troca_senha = re.fullmatch(r"/api/v1/usuarios/([^/]+)/alterar-senha", caminho)
        if (usuario["role"] == PROFESSOR and usuario.get("deve_alterar_senha", True) is not False
                and not troca_senha):
            raise resposta_erro_http(403, "Defina uma nova senha antes de continuar.", {"codigo": "TROCA_SENHA_PENDENTE"})

        if troca_senha:
            corpo = request.get_json(silent=True) or {}
            dados_usuario = corpo.get("usuario") if isinstance(corpo, dict) else None
            redefinicao = isinstance(dados_usuario, dict) and "solicitante" in dados_usuario
            if redefinicao and usuario["role"] != PROCESSO:
                raise resposta_erro_http(403, "Somente o processo pedagógico pode redefinir senhas.")
            if not redefinicao:
                alvo = troca_senha.group(1)
                proprio = (alvo.lower() == str(usuario.get("email", "")).lower() if "@" in alvo
                           else alvo.isdigit() and usuario.get("registro") is not None
                           and int(alvo) == usuario["registro"])
                if not proprio:
                    raise resposta_erro_http(403, "Você só pode alterar a sua própria senha.")
        return None
