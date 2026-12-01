import re
from html import unescape
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from api.modelos.alternativa import Alternativa
from api.modelos.questao import Questao
from api.modelos.usuario import Usuario
from api.DAOs.questao_dao import Questao_dao

from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.texto_questao import (LIMITE_ALTERNATIVA, LIMITE_ENUNCIADO, conteudo_preenchido, justificar_html,
                                     normalizar_espacos, resumo_texto, validar_conteudo_questao)


class Questao_service:
    def __init__(self, questao_dao_dependency: Questao_dao):
        print(" questao_service.__init__()")
        self.__questao_dao = questao_dao_dependency

    _CAMPOS_QUESTAO = [
        "assunto",
        "disciplina",
        "tipo_questao",
        "dificuldade",
        "enunciado"
    ]

    def criar(self, json_questao: dict, solicitante: dict | None = None):
        print("questao_service.criar()")
        if solicitante:
            # O autor é sempre quem está logado, não o nome enviado pelo navegador.
            json_questao = {**json_questao, "professor": {"nome": solicitante.get("nome")}}

        obj_questao = Questao()
        self._setar_modelo_questao(obj_questao, json_questao)
        self._definir_dono(obj_questao, solicitante)

        if self.__questao_dao.campo_existe("enunciado", obj_questao.enunciado):
            raise resposta_erro_http(
                400,
                "Enunciado repetido",
                {"mensagem": f'A questão de enunciado "{resumo_texto(obj_questao.enunciado)}" já está cadastrada'}
            )

        try:
            id_hash = self.__questao_dao.criar(obj_questao)
        except DuplicateKeyError:
            raise self._erro_enunciado_repetido(obj_questao)
        return self._formatar_questao(obj_questao, id_hash)

    def consulta(self, filtro) -> list[dict]:
        print("questao_service.consulta()")
        return self.__questao_dao.consulta(filtro)

    def atualizar(self, json_questao: dict, id_hash: str, solicitante: dict | None = None) -> dict:
        print("questao_service.atualizar()")

        existente = self._exigir_dono(id_hash, solicitante)
        if existente is not None:
            # A edição não transfere a questão: o professor original é mantido.
            json_questao = {**json_questao, "professor": {"nome": existente["professor"]["nome"]}}
        obj_questao = Questao()
        self._setar_modelo_questao(obj_questao, json_questao)
        if existente is not None:
            self._definir_dono(obj_questao, existente.get("professor"))
        obj_questao.id_hash = id_hash
        self._exigir_edicao(id_hash)

        try:
            sucesso = self.__questao_dao.atualizar(obj_questao)
        except DuplicateKeyError:
            raise self._erro_enunciado_repetido(obj_questao)
        if not sucesso:
            raise resposta_erro_http(
                400,
                "Questão não existe",
                {"mensagem": "A questão com Id fornecido não existe no banco de dados"}
            )

        return self._formatar_questao(obj_questao, id_hash)

    def excluir(self, id_hash: str, solicitante: dict | None = None) -> bool:
        print("questao_service.excluir()")
        self._exigir_dono(id_hash, solicitante)
        obj_questao = Questao()
        obj_questao.id_hash = id_hash
        self._exigir_edicao(id_hash)
        return self.__questao_dao.excluir(obj_questao.id_hash)

    @staticmethod
    def _erro_enunciado_repetido(obj_questao):
        return resposta_erro_http(
            400,
            "Enunciado repetido",
            {"mensagem": f'A questão de enunciado "{resumo_texto(obj_questao.enunciado)}" já está cadastrada'}
        )

    @staticmethod
    def _definir_dono(obj_questao, dados):
        if not dados:
            return
        if type(dados.get("registro")) is int and dados["registro"] > 0:
            obj_questao.professor.registro = dados["registro"]
        if dados.get("email"):
            obj_questao.professor.email = dados["email"]

    @staticmethod
    def pertence_a(questao, usuario) -> bool:
        """Registro quando ambos têm; senão e-mail; questões antigas guardam só o nome."""
        professor = questao.get("professor") or {}
        if professor.get("registro") is not None and usuario.get("registro") is not None:
            return professor["registro"] == usuario["registro"]
        if professor.get("email") and usuario.get("email"):
            return str(professor["email"]).lower() == str(usuario["email"]).lower()
        return bool(professor.get("nome")) and professor.get("nome") == usuario.get("nome")

    def _exigir_dono(self, id_hash, solicitante):
        if not solicitante:
            return None
        encontradas = self.__questao_dao.buscar_por_ids([id_hash])
        if not encontradas:
            raise resposta_erro_http(404, "Questão não encontrada")
        questao = encontradas[0]
        if not self.pertence_a(questao, solicitante):
            raise resposta_erro_http(403, "Esta questão pertence a outro professor")
        return questao

    def _exigir_edicao(self, id_hash):
        if self.__questao_dao.usada_em_prova_concluida(id_hash):
            raise resposta_erro_http(409, "Questão vinculada a uma prova concluída não pode ser alterada ou excluída")

    def _setar_modelo_questao(self, obj_questao, json_questao):
        for campo in self._CAMPOS_QUESTAO:
            valor = json_questao.get(campo)
            if campo == "enunciado" and isinstance(valor, str):
                valor = normalizar_espacos(valor).strip()
                validar_conteudo_questao(valor, LIMITE_ENUNCIADO, "Enunciado")
                # Enunciado pode ter só imagem, mas não pode ficar vazio.
                if not conteudo_preenchido(valor):
                    raise ValueError("Enunciado deve ter texto ou ao menos uma imagem")
                valor = justificar_html(valor)
            setattr(obj_questao, campo, valor)

        dados_professor = json_questao.get("professor")
        professor = Usuario()
        professor.nome = dados_professor.get("nome")
        obj_questao.professor = professor

        textos_alternativas = json_questao.get("alternativas")
        if not isinstance(textos_alternativas, list):
            raise TypeError("Alternativas devem ser uma lista")

        # O cartão-resposta tem exatamente cinco opções (A-E) e a prova exige cinco alternativas distintas.
        if len(textos_alternativas) != 5:
            raise ValueError("A questão deve ter exatamente 5 alternativas")

        alternativas = []
        vistas = {}
        for indice, texto in enumerate(textos_alternativas, start=1):
            if not isinstance(texto, str):
                raise TypeError("Cada alternativa deve ser uma string")
            texto = normalizar_espacos(texto)
            validar_conteudo_questao(texto, LIMITE_ALTERNATIVA, f"Alternativa {indice}")
            texto = texto.strip()
            if not conteudo_preenchido(texto):
                raise ValueError(f"Alternativa {indice} deve ter texto ou ao menos uma imagem")
            chave = self._chave_alternativa(texto)
            if chave in vistas:
                raise ValueError(f"As alternativas {vistas[chave]} e {indice} são iguais; as cinco alternativas devem ser diferentes")
            vistas[chave] = indice
            alternativas.append(Alternativa(str(uuid4()), justificar_html(texto)))

        obj_questao.alternativas = alternativas

        texto_correto = json_questao.get("alternativa_correta")
        if not isinstance(texto_correto, str):
            raise TypeError("Alternativa correta deve ser uma string")
        texto_correto = justificar_html(normalizar_espacos(texto_correto).strip())

        alternativa_correta = next(
            (alternativa for alternativa in alternativas if alternativa.texto == texto_correto),
            None
        )
        if alternativa_correta is None:
            raise ValueError("Alternativa correta deve estar na lista de alternativas")

        obj_questao.alternativa_correta = alternativa_correta.id

        if "autor" not in json_questao:
            obj_questao.autor = obj_questao.professor.nome
        else:
            obj_questao.autor = json_questao.get("autor")

    @staticmethod
    def _chave_alternativa(html):
        """Texto visível sem diferenças de espaço/maiúsculas; com imagem, compara o HTML inteiro."""
        if re.search(r"<img\b", html, re.IGNORECASE):
            return html.strip()
        texto = unescape(re.sub(r"<[^>]*>", " ", html))
        return " ".join(texto.split()).casefold()

    def _formatar_questao(self, obj_questao, id_hash):
        formatada = {
            "_id": id_hash,
            "professor": {campo: valor for campo, valor in (("nome", obj_questao.professor.nome),
                          ("registro", obj_questao.professor.registro), ("email", obj_questao.professor.email))
                          if valor is not None},
            "assunto": obj_questao.assunto,
            "disciplina": obj_questao.disciplina,
            "tipo_questao": obj_questao.tipo_questao,
            "dificuldade": obj_questao.dificuldade,
            "autor": obj_questao.autor,
            "enunciado": obj_questao.enunciado
        }

        formatada["alternativas"] = [
            {"id": alternativa.id, "texto": alternativa.texto}
            for alternativa in obj_questao.alternativas
        ]
        formatada["alternativa_correta"] = obj_questao.alternativa_correta

        return formatada
