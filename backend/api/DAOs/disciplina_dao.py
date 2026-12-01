from api.modelos.disciplina import Disciplina
from pymongo import UpdateOne

from api.utils.planilha import normalizar_nome

class Disciplina_dao:
    def __init__(self, banco_de_dados_dependency):
        print("  disciplina_dao.__init__()")
        self.__banco_de_dados = banco_de_dados_dependency.get_banco_de_dados()
        self.__colecao = self.__banco_de_dados["disciplinas"]

    def criar(self, obj_disciplina: Disciplina) -> bool:
        print(" disciplina_dao.criar()")
        doc = self.set_doc(obj_disciplina)
        doc["ativo"] = True

        resultado = self.__colecao.insert_one(doc)

        if not resultado.inserted_id:
            raise Exception("Falha ao cadastrar disciplina")
        
        return True
    

    def importar_planilha(self, docs: list) -> dict:
        print(" disciplina_dao.importar_planilha()")
        operacoes = [
            UpdateOne(
                {"codigo_disciplina": doc["codigo_disciplina"], "turma": doc["turma"],
                 "professor.email": doc["professor"]["email"]},
                {"$set": {**doc, "ativo": True}},
                upsert=True
            )
            for doc in docs
        ]
        resultado = self.__colecao.bulk_write(operacoes, ordered=False)
        return {
            "processadas": len(docs),
            "criadas": resultado.upserted_count,
            "atualizadas": resultado.modified_count
        }

    def remover_repetidas(self, nome_por_codigo: dict) -> int:
        """
        Limpeza após a importação. Apaga:
        - matérias com o mesmo código e nome diferente do nome oficial da planilha;
        - vínculos repetidos (mesmo código, turma e professor), mantendo o mais recente;
        - vínculos de importações antigas sem professor cadastrado (linhas incompletas).
        """
        print(" disciplina_dao.remover_repetidas()")
        apagar = []
        vistos = set()
        documentos = self.__colecao.find({}, {"codigo_disciplina": 1, "nome_disciplina": 1, "turma": 1, "professor": 1})
        for doc in sorted(documentos, key=lambda d: d["_id"], reverse=True):
            codigo = str(doc.get("codigo_disciplina") or "").strip().upper()
            professor = doc.get("professor") or {}
            oficial = nome_por_codigo.get(codigo)
            if oficial and normalizar_nome(doc.get("nome_disciplina") or "") != normalizar_nome(oficial):
                apagar.append(doc["_id"])
                continue
            if "chave" in professor and professor.get("registro") is None and not professor.get("email"):
                apagar.append(doc["_id"])
                continue
            identidade = (codigo, doc.get("turma"), professor.get("registro") or professor.get("email") or professor.get("chave"))
            if identidade in vistos:
                apagar.append(doc["_id"])
                continue
            vistos.add(identidade)
        if not apagar:
            return 0
        return self.__colecao.delete_many({"_id": {"$in": apagar}}).deleted_count

    def consulta(self, filtro=None):
        print(" disciplina_dao.consulta()")
        filtro = (filtro or {}).copy()
        filtro.setdefault("ativo", {"$ne": False})
        resultado = list(self.__colecao.find(filtro, {"_id": 0}))
        return resultado
    

    def atualizar(self, obj_disciplina: Disciplina) -> bool:
        print(" disciplina_dao.atualizar()")

        codigo_disciplina = obj_disciplina.codigo_disciplina
        filtro = {"codigo_disciplina":codigo_disciplina, "ativo": {"$ne": False}}
        doc = {
            "$set": self.set_doc(obj_disciplina)
        }

        resultado = self.__colecao.update_one(filtro,doc)

        return resultado.matched_count > 0
    

    def excluir(self, codigo_disciplina) -> bool:
        print(" disciplina_dao.excluir()")

        filtro = {"codigo_disciplina": codigo_disciplina}

        resultado = self.__colecao.update_one(
            {**filtro, "ativo": {"$ne": False}},
            {"$set": {"ativo": False}}
        )

        return resultado.modified_count > 0
    
    def campo_existe(self, campo, valor):
        print(" disciplina_dao.campo_existe()")
        filtro = {campo:valor}
        resultado = self.__colecao.find_one(filtro)

        return resultado is not None

    def set_doc(self, obj_disciplina):
        return {
            "codigo_disciplina":obj_disciplina.codigo_disciplina,
            "nome_disciplina":obj_disciplina.nome_disciplina,
            "professor":{
                "registro":obj_disciplina.professor.registro,
                "nome":obj_disciplina.professor.nome
            },
            "turma":obj_disciplina.turma,
            "alunos":obj_disciplina.alunos
        }
