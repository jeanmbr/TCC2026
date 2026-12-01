from api.modelos.aluno import Aluno
import logging
from uuid import uuid4
from pymongo import IndexModel, UpdateMany

class Aluno_dao:
    def __init__(self, banco_de_dados_dependency):
        print("  aluno_dao.__init__()")
        self.__banco_de_dados = banco_de_dados_dependency.get_banco_de_dados()
        self.__colecao = self.__banco_de_dados["alunos"]
        

    def criar(self, obj_aluno: Aluno) -> bool:
        print(" aluno_dao.criar()")
        doc = self.set_doc(obj_aluno)

        resultado = self.__colecao.insert_one(doc)

        if not resultado.inserted_id:
            raise Exception("Falha ao cadastrar aluno")
        
        return True
    
    def importar_excel(self, docs: list) -> dict:
        """Substitui a coleção somente depois de preparar toda a nova base.

        A troca de nome no mesmo banco publica a coleção completa de uma vez,
        sem apagar os alunos atuais antes de concluir a gravação.
        """
        if not docs:
            raise ValueError("A base de alunos não pode ser substituída por uma lista vazia")
        anteriores = self.__colecao.count_documents({})
        indices = self.__colecao.index_information()
        temporaria = "alunos_importacao_" + uuid4().hex
        try:
            nova = self.__banco_de_dados.create_collection(temporaria, **self.__colecao.options())
            nova.insert_many([dict(doc) for doc in docs], ordered=True)
            modelos = [IndexModel(info["key"], name=nome, **{
                chave: valor for chave, valor in info.items() if chave not in {"key", "v", "ns", "name"}
            }) for nome, info in indices.items() if nome != "_id_"]
            if modelos:
                nova.create_indexes(modelos)
            nova.rename("alunos", dropTarget=True)
        except Exception:
            try:
                self.__banco_de_dados.drop_collection(temporaria)
            except Exception:
                logging.exception("Falha ao remover a coleção temporária da importação de alunos")
            raise
        # Atualiza as listas de alunos dos vínculos, sem remover disciplinas
        # ou professores. Provas já geradas e correções não são modificadas.
        por_turma = {}
        for doc in docs:
            por_turma.setdefault(doc["turma"], []).append(doc["matricula_aluno"])
        operacoes = [UpdateMany({"turma": turma}, {"$set": {"alunos": matriculas}})
                     for turma, matriculas in por_turma.items()]
        operacoes.append(UpdateMany({"turma": {"$nin": list(por_turma)}}, {"$set": {"alunos": []}}))
        self.__banco_de_dados["disciplinas"].bulk_write(operacoes, ordered=False)
        return {
            "processados": len(docs),
            "criados": len(docs),
            "atualizados": 0,
            "modo": "substituicao",
            "anteriores": anteriores,
        }
    
    def consulta(self, filtro=None):
        print(" aluno_dao.consulta()")
        filtro = filtro or {}
        resultado = list(self.__colecao.find(filtro, {"_id": 0, "email_aluno": 0}))
        return resultado

    def buscar_por_matricula(self, matricula):
        return self.__colecao.find_one(
            {"matricula_aluno": matricula},
            {"_id": 0, "matricula_aluno": 1, "nome_aluno": 1, "turma": 1}
        )

    def buscar_matriculas_por_turmas(self, turmas: list[str]) -> list[int]:
        print(" aluno_dao.buscar_matriculas_por_turmas()")

        if not turmas:
            return []

        alunos = self.__colecao.find(
            {
                "turma": {"$in": turmas},
                "ativo": {"$ne": False}
            },
            {"_id": 0, "matricula_aluno": 1}
        )
        return [
            aluno["matricula_aluno"]
            for aluno in alunos
            if "matricula_aluno" in aluno
        ]
    
    def atualizar(self, obj_aluno: Aluno, filtro=None) -> bool:
        print(" aluno_dao.atualizar()")

        filtro = {"matricula_aluno":obj_aluno.matricula_aluno}
        doc = {
            "$set": self.set_doc(obj_aluno)
        }
        resultado = self.__colecao.update_one(filtro,doc)
        return resultado.matched_count > 0
    
    def excluir(self, matricula_aluno) -> bool:
        print(" aluno_dao.excluir()")

        filtro = {"matricula_aluno": int(matricula_aluno)}

        doc = {
            "$set": {
                "ativo": False
            }
        }

        resultado = self.__colecao.update_one(filtro, doc)

        if resultado.matched_count == 0:
            return False

        return resultado.modified_count > 0
    
    def campo_existe(self,campo,valor):
        print(" aluno_dao.campo_existe()")
        filtro = {campo:valor}
        resultado = self.__colecao.find_one(filtro)

        return resultado is not None

    def excluir_todos(self) -> int:
        resultado = self.__colecao.delete_many({})
        self.__banco_de_dados["disciplinas"].update_many({}, {"$set": {"alunos": []}})
        return resultado.deleted_count
    

    def set_doc(self, obj_aluno):
        return {
            "matricula_aluno": obj_aluno.matricula_aluno,
            "nome_aluno": obj_aluno.nome_aluno,
            "turma": obj_aluno.turma,
            "serie": obj_aluno.serie,
            "situacao": obj_aluno.situacao,
            "email_aluno": obj_aluno.email_aluno,
            "ativo":obj_aluno.ativo
        }

