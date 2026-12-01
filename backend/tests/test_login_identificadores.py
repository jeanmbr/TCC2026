"""Confere a seleção e os filtros Mongo usados no login, sem banco real."""
import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from api.DAOs.usuario_dao import Usuario_dao
from api.modelos.usuario import Usuario
from api.services.usuario_service import Usuario_service
from api.utils.resposta_erro_http import resposta_erro_http


class LoginIdentificadoresTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        modelo = Usuario()
        modelo.senha = 'Senha123!'
        modelo.gerar_hash_senha()
        cls.usuario = {'registro': 123456, 'nome': 'Maria Silva',
                       'email': 'maria.silva+teste@example.com', 'senha': modelo.senha,
                       'ativo': True, 'role': 'Professor', 'deve_alterar_senha': False}

    def setUp(self):
        self.colecao = MagicMock()
        self.colecao.find_one.return_value = self.usuario.copy()
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda: {'usuarios': self.colecao}))
        self.service = Usuario_service(dao)

    def test_login_por_registro_consulta_registro_numerico_e_usuario_ativo(self):
        for registro in [123456, ' 123456 ']:
            with self.subTest(registro=registro):
                resultado = self.service.login({'registro': registro, 'senha': 'Senha123!'})
                self.assertEqual(resultado['usuario']['registro'], 123456)
                self.colecao.find_one.assert_called_with({'registro': 123456, 'ativo': True}, {'_id': 0})

    def test_login_por_email_consulta_email_exato_sem_diferenciar_maiusculas(self):
        resultado = self.service.login({'email': ' MARIA.SILVA+TESTE@EXAMPLE.COM ', 'senha': 'Senha123!'})
        self.assertEqual(resultado['usuario']['email'], self.usuario['email'])
        self.colecao.find_one.assert_called_once_with(
            {'email': {'$regex': '^' + re.escape(self.usuario['email']) + '$', '$options': 'i'},
             'ativo': True}, {'_id': 0})

    def test_email_tambem_e_aceito_no_campo_registro(self):
        resultado = self.service.login({'registro': self.usuario['email'], 'senha': 'Senha123!'})
        self.assertEqual(resultado['usuario']['registro'], 123456)
        self.assertIn('email', self.colecao.find_one.call_args.args[0])

    def test_senha_incorreta_ou_usuario_nao_encontrado_recusam_login(self):
        for credenciais in [{'email': self.usuario['email'], 'senha': 'Errada123!'},
                            {'registro': 123456, 'senha': 'Errada123!'}]:
            with self.subTest(credenciais=credenciais):
                with self.assertRaises(resposta_erro_http) as contexto:
                    self.service.login(credenciais)
                self.assertEqual(contexto.exception.httpCode, 401)
        self.colecao.find_one.return_value = None
        for chave, valor in [('email', self.usuario['email']), ('registro', 123456)]:
            with self.assertRaises(resposta_erro_http) as contexto:
                self.service.login({chave: valor, 'senha': 'Senha123!'})
            self.assertEqual(contexto.exception.httpCode, 401)


if __name__ == '__main__':
    unittest.main()
