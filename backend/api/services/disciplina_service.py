import re

from api.modelos.disciplina import Disciplina
from api.DAOs.disciplina_dao import Disciplina_dao

from api.modelos.usuario import Usuario

from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.planilha import aplicar_apelidos, exigir_colunas, inteiro, ler_planilha, normalizar_nome

class Disciplina_service:
    def __init__(self, disciplina_dao_dependency: Disciplina_dao, usuario_dao=None, aluno_dao=None):
        print(" disciplina_service.__init__()")
        self.__disciplina_dao = disciplina_dao_dependency
        self.__usuario_dao = usuario_dao
        self.__aluno_dao = aluno_dao

    # Formato do arquivo professores_disciplinas.csv (separador ";").
    _APELIDOS_PLANILHA = {
        "TURMA": "turma", "TURMA_PREF": "turma",
        "DISCIPLINA": "codigo", "CODIGO_DISCIPLINA": "codigo", "COD_DISCIPLINA": "codigo",
        "NOME_DISCIPLINA": "nome", "MATERIA": "nome",
        "REGISTRO_DOCENTE": "registro", "REGISTRO_PROFESSOR": "registro",
        "NOME_DOCENTE": "professor", "DOCENTE": "professor", "PROFESSOR": "professor", "NOME_PROFESSOR": "professor",
        "E_MAIL": "email", "EMAIL": "email", "EMAIL_DOCENTE": "email",
    }
    _ROTULOS_PLANILHA = {"turma": "TURMA", "codigo": "DISCIPLINA", "nome": "NOME_DISCIPLINA",
                         "professor": "NOME_DOCENTE", "email": "E_MAIL", "registro": "REGISTRO_DOCENTE"}
    _OBRIGATORIAS = ["turma", "codigo", "nome", "professor", "email"]
    _LIMITE_IGNORADAS = 200

    def importar_planilha(self, planilha) -> dict:
        """
        Cada linha liga uma disciplina a uma turma e ao seu docente.
        Os campos obrigatórios devem estar preenchidos e válidos. REGISTRO_DOCENTE é opcional:
        quando preenchido, identifica o cadastro; vazio mantém o registro existente ou fica sem registro.
        Os professores que ainda não existem são cadastrados (cargo Professor, senha inicial = e-mail).
        Os demais cadastros e vínculos ausentes do arquivo são preservados.
        A chave do vínculo é (codigo_disciplina, turma, professor).
        """
        print("disciplina_service.importar_planilha()")
        df = aplicar_apelidos(ler_planilha(planilha), self._APELIDOS_PLANILHA)
        exigir_colunas(df, self._OBRIGATORIAS, self._ROTULOS_PLANILHA)

        validas, ignoradas, duplicadas = self._separar_linhas(df)
        if not validas:
            raise resposta_erro_http(400, "Planilha sem linhas completas", {
                "mensagem": "Nenhuma linha tem os campos obrigatórios válidos e REGISTRO_DOCENTE sem conflitos",
                "erros": [f"Linha {i['linha']}: {i['motivo']}" for i in ignoradas[:50]],
                "total_erros": len(ignoradas),
            })

        # Um professor por e-mail; o primeiro nome encontrado na planilha vale.
        professores = {}
        for linha in validas:
            professor = professores.setdefault(linha["email"], {
                "nome": linha["professor"], "email": linha["email"], "registro": linha["registro"]})
            if linha["registro"] is not None:
                professor["registro"] = linha["registro"]
        cadastro = self._usuario_service().criar_professores_importados(list(professores.values()))
        usuarios = cadastro["usuarios"]

        docs = {}
        for linha in validas:
            usuario = usuarios.get(linha["email"])
            if not usuario:
                ignoradas.append({"linha": linha["numero"], "motivo": cadastro["erros"].get(
                    linha["email"], "professor não pôde ser cadastrado")})
                continue
            professor = {"registro": usuario["registro"], "nome": usuario["nome"],
                         "email": linha["email"], "chave": normalizar_nome(linha["professor"])}
            chave = (linha["codigo"], linha["turma"], professor["email"])
            docs.setdefault(chave, {
                "codigo_disciplina": linha["codigo"],
                "nome_disciplina": linha["nome"],
                "turma": linha["turma"],
                "professor": professor,
            })

        # Mesmo código com nomes diferentes na planilha: vale o primeiro nome (o código é a identidade).
        nome_por_codigo = {}
        for doc in docs.values():
            doc["nome_disciplina"] = nome_por_codigo.setdefault(doc["codigo_disciplina"], doc["nome_disciplina"])

        # A lista de alunos de cada disciplina vem dos alunos ativos da turma (importe os alunos antes).
        turmas = sorted({doc["turma"] for doc in docs.values()})
        alunos_por_turma = {
            turma: self.__aluno_dao.buscar_matriculas_por_turmas([turma]) if self.__aluno_dao else []
            for turma in turmas
        }
        for doc in docs.values():
            doc["alunos"] = alunos_por_turma[doc["turma"]]

        resultado = self.__disciplina_dao.importar_planilha(list(docs.values())) if docs else {
            "processadas": 0, "criadas": 0, "atualizadas": 0}
        ignoradas.sort(key=lambda item: item["linha"])
        resultado.update(
            turmas=len(turmas),
            turmas_sem_alunos=[turma for turma in turmas if not alunos_por_turma[turma]],
            professores_criados=cadastro["criados"],
            professores_existentes=len(usuarios) - len(cadastro["criados"]),
            professores_atualizados=cadastro["atualizados"],
            linhas_validas=sum(linha["email"] in usuarios for linha in validas),
            linhas_duplicadas=duplicadas,
            linhas_ignoradas=ignoradas[:self._LIMITE_IGNORADAS],
            total_linhas_ignoradas=len(ignoradas),
            disciplinas_repetidas_removidas=0,
        )
        return resultado

    def _separar_linhas(self, df):
        validas, ignoradas, vistas, duplicadas = [], [], set(), 0
        for posicao, (_, linha) in enumerate(df.iterrows()):
            numero = posicao + 2
            dados = {c: " ".join(str(linha.get(c) or "").split()) for c in self._OBRIGATORIAS}
            dados["codigo"] = dados["codigo"].upper()
            dados["email"] = dados["email"].lower()
            valor_registro = linha.get("registro")
            registro = "" if valor_registro is None else str(valor_registro).strip()
            if registro:
                # Inteiro maior que zero com até 19 dígitos (limite do inteiro de 64 bits do MongoDB).
                if (not re.fullmatch(r"[0-9]+(?:\.0+)?", registro)
                        or not 0 < inteiro(registro) <= 2**63 - 1):
                    ignoradas.append({"linha": numero,
                                      "motivo": "REGISTRO_DOCENTE deve ser um número inteiro maior que zero, com até 19 dígitos"})
                    continue
                dados["registro"] = inteiro(registro)
            else:
                dados["registro"] = None

            vazias = [self._ROTULOS_PLANILHA[c] for c in self._OBRIGATORIAS if not dados[c]]
            if vazias:
                ignoradas.append({"linha": numero, "motivo": f"{', '.join(vazias)} sem valor"})
                continue
            motivo = self._validar_linha(dados)
            if motivo:
                ignoradas.append({"linha": numero, "motivo": motivo})
                continue

            validas.append({**dados, "numero": numero})

        # Verifica identidades antes de remover linhas repetidas: um registro
        # conflitante numa repetição também precisa ser informado ao usuário.
        registros_por_email, emails_por_registro = {}, {}
        for dados in validas:
            if dados["registro"] is not None:
                registros_por_email.setdefault(dados["email"], set()).add(dados["registro"])
                emails_por_registro.setdefault(dados["registro"], set()).add(dados["email"])
        conflitos = {email: "E_MAIL associado a mais de um REGISTRO_DOCENTE na planilha"
                     for email, registros in registros_por_email.items() if len(registros) > 1}
        for emails in emails_por_registro.values():
            if len(emails) > 1:
                conflitos.update({email: "REGISTRO_DOCENTE associado a mais de um E_MAIL na planilha" for email in emails})

        filtradas = []
        # Reutiliza somente registros informados na própria planilha.
        for dados in validas:
            if dados["email"] in conflitos:
                ignoradas.append({"linha": dados["numero"], "motivo": conflitos[dados["email"]]})
                continue
            if dados["email"] in registros_por_email:
                dados["registro"] = next(iter(registros_por_email[dados["email"]]))
            chave = (dados["codigo"], dados["turma"], dados["email"])
            if chave in vistas:
                duplicadas += 1
                continue
            vistas.add(chave)
            filtradas.append(dados)
        return filtradas, ignoradas, duplicadas

    @staticmethod
    def _validar_linha(dados):
        if len(dados["nome"]) < 2:
            return "nome da disciplina muito curto"
        teste = Usuario()
        try:
            teste.email = dados["email"]
        except (TypeError, ValueError):
            return f"e-mail inválido ({dados['email']})"
        try:
            teste.nome = dados["professor"]
        except (TypeError, ValueError) as erro:
            return f"nome do docente inválido: {erro}"
        dados["professor"] = teste.nome
        return None

    def _usuario_service(self):
        # Import local: evita dependência circular entre os services.
        from api.services.usuario_service import Usuario_service
        if not self.__usuario_dao:
            raise resposta_erro_http(500, "Cadastro de usuários indisponível na importação")
        return Usuario_service(self.__usuario_dao)

    _CAMPOS_DISCIPLINA = ["nome_disciplina",
                        "turma",
                        "alunos",
                        ]
    
    _CAMPOS_PROFESSOR = ["nome","registro"]

    
    def criar(self, json_disciplina: dict) -> bool:
        print("disciplina_service.criar()")

        obj_disciplina = Disciplina()
        self.setar_modelo_disciplina(obj_disciplina, json_disciplina)
        obj_disciplina.codigo_disciplina = json_disciplina.get("codigo_disciplina")

        codigo_existe = self.__disciplina_dao.campo_existe("codigo_disciplina",obj_disciplina.codigo_disciplina)
        if codigo_existe:
            raise resposta_erro_http(
                400,
                "Código repetido",
                {"mensagem":f"A disciplina com o código {obj_disciplina.codigo_disciplina} já está cadastrado"}
            )
        return self.__disciplina_dao.criar(obj_disciplina)
    
    
    def consulta(self, filtro) -> list[dict]:
        print("disciplina_service.consulta()")
        disciplinas = self.__disciplina_dao.consulta(filtro)
        for disciplina in disciplinas:
            alunos = disciplina.pop("alunos", [])
            disciplina.pop("ativo", None)
            disciplina["quantidade_alunos"] = len(alunos)
        return disciplinas
    

    def atualizar(self, json_disciplina: dict, codigo_disciplina: str) -> bool:
        print("disciplina_service.atualizar()")

        obj_disciplina = Disciplina()
        self.setar_modelo_disciplina(obj_disciplina, json_disciplina)
        obj_disciplina.codigo_disciplina = codigo_disciplina
        return self.__disciplina_dao.atualizar(obj_disciplina)
    

    def excluir(self, codigo_disciplina: str) -> bool:
        print("disciplina_service.excluir()")
        obj_disciplina = Disciplina()
        obj_disciplina.codigo_disciplina = codigo_disciplina
        return self.__disciplina_dao.excluir(obj_disciplina.codigo_disciplina)
    
        
    def setar_modelo_disciplina(self, obj_disciplina, json_disciplina):
        for campo in self._CAMPOS_DISCIPLINA:
            setattr(obj_disciplina, campo, json_disciplina.get(campo))

        dados_professor = json_disciplina.get("professor")
        professor = Usuario()
        for campo in self._CAMPOS_PROFESSOR:
            setattr(professor,campo,dados_professor.get(campo))

        obj_disciplina.professor = professor
