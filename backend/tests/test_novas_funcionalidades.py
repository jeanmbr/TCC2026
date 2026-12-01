import io
import os
import unittest

import pandas as pd
from flask import Flask, jsonify
from werkzeug.datastructures import FileStorage

from api.middlewares.jwt_middleware import configurar_jwt, perfis_permitidos
from api.modelos.usuario import Usuario
from api.services.aluno_service import Aluno_service
from api.services.disciplina_service import Disciplina_service
from api.services.questao_service import Questao_service
from api.utils.jwt_token import gerar_token
from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.texto_questao import conteudo_preenchido, justificar_html
from tests.fakes import FakeAlunoDao, FakeDisciplinaDao, FakeQuestaoDao, FakeUsuarioDao, imagem_png
from tests.test_fluxos_api import payload_questao

PROFESSOR = "Professor"
PROCESSO = "Processo pedagógico"


class JustificarTextoTest(unittest.TestCase):
    def test_justifica_e_mantem_formatacao(self):
        html = '<p class="ql-align-center">Texto <strong>forte</strong> e <em>itálico</em></p>'
        resultado = justificar_html(html)
        self.assertIn('class="ql-align-justify"', resultado)
        self.assertIn("text-align: justify", resultado)
        self.assertNotIn("ql-align-center", resultado)
        self.assertIn("<strong>forte</strong>", resultado)
        self.assertIn("<em>itálico</em>", resultado)

    def test_substitui_alinhamento_inline_e_e_idempotente(self):
        resultado = justificar_html('<p style="color: red; text-align: right">a</p>')
        self.assertIn("color: red", resultado)
        self.assertNotIn("right", resultado)
        self.assertEqual(justificar_html(resultado), resultado)

    def test_questao_salva_justificada_com_correta_mantida(self):
        service = Questao_service(FakeQuestaoDao())
        dados = payload_questao(1)["questao"]
        dados["enunciado"] = '<p class="ql-align-right"><u>Enunciado</u></p>'
        dados["alternativas"] = [f'<p class="ql-align-center">{letra}</p>' for letra in "ABCDE"]
        dados["alternativa_correta"] = dados["alternativas"][2]
        questao = service.criar(dados)
        self.assertIn("<u>Enunciado</u>", questao["enunciado"])
        self.assertIn("ql-align-justify", questao["enunciado"])
        self.assertTrue(all("ql-align-justify" in a["texto"] for a in questao["alternativas"]))
        self.assertEqual(questao["alternativa_correta"], questao["alternativas"][2]["id"])


class QuestaoSoImagemTest(unittest.TestCase):
    def test_enunciado_e_alternativas_so_com_imagem(self):
        service = Questao_service(FakeQuestaoDao())
        dados = payload_questao(1)["questao"]
        dados["enunciado"] = f'<p><img src="{imagem_png(5)}" width="100" height="50"></p>'
        dados["alternativas"] = [f'<p><img src="{imagem_png(10 + i)}"></p>' for i in range(5)]
        dados["alternativa_correta"] = dados["alternativas"][0]
        questao = service.criar(dados)
        self.assertIn("<img", questao["enunciado"])

    def test_enunciado_vazio_continua_recusado(self):
        service = Questao_service(FakeQuestaoDao())
        dados = payload_questao(1)["questao"]
        dados["enunciado"] = "<p><br></p>"
        with self.assertRaises(ValueError):
            service.criar(dados)

    def test_conteudo_preenchido(self):
        self.assertTrue(conteudo_preenchido('<p><img src="data:image/png;base64,AA"></p>'))
        self.assertFalse(conteudo_preenchido("<p> </p>"))
        self.assertFalse(conteudo_preenchido("<p><img></p>"))


