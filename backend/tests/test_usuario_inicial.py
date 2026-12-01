import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pymongo.errors import DuplicateKeyError

from api.DAOs.usuario_dao import Usuario_dao
from api.modelos.usuario import Usuario
from api.services.usuario_service import Usuario_service
from api.utils.usuario_inicial import inicializar_usuario_pedagogico


class ColecaoInicialFake:
    def __init__(self):
        self.documentos = {}

    def create_index(self, *args, **kwargs):
        pass

    def update_one(self, filtro, atualizacao, upsert=False):
        registro = filtro['registro']
        self.documentos.setdefault(registro, {}).update(deepcopy(atualizacao['$set']))
        return SimpleNamespace(matched_count=1)

    def find_one(self, filtro, projection=None):
        doc = self.documentos.get(filtro.get('registro'))
        if 'email' in filtro:
            import re
            doc = next((d for d in self.documentos.values()
                        if re.fullmatch(filtro['email']['$regex'], d.get('email', ''), re.I)), None)
        return deepcopy(doc) if doc and doc.get('ativo') else None


class UsuarioInicialTest(unittest.TestCase):
    def setUp(self):
        self.colecao = ColecaoInicialFake()
        self.dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda: {'usuarios': self.colecao}))

    def test_cria_conta_pedagogica_e_permite_login_por_00001_e_email(self):
        inicializar_usuario_pedagogico(self.dao)
        doc = self.colecao.documentos[1]
        self.assertEqual(doc['role'], 'Processo pedagógico')
        self.assertEqual(doc['email'], 'processo.pedagogico@processo.com')
        self.assertTrue(doc['ativo'])
        self.assertNotEqual(doc['senha'], 'Processos123@univap.br')
        service = Usuario_service(self.dao)
        for credenciais in [{'registro': '00001'}, {'email': doc['email']}]:
            resultado = service.login({**credenciais, 'senha': 'Processos123@univap.br'})
            self.assertEqual(resultado['usuario']['registro'], 1)
            self.assertEqual(resultado['usuario']['role'], 'Processo pedagógico')

    def test_sobrescreve_registro_1_preserva_demais_e_nao_duplica(self):
        self.colecao.documentos = {
            1: {'nome': 'Professor Teste', 'role': 'Professor', 'ativo': False, 'senha': 'hash-antigo'},
            2: {'nome': 'Outra Pessoa', 'role': 'Professor', 'senha': 'hash-preservado', 'ativo': True},
        }
        outro = deepcopy(self.colecao.documentos[2])
        for _ in range(2):
            inicializar_usuario_pedagogico(self.dao)
            doc = self.colecao.documentos[1]
            self.assertEqual(doc['role'], 'Processo pedagógico')
            self.assertTrue(doc['ativo'])
            modelo = Usuario()
            modelo.set_senha_hash(doc['senha'])
            self.assertTrue(modelo.verificar_senha('Processos123@univap.br'))
            self.assertEqual(self.colecao.documentos[2], outro)
            self.assertEqual(set(self.colecao.documentos), {1, 2})

    def test_dao_usa_upsert_restrito_ao_registro_1_e_indice_unico(self):
        colecao = MagicMock()
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda: {'usuarios': colecao}))
        inicializar_usuario_pedagogico(dao)
        colecao.create_index.assert_called_once_with(
            'registro', unique=True, name='registro_usuario_inicial_unico',
            partialFilterExpression={'registro': 1})
        args, kwargs = colecao.update_one.call_args
        self.assertEqual(args[0], {'registro': 1})
        self.assertEqual(set(args[1]), {'$set'})
        self.assertTrue(kwargs['upsert'])
        self.assertNotEqual(args[1]['$set']['senha'], 'Processos123@univap.br')

    def test_dao_trata_insercao_simultanea_de_outro_worker(self):
        colecao = MagicMock()
        colecao.update_one.side_effect = [DuplicateKeyError('registro duplicado'), SimpleNamespace(matched_count=1)]
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda: {'usuarios': colecao}))
        inicializar_usuario_pedagogico(dao)
        self.assertEqual(colecao.update_one.call_count, 2)
        self.assertEqual(colecao.update_one.call_args.args[0], {'registro': 1})

    def test_inicio_do_servico_inicializa_a_conta(self):
        from servidor import Servidor
        servidor = Servidor(porta=0)
        with patch('servidor.Banco_de_dados'), patch('servidor.Usuario_dao') as dao, \
                patch('servidor.inicializar_usuario_pedagogico') as inicializar, \
                patch('servidor.configurar_jwt'), patch('servidor.configurar_rate_limit'), \
                patch.object(Servidor, '_Servidor__setup_aluno'), \
                patch.object(Servidor, '_Servidor__setup_disciplina'), \
                patch.object(Servidor, '_Servidor__setup_questao'), \
                patch.object(Servidor, '_Servidor__setup_prova'):
            servidor.init()
            inicializar.assert_called_once_with(dao.return_value)


if __name__ == '__main__':
    unittest.main()
