from api.modelos.usuario import Usuario
from api.DAOs.usuario_dao import Usuario_dao

from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.jwt_token import gerar_token
from api.utils.confirmacao_exclusao import exigir_confirmacao_exclusao
import pandas as pd

class Usuario_service:
    def __init__(self, usuario_dao_dependency: Usuario_dao):
        print(" usuario_service.__init__()")
        self.__usuario_dao = usuario_dao_dependency

    _CAMPOS_USUARIO = [
        "nome",
        "email",
        "role"
    ]

    def login (self, json_usuario: dict) -> dict:
        print("usuario_service.login()")

        obj_usuario = Usuario()
        senha_digitada = json_usuario.get("senha")
        identificador = json_usuario.get("email") or json_usuario.get("registro")

        # O login aceita o registro numérico ou o e-mail cadastrado.
        if isinstance(identificador, str) and "@" in identificador:
            usuario_db = self.__usuario_dao.buscar_por_email(identificador.strip().lower())
        else:
            try:
                obj_usuario.registro = int(str(identificador).strip())
            except (TypeError, ValueError):
                raise resposta_erro_http(401, "Usuário ou senha inválidos",
                                         {"mensagem": "Não foi possível realizar autenticação"})
            usuario_db = self.__usuario_dao.login(obj_usuario)

        if not usuario_db or not usuario_db.get("senha"):
            raise resposta_erro_http(
                401,
                "Usuário ou senha inválidos",
                {"mensagem": "Não foi possível realizar autenticação"}
            )
        
        obj_usuario.set_senha_hash(usuario_db["senha"])

        if not isinstance(senha_digitada, str) or not obj_usuario.verificar_senha(senha_digitada):
            raise resposta_erro_http(
                401,
                "Usuário ou senha inválidos",
                {"mensagem": "Não foi possível realizar autenticação"}
            )
        
        sessao = gerar_token(usuario_db)
        return{
            'usuario': {
                'registro': usuario_db["registro"],
                'nome': usuario_db["nome"],
                'email':usuario_db["email"],
                'role':usuario_db["role"],
                'deve_alterar_senha': usuario_db.get("deve_alterar_senha", True)
            },
            'token': sessao["token"],
            'expira_em': sessao["expira_em"]
        }
        
    def importar_excel(self, df) ->int:
        print("usuario_service.importar_excel()")

        docs = []
        
        inseridos = 0

        for _, linha in df.iterrows():
            if linha.isnull().any():
                print(" Linha com valor nulo:", linha)
                continue
            try:
                doc = self._ler_linha(linha)

                if doc:
                    docs.append(doc)
                    inseridos += 1
                else:
                    continue

            except Exception as e:
                print(f"Erro na linha: {linha} → {e}")
                continue

        if docs:
            self.__usuario_dao.importar_excel(docs)

        return inseridos

    def criar_professores_importados(self, professores: list) -> dict:
        """
        professores: [{"nome", "email", "registro" opcional}] sem repetição de e-mail.
        Cria os que não existem com cargo Professor, registro informado ou vazio e senha inicial = e-mail
        (troca obrigatória no primeiro acesso). Atualiza nomes dos professores existentes sem
        alterar credenciais ou ativação. Não exclui docentes ausentes da planilha.
        Retorna {email: usuário} de todos (novos e existentes).
        """
        print("usuario_service.criar_professores_importados()")
        existentes = self.__usuario_dao.buscar_por_emails([p["email"] for p in professores])
        solicitados = {p["registro"] for p in professores if p.get("registro") is not None}
        por_registro = self.__usuario_dao.buscar_por_registros(solicitados)
        erros = {}
        novos = []
        alterados = []
        for professor in professores:
            email, registro = professor["email"], professor.get("registro")
            existente = existentes.get(email)
            if existente:
                if registro is not None and existente["registro"] != registro:
                    erros[email] = f"E_MAIL já cadastrado com registro {existente['registro']}; REGISTRO_DOCENTE não corresponde"
                elif existente.get("role") != "Professor" or not existente.get("ativo"):
                    erros[email] = "E_MAIL pertence a uma conta inativa ou de outro perfil"
                elif existente.get("nome") != professor["nome"]:
                    alterados.append({"email": email, "nome": professor["nome"]})
                continue
            if registro in por_registro:
                erros[email] = f"REGISTRO_DOCENTE {registro} já pertence a outro usuário"
                continue
            obj = Usuario()
            if registro is not None:
                obj.registro = registro
            obj.nome = professor["nome"]
            obj.email = professor["email"]
            obj.role = "Professor"
            obj.ativo = True
            obj.definir_senha_inicial(obj.email)
            doc = self.__usuario_dao.set_doc(obj)
            doc.update(registro=obj.registro, senha=obj.senha, deve_alterar_senha=True, origem="importacao")
            novos.append(doc)

        self.__usuario_dao.criar_professores_importados(novos)
        atualizados = self.__usuario_dao.atualizar_nomes_professores_importados(alterados) if alterados else 0
        # Relê para usar o que realmente ficou gravado (importações simultâneas não duplicam e-mail).
        gravados = self.__usuario_dao.buscar_por_emails([p["email"] for p in professores])
        esperados = {p["email"]: p["registro"] for p in novos}
        usuarios = {}
        for professor in professores:
            email = professor["email"]
            if email in erros:
                continue
            usuario = gravados.get(email)
            esperado = professor.get("registro") or esperados.get(email)
            if not usuario or (esperado is not None and usuario["registro"] != esperado):
                erros[email] = "Cadastro não confirmado: conflito de REGISTRO_DOCENTE ou E_MAIL"
            else:
                usuarios[email] = usuario
        criados = [
            {"registro": gravados[d["email"]]["registro"], "nome": gravados[d["email"]]["nome"], "email": d["email"]}
            for d in novos if d["email"] in usuarios and usuarios[d["email"]]["registro"] == d["registro"]
        ]
        return {"usuarios": usuarios, "criados": criados, "atualizados": atualizados, "erros": erros}

    def alterar_senha(self, registro, dados):
        alvo = Usuario()
        if isinstance(registro, str) and "@" in registro:
            usuario_db = self.__usuario_dao.buscar_por_email(registro)
        else:
            registro = int(registro)
            alvo.registro = registro
            usuario_db = self.__usuario_dao.login(alvo)
        if not usuario_db:
            raise resposta_erro_http(404, "Usuário ativo não encontrado")
        if not usuario_db.get("senha"):
            raise resposta_erro_http(409, "Usuário sem senha cadastrada; corrija o cadastro")

        redefinicao = "solicitante" in dados
        if redefinicao:
            credenciais = dados["solicitante"]
            solicitante = self.login(credenciais)["usuario"]
            if solicitante["role"] != "Processo pedagógico" or usuario_db["role"] != "Professor":
                raise resposta_erro_http(403, "Somente o processo pedagógico pode redefinir a senha de um professor")
        else:
            alvo.set_senha_hash(usuario_db["senha"])
            if not alvo.verificar_senha(dados["senha_atual"]):
                raise resposta_erro_http(401, "Senha atual inválida")

        nova_senha = Usuario()
        nova_senha.senha = dados["nova_senha"]
        alvo.set_senha_hash(usuario_db["senha"])
        if alvo.verificar_senha(nova_senha.senha):
            raise resposta_erro_http(400, "A nova senha deve ser diferente da senha atual")
        nova_senha.gerar_hash_senha()
        if not self.__usuario_dao.alterar_senha(
            registro, nova_senha.senha, redefinicao, usuario_db["senha"]
        ):
            raise resposta_erro_http(409, "O usuário foi alterado durante a operação; tente novamente")
        resultado = {"registro": usuario_db.get("registro"), "deve_alterar_senha": redefinicao}
        if not redefinicao:
            # A troca da própria senha revoga o token anterior; devolve um novo.
            sessao = gerar_token({**usuario_db, "senha": nova_senha.senha})
            resultado.update(token=sessao["token"], expira_em=sessao["expira_em"])
        return resultado
    
    def criar(self, json_usuario: dict) -> bool:
        print("usuario_service.criar()")

        obj_usuario = Usuario()
        self._setar_modelo_usuario(obj_usuario, json_usuario)
        obj_usuario.registro = json_usuario.get("registro")
        obj_usuario.senha = json_usuario.get("senha")
        obj_usuario.gerar_hash_senha()

        registro_existe = self.__usuario_dao.campo_existe("registro",obj_usuario.registro)
        if registro_existe:
            raise resposta_erro_http(
                400,
                "Registro repetido",
                {'mensagem':f'O funcionário com o registro {obj_usuario.registro} já está cadastrado'}
            )
        self._exigir_email_livre(obj_usuario.email)
        return self.__usuario_dao.criar(obj_usuario)
    
    
    def consulta(self, filtro) -> list[dict]:
        print("usuario_service.consulta()")
        return self.__usuario_dao.consulta(filtro)
    
    
    def atualizar(self, json_usuario: dict, registro: int, solicitante: dict | None = None) -> bool:
        print("usuario_service.atualizar()")

        obj_usuario = Usuario()
        self._setar_modelo_usuario(obj_usuario, json_usuario, incluir_ativo=True)
        atual = self._buscar_alvo(registro)
        if not atual:
            raise resposta_erro_http(
                404,
                "Usuário não encontrado",
                {"mensagem": f"O usuário {registro} não está cadastrado"}
            )
        self._exigir_email_livre(obj_usuario.email, atual)
        if (atual.get("role") == self._PROCESSO and atual.get("ativo")
                and (obj_usuario.role != self._PROCESSO or not obj_usuario.ativo)):
            self._proteger_processo(atual, solicitante, "alterar o perfil ou desativar")
        if isinstance(registro, str) and "@" in registro:
            return self.__usuario_dao.atualizar(obj_usuario, identificador=registro)
        obj_usuario.registro = int(registro)
        return self.__usuario_dao.atualizar(obj_usuario)
    
    
    def excluir(self, registro, solicitante: dict | None = None) -> bool:
        print("usuario_service.excluir()")
        atual = self._buscar_alvo(registro)
        if atual and atual.get("role") == self._PROCESSO and atual.get("ativo"):
            self._proteger_processo(atual, solicitante, "excluir")
        return self.__usuario_dao.excluir(registro)

    _PROCESSO = "Processo pedagógico"

    def _buscar_alvo(self, identificador):
        """Usuário (ativo ou não) pelo registro numérico ou e-mail; None se não existir."""
        if isinstance(identificador, str) and "@" in identificador:
            return self.__usuario_dao.buscar_por_emails([identificador]).get(identificador.strip().lower())
        try:
            registro = int(identificador)
        except (TypeError, ValueError):
            raise resposta_erro_http(400, "Registro inválido", {"mensagem": f"Registro inválido: {identificador}"})
        return self.__usuario_dao.buscar_por_registros([registro]).get(registro)

    def _exigir_email_livre(self, email, atual=None):
        existente = self.__usuario_dao.buscar_por_emails([email]).get(str(email).lower())
        if existente and (atual is None or not self._mesmo_usuario(existente, atual)):
            raise resposta_erro_http(
                400,
                "E-mail repetido",
                {"mensagem": f"O e-mail {email} já pertence a outro usuário"}
            )

    @staticmethod
    def _mesmo_usuario(a, b):
        if a.get("registro") is not None and b.get("registro") is not None:
            return a["registro"] == b["registro"]
        return str(a.get("email", "")).lower() == str(b.get("email", "")).lower()

    def _proteger_processo(self, alvo, solicitante, acao):
        """Impede que o processo pedagógico tranque a si mesmo (ou a todos) fora do sistema."""
        if solicitante and self._mesmo_usuario(alvo, solicitante):
            raise resposta_erro_http(
                409, f"Você não pode {acao} a sua própria conta",
                {"mensagem": "Peça a outro usuário do processo pedagógico para fazer essa alteração"}
            )
        ativos = self.__usuario_dao.consulta({"role": self._PROCESSO, "ativo": True})
        if len(ativos) <= 1:
            raise resposta_erro_http(
                409, "É necessário manter ao menos um usuário ativo do processo pedagógico"
            )

    def excluir_todos_professores(self, confirmacao) -> int:
        exigir_confirmacao_exclusao(confirmacao, "professores")
        return self.__usuario_dao.excluir_todos_professores()

    
    def _setar_modelo_usuario(self, obj_usuario, json_usuario, incluir_ativo=False):
        for campo in self._CAMPOS_USUARIO:
            setattr(obj_usuario, campo, json_usuario.get(campo))
        obj_usuario.ativo = json_usuario.get("ativo") if incluir_ativo else True


    def _ler_linha(self, linha):

        obj_usuario = Usuario()

        obj_usuario.registro = int(linha["registro"])
        obj_usuario.nome = linha["nome"]
        obj_usuario.email = linha["email"]
        obj_usuario.senha = linha["senha"]
        obj_usuario.gerar_hash_senha()
        obj_usuario.role = linha["role"]
        obj_usuario.ativo = True

        if self.__usuario_dao.campo_existe("registro",obj_usuario.registro):
            return None

        doc = self.__usuario_dao.set_doc(obj_usuario)
        doc["registro"] = obj_usuario.registro
        doc["senha"] = obj_usuario.senha
        doc["deve_alterar_senha"] = True

        return doc