class ImportacaoPlanilhasTest(unittest.TestCase):
    ALUNOS = (
        "ALUNO,NOME_ALUNO,TURMA_PREF,SERIE,SIT,ALUNO_EMAIL,LEGAL_EMAIL\n"
        "50230616,Levi Correia,EConAdm-3PMA,3,Pre-Mat,levi@example.com,resp@example.com\n"
        "50230617,Ana Souza,EConInf-1PMA,1,Pre-Mat,,\n"
    )
    DISCIPLINAS = (
        "﻿TURMA;DISCIPLINA;NOME_DISCIPLINA;NOME_DOCENTE;E_MAIL\n"
        "EConAdm-3PMA;MCH0015;Geografia;Carlos Silva;carlos@example.com\n"
        "EConAdm-3PMA;MCH0015;Geografia;Carlos Silva;carlos@example.com\n"
        "EConInf-1PMA;MCH0015;Geografia;Daniela Santos;\n"
        "EConInf-1PMA;M900605;Estágio Supervisionado;;\n"
        "EConInf-1PMA;MMT0039;Matemática (AP);Thais Cibele Gusmao de Oliveira;Thais.Oliveira@example.com\n"
    )

    @staticmethod
    def arquivo(texto, nome):
        return FileStorage(io.BytesIO(texto.encode("utf-8")), filename=nome)

    def importar_alunos(self, dao):
        return Aluno_service(dao).importar_excel(self.arquivo(self.ALUNOS, "alunos.csv"))

    def test_alunos_csv_no_formato_do_sistema_academico(self):
        dao = FakeAlunoDao()
        resultado = self.importar_alunos(dao)
        self.assertEqual(resultado["processados"], 2)
        self.assertEqual(resultado["turmas"], ["EConAdm-3PMA", "EConInf-1PMA"])
        self.assertEqual(dao.documentos[50230616]["turma"], "EConAdm-3PMA")

    def test_alunos_em_xlsx(self):
        df = pd.read_csv(io.StringIO(self.ALUNOS), dtype=str, keep_default_na=False)
        conteudo = io.BytesIO()
        df.to_excel(conteudo, index=False)
        conteudo.seek(0)
        resultado = Aluno_service(FakeAlunoDao()).importar_excel(FileStorage(conteudo, filename="alunos.xlsx"))
        self.assertEqual(resultado["processados"], 2)

    def test_formato_nao_suportado(self):
        with self.assertRaises(resposta_erro_http):
            Aluno_service(FakeAlunoDao()).importar_excel(self.arquivo(self.ALUNOS, "alunos.txt"))

    def test_disciplinas_turmas_e_professores(self):
        alunos = FakeAlunoDao()
        self.importar_alunos(alunos)
        usuarios = FakeUsuarioDao()
        professor = Usuario()
        professor.registro, professor.nome, professor.email = 7, "Carlos Silva", "carlos@example.com"
        professor.role, professor.ativo, professor.senha = PROFESSOR, True, "Senha123!"
        professor.gerar_hash_senha()
        usuarios.criar(professor)
        senha_original = usuarios.documentos[7]["senha"]

        disciplinas = FakeDisciplinaDao()
        disciplinas.documentos["legado"] = {"codigo_disciplina": "MCH0015", "nome_disciplina": "Geo antiga",
                                            "turma": "X", "professor": {"registro": 7}}
        resultado = Disciplina_service(disciplinas, usuario_dao=usuarios, aluno_dao=alunos).importar_planilha(
            self.arquivo(self.DISCIPLINAS, "professores_disciplinas.csv"))

        # Linha repetida contada; linhas sem e-mail ou docente ignoradas; professor novo criado.
        self.assertEqual(resultado["processadas"], 2)
        self.assertEqual(resultado["linhas_duplicadas"], 1)
        self.assertEqual([i["linha"] for i in resultado["linhas_ignoradas"]], [4, 5])
        self.assertEqual(resultado["professores_existentes"], 1)
        self.assertEqual([p["email"] for p in resultado["professores_criados"]], ["thais.oliveira@example.com"])
        self.assertEqual(resultado["disciplinas_repetidas_removidas"], 0)
        self.assertIn("legado", disciplinas.documentos)

        # Usuário existente não tem a senha trocada.
        self.assertEqual(usuarios.documentos[7]["senha"], senha_original)
        novo = usuarios.buscar_por_email("thais.oliveira@example.com")
        self.assertEqual(novo["role"], PROFESSOR)
        self.assertEqual(novo["nome"], "Thais Cibele Gusmao de Oliveira")
        self.assertTrue(novo["deve_alterar_senha"])
        senha = Usuario()
        senha.set_senha_hash(novo["senha"])
        self.assertTrue(senha.verificar_senha("thais.oliveira@example.com"))

        vinculo = disciplinas.documentos[("MCH0015", "EConAdm-3PMA", "carlos silva")]
        self.assertEqual(vinculo["professor"]["registro"], 7)
        self.assertEqual(vinculo["alunos"], [50230616])
        self.assertEqual(disciplinas.documentos[("MMT0039", "EConInf-1PMA", "thais cibele gusmao de oliveira")]
                         ["professor"]["registro"], novo["registro"])

    def test_planilha_sem_linhas_completas(self):
        texto = "TURMA;DISCIPLINA;NOME_DISCIPLINA;NOME_DOCENTE;E_MAIL\nEConInf-1PMA;MCH0015;Geografia;Daniela Santos;\n"
        with self.assertRaises(resposta_erro_http):
            Disciplina_service(FakeDisciplinaDao(), usuario_dao=FakeUsuarioDao(), aluno_dao=FakeAlunoDao()).importar_planilha(
                self.arquivo(texto, "professores.csv"))

    def test_login_por_email_com_senha_inicial(self):
        from api.services.usuario_service import Usuario_service
        os.environ["JWT_SECRET"] = "segredo-de-teste-com-tamanho-suficiente-para-hs256"
        usuarios = FakeUsuarioDao()
        Usuario_service(usuarios).criar_professores_importados([{"nome": "Ana da Silva", "email": "ana@example.com"}])
        sessao = Usuario_service(usuarios).login({"email": "ANA@example.com", "senha": "ana@example.com"})
        self.assertIsNone(sessao["usuario"]["registro"])
        self.assertTrue(sessao["usuario"]["deve_alterar_senha"])
        with self.assertRaises(resposta_erro_http):
            Usuario_service(usuarios).login({"email": "ana@example.com", "senha": "errada"})


