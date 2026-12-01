"""Regras corrigidas na rodada de QA de ponta a ponta."""
import unittest

from api.modelos.usuario import Usuario
from api.services.questao_service import Questao_service
from api.utils.resposta_erro_http import resposta_erro_http
from api.utils.texto_questao import hash_enunciado, validar_conteudo_questao
from tests.fakes import FakeQuestaoDao
from tests.test_fluxos_api import payload_questao

CARLOS = {"registro": 2001, "email": "carlos@escola.com", "nome": "Carlos Pereira", "role": "Professor"}
ANA = {"registro": None, "email": "ana@escola.com", "nome": "Ana de Souza", "role": "Professor"}


class AlternativasTest(unittest.TestCase):
    def setUp(self):
        self.service = Questao_service(FakeQuestaoDao())
        self.dados = payload_questao(1)["questao"]

    def test_exige_exatamente_cinco(self):
        for alternativas in (["A", "B", "C", "D"], ["A", "B", "C", "D", "E", "F"]):
            with self.subTest(n=len(alternativas)), self.assertRaises(ValueError):
                self.service.criar({**self.dados, "alternativas": alternativas})

    def test_recusa_alternativas_iguais_ignorando_espacos_e_maiusculas(self):
        with self.assertRaisesRegex(ValueError, "alternativas 1 e 4"):
            self.service.criar({**self.dados, "alternativas": ["<p>Paris</p>", "B", "C", "<p>  PARIS </p>", "E"],
                                "alternativa_correta": "<p>Paris</p>"})


class EnunciadoRepetidoTest(unittest.TestCase):
    def test_hash_ignora_espacos_extras_e_nbsp(self):
        base = hash_enunciado("<p>Quanto é 2 + 2?</p>")
        self.assertEqual(base, hash_enunciado("<p>Quanto é 2 + 2?  </p>"))
        self.assertEqual(base, hash_enunciado("<p> Quanto é&nbsp;2 +  2?</p>"))
        self.assertNotEqual(base, hash_enunciado("<p>Quanto é 2 + 3?</p>"))

    def test_hash_diferencia_enunciados_so_com_imagem(self):
        a = hash_enunciado('<p><img src="data:image/png;base64,AAAA"></p>')
        b = hash_enunciado('<p><img src="data:image/png;base64,BBBB"></p>')
        self.assertNotEqual(a, b)
        self.assertNotEqual(hash_enunciado("<p><strong>x</strong></p>"), hash_enunciado("<p>x</p>"))


GIF_1X1 = "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


class ImagemEmbutidaTest(unittest.TestCase):
    def test_aceita_imagem_completa_e_url_externa(self):
        validar_conteudo_questao(f'<p><img src="data:image/gif;base64,{GIF_1X1}"></p>', 7000, "Enunciado")
        validar_conteudo_questao('<p><img src="https://exemplo.com/figura.png"></p>', 7000, "Enunciado")

    def test_recusa_imagem_truncada_ou_formato_desconhecido(self):
        for src in (f"data:image/gif;base64,{GIF_1X1[:-8]}", "data:image/png;base64,AAAA",
                    "data:image/png;base64,não-é-base64", "data:image/svg+xml;base64,PHN2Zz4=",
                    f"data:image/png;base64,{GIF_1X1}"):
            with self.subTest(src=src[:40]), self.assertRaisesRegex(ValueError, "imagem corrompida"):
                validar_conteudo_questao(f'<p><img src="{src}"></p>', 7000, "Alternativa 1")


class AutoriaQuestaoTest(unittest.TestCase):
    def setUp(self):
        self.service = Questao_service(FakeQuestaoDao())
        dados = payload_questao(1)["questao"]
        dados["professor"] = {"nome": "Ana de Souza"}  # o navegador tenta atribuir a outra pessoa
        self.questao = self.service.criar(dados, CARLOS)

    def test_autor_e_o_usuario_logado(self):
        self.assertEqual(self.questao["professor"], {"nome": "Carlos Pereira", "registro": 2001, "email": "carlos@escola.com"})

    def test_outro_professor_nao_edita_nem_exclui(self):
        dados = payload_questao(2)["questao"]
        for acao in (lambda: self.service.atualizar(dados, self.questao["_id"], ANA),
                     lambda: self.service.excluir(self.questao["_id"], ANA)):
            with self.assertRaises(resposta_erro_http) as erro:
                acao()
            self.assertEqual(erro.exception.httpCode, 403)

    def test_dono_edita_e_mantem_autoria(self):
        alterada = self.service.atualizar(payload_questao(2)["questao"], self.questao["_id"], CARLOS)
        self.assertEqual(alterada["professor"]["registro"], 2001)
        self.assertTrue(self.service.excluir(self.questao["_id"], CARLOS))


class RegistroUsuarioTest(unittest.TestCase):
    def test_registro_precisa_ser_inteiro_positivo(self):
        usuario = Usuario()
        for valor in (0, -5, True):
            with self.subTest(valor=valor), self.assertRaises((TypeError, ValueError)):
                usuario.registro = valor
        usuario.registro = 7
        self.assertEqual(usuario.registro, 7)

    def test_senha_com_espaco_nas_pontas_no_login(self):
        usuario = Usuario()
        usuario.senha = " Senha@123 "
        usuario.gerar_hash_senha()
        self.assertTrue(usuario.verificar_senha(" Senha@123 "))
        self.assertTrue(usuario.verificar_senha("Senha@123"))
        self.assertFalse(usuario.verificar_senha("Senha@124"))


if __name__ == "__main__":
    unittest.main()
