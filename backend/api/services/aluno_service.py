from api.modelos.aluno import Aluno
from api.DAOs.aluno_dao import Aluno_dao

from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.confirmacao_exclusao import exigir_confirmacao_exclusao
from api.utils.planilha import aplicar_apelidos, exigir_colunas, inteiro, ler_planilha
import re

class Aluno_service:
    def __init__(self, aluno_dao_dependency: Aluno_dao):
        print(" aluno_service.__init__()")
        self.__aluno_dao = aluno_dao_dependency

    _CAMPOS_ALUNO = [
        "nome_aluno",
        "turma",
        "serie",
        "situacao",
        "email_aluno"
    ]    
    
    def criar(self, json_aluno: dict) -> bool:
        print("aluno_service.criar()")

        obj_aluno = Aluno()
        obj_aluno.matricula_aluno = json_aluno.get("matricula_aluno")
        self._setar_modelo_aluno(obj_aluno, json_aluno)

        matricula_existe = self.__aluno_dao.campo_existe("matricula_aluno",obj_aluno.matricula_aluno)
        if matricula_existe:
            raise resposta_erro_http(
                400,
                "Matrícula repetida",
                {"mensagem":f"O aluno com a matrícula {obj_aluno.matricula_aluno} já está cadastrado"}
            )
        return self.__aluno_dao.criar(obj_aluno)
    
    # Cabeçalhos aceitos: o formato do sistema acadêmico (alunos.csv) e o modelo antigo.
    _APELIDOS_ALUNO = {
        "ALUNO": "matricula", "MATRICULA": "matricula", "MATRICULA_ALUNO": "matricula", "RA": "matricula",
        "NOME_ALUNO": "nome", "NOME": "nome",
        "TURMA_PREF": "turma", "TURMA": "turma",
        "SERIE": "serie",
        "SIT": "situacao", "SITUACAO": "situacao",
        "ALUNO_EMAIL": "email", "EMAIL": "email", "E_MAIL": "email", "EMAIL_ALUNO": "email",
        "LEGAL_EMAIL": "email_responsavel", "EMAIL_RESPONSAVEL": "email_responsavel",
    }
    _ROTULOS_ALUNO = {"matricula": "ALUNO", "nome": "NOME_ALUNO", "turma": "TURMA_PREF",
                      "serie": "SERIE", "situacao": "SIT"}

    def importar_excel(self, planilha) -> dict:
        print("aluno_service.importar_excel()")

        df = aplicar_apelidos(ler_planilha(planilha), self._APELIDOS_ALUNO)
        obrigatorias = ["matricula", "nome", "turma", "serie", "situacao"]
        exigir_colunas(df, obrigatorias, self._ROTULOS_ALUNO)

        docs = []
        erros = []
        matriculas_lidas = set()

        for posicao, (_, linha) in enumerate(df.iterrows()):
            numero_linha = posicao + 2
            vazias = [self._ROTULOS_ALUNO[c] for c in obrigatorias if not linha[c]]
            if vazias:
                erros.append(f"Linha {numero_linha}: {', '.join(vazias)} sem valor")
                continue
            try:
                doc = self._ler_linha(linha)
                matricula = doc["matricula_aluno"]
                if matricula in matriculas_lidas:
                    erros.append(f"Linha {numero_linha}: matrícula {matricula} repetida na planilha")
                    continue
                matriculas_lidas.add(matricula)
                docs.append(doc)

            except Exception as e:
                erros.append(f"Linha {numero_linha}: {e}")

        if erros:
            raise resposta_erro_http(
                400,
                "Planilha contém dados inválidos",
                {"erros": erros[:50], "total_erros": len(erros)}
            )

        if not docs:
            raise resposta_erro_http(
                400,
                "Planilha vazia",
                {"mensagem": "Nenhum aluno válido foi encontrado"}
            )

        resultado = self.__aluno_dao.importar_excel(docs)
        resultado["turmas"] = sorted({doc["turma"] for doc in docs})
        return resultado
    
    
    def consulta(self, filtro) -> list[dict]:
        print("aluno_service.consulta()")
        return self.__aluno_dao.consulta(filtro)
    
    
    def atualizar(self, json_aluno: dict, matricula_aluno: int) -> bool:
        print("aluno_service.atualizar()")

        obj_aluno = Aluno()
        obj_aluno.matricula_aluno = matricula_aluno
        self._setar_modelo_aluno(obj_aluno, json_aluno, incluir_ativo=True)

        matricula_existe = self.__aluno_dao.campo_existe("matricula_aluno",obj_aluno.matricula_aluno)
        if not matricula_existe:
            raise resposta_erro_http(
                400,
                "Aluno não encontrado",
                {"mensagem":f"O aluno com a matrícula {obj_aluno.matricula_aluno} não está cadastrado"}
            )
        
        return self.__aluno_dao.atualizar(obj_aluno)
    
    
    def excluir(self, matricula_aluno: int) -> bool:
        print("aluno_service.excluir()")
        obj_aluno = Aluno()
        obj_aluno.matricula_aluno = matricula_aluno
        return self.__aluno_dao.excluir(obj_aluno.matricula_aluno)

    def excluir_todos(self, confirmacao) -> int:
        exigir_confirmacao_exclusao(confirmacao, "alunos")
        return self.__aluno_dao.excluir_todos()


    def _setar_modelo_aluno(self, obj_aluno, json_aluno, incluir_ativo=False):
        for campo in self._CAMPOS_ALUNO:
            setattr(obj_aluno, campo, json_aluno.get(campo))
        obj_aluno.ativo = json_aluno.get("ativo") if incluir_ativo else True

    def _ler_linha(self, linha):

        obj_aluno = Aluno()

        obj_aluno.matricula_aluno = inteiro(linha["matricula"])
        obj_aluno.nome_aluno = linha["nome"]
        obj_aluno.turma = linha["turma"]
        obj_aluno.serie = inteiro(linha["serie"])
        obj_aluno.situacao = linha["situacao"]
        obj_aluno.email_aluno = linha.get("email") or None
        obj_aluno.ativo = True

        doc = self.__aluno_dao.set_doc(obj_aluno)

        email_responsavel = linha.get("email_responsavel") or ""
        if email_responsavel:
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email_responsavel) or len(email_responsavel) > 150:
                raise ValueError(f"E-mail do responsável inválido: {email_responsavel}")
            doc["email_responsavel"] = email_responsavel

        return doc