class JwtTest(unittest.TestCase):
    def setUp(self):
        os.environ["JWT_SECRET"] = "segredo-de-teste-com-tamanho-suficiente-para-hs256"
        self.usuarios = FakeUsuarioDao()
        for registro, nome, role in [(1, "Professor Teste", PROFESSOR), (2, "Pedagogico Teste", PROCESSO)]:
            usuario = Usuario()
            usuario.registro, usuario.nome, usuario.email = registro, nome, f"u{registro}@example.com"
            usuario.role, usuario.ativo, usuario.senha = role, True, "Senha123!"
            usuario.gerar_hash_senha()
            self.usuarios.criar(usuario)
            self.usuarios.documentos[registro]["deve_alterar_senha"] = False

        app = Flask(__name__)
        configurar_jwt(app, self.usuarios)

        @app.errorhandler(resposta_erro_http)
        def erro(e):
            return jsonify({"sucesso": False, "mensagem": e.mensagem}), e.httpCode

        for rota, metodo in [("/api/v1/usuarios/login", "POST"), ("/api/v1/questoes/", "GET"),
                             ("/api/v1/alunos/excel", "POST"), ("/api/v1/disciplinas/excel", "POST")]:
            app.add_url_rule(rota, f"{metodo}{rota}", lambda: jsonify({"sucesso": True}), methods=[metodo])
        self.http = app.test_client()

    def token(self, registro):
        doc = self.usuarios.documentos[registro]
        return {"Authorization": f"Bearer {gerar_token(doc)['token']}"}

    def test_login_publico_e_demais_rotas_exigem_token(self):
        self.assertEqual(self.http.post("/api/v1/usuarios/login").status_code, 200)
        self.assertEqual(self.http.get("/api/v1/questoes/").status_code, 401)
        self.assertEqual(self.http.get("/api/v1/questoes/", headers={"Authorization": "Bearer x.y.z"}).status_code, 401)
        self.assertEqual(self.http.get("/api/v1/questoes/", headers=self.token(1)).status_code, 200)

    def test_importacao_exclusiva_do_processo_pedagogico(self):
        for rota in ["/api/v1/alunos/excel", "/api/v1/disciplinas/excel"]:
            self.assertEqual(self.http.post(rota, headers=self.token(1)).status_code, 403)
            self.assertEqual(self.http.post(rota, headers=self.token(2)).status_code, 200)

    def test_token_revogado_quando_usuario_desativado(self):
        cabecalho = self.token(2)
        self.usuarios.documentos[2]["ativo"] = False
        self.assertEqual(self.http.get("/api/v1/questoes/", headers=cabecalho).status_code, 401)

    def test_regras_de_perfil(self):
        self.assertEqual(perfis_permitidos("POST", "/api/v1/provas/criar-prova"), (PROCESSO,))
        self.assertEqual(perfis_permitidos("PATCH", "/api/v1/provas/abc/enviar"), (PROFESSOR,))
        self.assertIn(PROFESSOR, perfis_permitidos("GET", "/api/v1/provas"))


if __name__ == "__main__":
    unittest.main()
