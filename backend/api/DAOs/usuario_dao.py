import re

from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from api.modelos.usuario import Usuario

class Usuario_dao:
    def __init__(self, banco_de_dados_dependency):
        print("  usuario_dao.__init__()")
        self.__banco_de_dados = banco_de_dados_dependency.get_banco_de_dados()
        self.__colecao = self.__banco_de_dados["usuarios"]


    def login(self,obj_usuario :Usuario):
        print(" usuario_dao.login()")

        filtro = {
            "registro":obj_usuario.registro,
            "ativo":True
        }

        usuario = self.__colecao.find_one(filtro,{"_id":0})

        if not usuario:
            print(" Credenciais inválidas")
            return None

        print(" Login realizado com sucesso")
        return usuario

    
    def criar(self, obj_usuario: Usuario) -> bool:
        print(" aluno_dao.criar()")
        doc = self.set_doc(obj_usuario)
        doc['senha'] = obj_usuario.senha
        doc['registro'] = obj_usuario.registro
        doc['deve_alterar_senha'] = True

        resultado = self.__colecao.insert_one(doc)

        if not resultado.inserted_id:
            raise Exception("Falha ao cadastrar usuário")
        
        return True
    
    
    def importar_excel(self, docs: list) -> bool:
        print(" usuario_dao.importar_excel()")
        self.__colecao.insert_many(docs)

    def criar_se_ausente(self, obj_usuario: Usuario) -> bool:
        doc = self.set_doc(obj_usuario)
        doc.update(registro=obj_usuario.registro, senha=obj_usuario.senha, deve_alterar_senha=True)
        resultado = self.__colecao.update_one(
            {"registro": obj_usuario.registro}, {"$setOnInsert": doc}, upsert=True
        )
        return resultado.upserted_id is not None

    def salvar_usuario_inicial(self, obj_usuario: Usuario):
        """Upsert do registro 1; os demais usuários não participam da atualização."""
        if obj_usuario.registro != 1:
            raise ValueError("A conta inicial deve ter registro 1")
        # A API pode iniciar vários workers ao mesmo tempo. A unicidade é
        # restrita à conta inicial, sem migrar índices dos demais registros.
        self.__colecao.create_index(
            "registro", unique=True, name="registro_usuario_inicial_unico",
            partialFilterExpression={"registro": 1}
        )
        doc = self.set_doc(obj_usuario)
        doc.update(registro=1, senha=obj_usuario.senha, deve_alterar_senha=False)
        filtro = {"registro": 1}
        atualizacao = {"$set": doc}
        try:
            self.__colecao.update_one(filtro, atualizacao, upsert=True)
        except DuplicateKeyError:
            # Outro worker pode inserir a conta entre a busca e o upsert.
            resultado = self.__colecao.update_one(filtro, atualizacao)
            if not resultado.matched_count:
                raise


    def consulta(self, filtro=None):
        print(" usuario_dao.consulta()")
        filtro = filtro or {}
        resultado = list(self.__colecao.find(filtro, {"_id":0, "senha":0}))
        return resultado
    
    
    def atualizar(self, obj_usuario: Usuario, identificador=None) -> bool:
        print(" usuario_dao.atualizar()")

        filtro = self._filtro_identificador(identificador if identificador is not None else obj_usuario.registro)
        doc = {
            "$set": self.set_doc(obj_usuario)
        }
        resultado = self.__colecao.update_one(filtro,doc)
        return resultado.matched_count > 0
    

    def excluir(self, registro) -> bool:
        print(" usuario_dao.excluir()")

        filtro = self._filtro_identificador(registro)

        doc = {
            "$set":{
                "ativo":False
            }
        }

        resultado = self.__colecao.update_one(filtro, doc)

        if resultado.matched_count == 0:
            return False
        
        return resultado.modified_count > 0

    def excluir_todos_professores(self) -> int:
        # Inclui professores inativos; nunca atinge contas do Processo pedagógico.
        return self.__colecao.delete_many({"role": "Professor"}).deleted_count
    

    def campo_existe(self,campo,valor):
        print(" usuario_dao.campo_existe()")
        filtro = {campo:valor}
        resultado = self.__colecao.find_one(filtro)

        return resultado is not None

    @staticmethod
    def _filtro_identificador(identificador):
        if isinstance(identificador, str) and "@" in identificador:
            return {"email": {"$regex": f"^{re.escape(identificador.strip())}$", "$options": "i"}}
        return {"registro": int(identificador)}

    def alterar_senha(self, registro, senha_hash, deve_alterar_senha, senha_anterior):
        resultado = self.__colecao.update_one(
            {**self._filtro_identificador(registro), "ativo": True, "senha": senha_anterior},
            {"$set": {"senha": senha_hash, "deve_alterar_senha": deve_alterar_senha}}
        )
        return resultado.matched_count > 0

    def buscar_por_email(self, email: str):
        """Usuário ativo com o e-mail (sem diferenciar maiúsculas), usado no login."""
        email = (email or "").strip()
        if not email:
            return None
        return self.__colecao.find_one(
            {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}, "ativo": True}, {"_id": 0}
        )

    def buscar_por_emails(self, emails) -> dict:
        """{email minúsculo: usuário} para todos os usuários (ativos ou não) com esses e-mails."""
        emails = sorted({(e or "").strip().lower() for e in emails if e})
        if not emails:
            return {}
        padrao = "^(" + "|".join(re.escape(e) for e in emails) + ")$"
        encontrados = self.__colecao.find({"email": {"$regex": padrao, "$options": "i"}}, {"_id": 0, "senha": 0})
        return {str(u["email"]).lower(): u for u in encontrados}

    def buscar_por_registros(self, registros) -> dict:
        if not registros:
            return {}
        encontrados = self.__colecao.find({"registro": {"$in": sorted(set(registros))}}, {"_id": 0, "senha": 0})
        return {usuario["registro"]: usuario for usuario in encontrados}

    def atualizar_nomes_professores_importados(self, professores: list) -> int:
        """Atualiza somente nomes; não altera senhas, perfis, registros ou ativação."""
        if not professores:
            return 0
        operacoes = [UpdateOne(
            {"email": {"$regex": f"^{re.escape(p['email'])}$", "$options": "i"},
             "role": "Professor", "ativo": True},
            {"$set": {"nome": p["nome"]}}
        ) for p in professores]
        return self.__colecao.bulk_write(operacoes, ordered=False).modified_count

    def criar_professores_importados(self, docs: list) -> int:
        """Insere com e-mail e registro livres. Nunca altera usuários já cadastrados."""
        if not docs:
            return 0
        operacoes = [UpdateOne({"$or": [{"email": doc["email"]}, {"registro": doc["registro"]}]}
                              if doc.get("registro") is not None else {"email": doc["email"]},
                              {"$setOnInsert": doc}, upsert=True) for doc in docs]
        return self.__colecao.bulk_write(operacoes, ordered=False).upserted_count

    def set_doc(self, obj_usuario):
        return {
            "nome":obj_usuario.nome,
            "email":obj_usuario.email,
            "role":obj_usuario.role,
            "ativo":obj_usuario.ativo
        }
