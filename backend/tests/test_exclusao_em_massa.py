import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock

from flask import Flask

from api.controles.aluno_controle import Aluno_controle
from api.controles.usuario_controle import Usuario_controle
from api.DAOs.aluno_dao import Aluno_dao
from api.DAOs.usuario_dao import Usuario_dao
from api.middlewares.aluno_middleware import Aluno_middleware
from api.middlewares.usuario_middleware import Usuario_middleware
from api.middlewares.jwt_middleware import configurar_jwt
from api.roteador.aluno_rotas import Aluno_rotas
from api.roteador.usuario_rotas import Usuario_rotas
from api.services.aluno_service import Aluno_service
from api.services.usuario_service import Usuario_service
from api.utils.jwt_token import gerar_token
from api.utils.resposta_erro_http import resposta_erro_http
from tests.fakes import FakeAlunoDao, FakeUsuarioDao


class ExclusaoMassaHttpTest(unittest.TestCase):
    def setUp(self):
        self.usuarios = FakeUsuarioDao()
        self.usuarios.documentos = {
            1:{'registro':1,'email':'processo@example.com','nome':'Processo Pedagógico','role':'Processo pedagógico','ativo':True,'senha':'hash-processo'},
            2:{'registro':2,'email':'professor@example.com','nome':'Professor Exemplo','role':'Professor','ativo':True,'senha':'hash-professor','deve_alterar_senha':False},
            3:{'registro':3,'email':'inativo@example.com','nome':'Professor Inativo','role':'Professor','ativo':False,'senha':'hash-inativo'},
            'sem@example.com':{'registro':None,'email':'sem@example.com','nome':'Sem Registro','role':'Professor','ativo':True,'senha':'hash-sem','deve_alterar_senha':False},
        }
        self.alunos = FakeAlunoDao()
        self.alunos.documentos = {12345678:{'ativo':True},87654321:{'ativo':False}}
        app = Flask(__name__)
        app.config['TESTING'] = True
        app.register_blueprint(Usuario_rotas(Usuario_middleware(),Usuario_controle(Usuario_service(self.usuarios))).criar_rotas(),url_prefix='/api/v1/usuarios')
        app.register_blueprint(Aluno_rotas(Aluno_middleware(),Aluno_controle(Aluno_service(self.alunos))).criar_rotas(),url_prefix='/api/v1/alunos')
        configurar_jwt(app,self.usuarios)

        @app.errorhandler(resposta_erro_http)
        def erro(error):
            return {'mensagem':error.mensagem},error.httpCode

        self.http = app.test_client()
        self.processo = {'Authorization':'Bearer '+gerar_token(self.usuarios.documentos[1])['token']}
        self.professor = {'Authorization':'Bearer '+gerar_token(self.usuarios.documentos[2])['token']}

    def test_sem_confirmacao_ou_frase_de_outro_grupo_nao_exclui_nada(self):
        antes_u,antes_a = deepcopy(self.usuarios.documentos),deepcopy(self.alunos.documentos)
        for rota in ['/api/v1/usuarios/professores/todos','/api/v1/alunos/todos']:
            for corpo in [{},{'confirmacao':True},{'confirmacao':'EXCLUIR'},[],{'confirmacao':None}]:
                with self.subTest(rota=rota,corpo=corpo):
                    self.assertEqual(self.http.delete(rota,json=corpo,headers=self.processo).status_code,400)
            errada = 'EXCLUIR ALUNOS' if 'professores' in rota else 'EXCLUIR PROFESSORES'
            self.assertEqual(self.http.delete(rota,json={'confirmacao':errada},headers=self.processo).status_code,400)
        self.assertEqual(self.usuarios.documentos,antes_u)
        self.assertEqual(self.alunos.documentos,antes_a)

    def test_sem_login_e_professor_nao_podem_excluir_em_massa(self):
        for rota,frase in [('/api/v1/usuarios/professores/todos','EXCLUIR PROFESSORES'),('/api/v1/alunos/todos','EXCLUIR ALUNOS')]:
            self.assertEqual(self.http.delete(rota,json={'confirmacao':frase}).status_code,401)
            self.assertEqual(self.http.delete(rota,json={'confirmacao':frase},headers=self.professor).status_code,403)
        self.assertEqual(len(self.usuarios.documentos),4)
        self.assertEqual(len(self.alunos.documentos),2)

    def test_exclui_professores_ativos_inativos_e_sem_registro_preservando_processo_e_alunos(self):
        processo = deepcopy(self.usuarios.documentos[1])
        alunos = deepcopy(self.alunos.documentos)
        r = self.http.delete('/api/v1/usuarios/professores/todos',json={'confirmacao':'EXCLUIR PROFESSORES'},headers=self.processo)
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['data']['excluidos'],3)
        self.assertEqual(self.usuarios.documentos,{1:processo})
        self.assertEqual(self.alunos.documentos,alunos)
        # O token de um docente excluído deixa de autorizar novas requisições.
        self.assertEqual(self.http.delete('/api/v1/alunos/todos',json={'confirmacao':'EXCLUIR ALUNOS'},headers=self.professor).status_code,401)
        novamente = self.http.delete('/api/v1/usuarios/professores/todos',json={'confirmacao':'EXCLUIR PROFESSORES'},headers=self.processo)
        self.assertEqual(novamente.json['data']['excluidos'],0)

    def test_exclui_todos_os_alunos_sem_alterar_usuarios(self):
        usuarios = deepcopy(self.usuarios.documentos)
        r = self.http.delete('/api/v1/alunos/todos',json={'confirmacao':'EXCLUIR ALUNOS'},headers=self.processo)
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['data']['excluidos'],2)
        self.assertFalse(self.alunos.documentos)
        self.assertEqual(self.usuarios.documentos,usuarios)


class ExclusaoMassaDaoTest(unittest.TestCase):
    def test_delete_professores_usa_exclusivamente_o_perfil_professor(self):
        usuarios = MagicMock()
        usuarios.delete_many.return_value.deleted_count = 3
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda:{'usuarios':usuarios}))
        self.assertEqual(dao.excluir_todos_professores(),3)
        usuarios.delete_many.assert_called_once_with({'role':'Professor'})
        usuarios.drop.assert_not_called()

    def test_delete_alunos_limpa_listas_das_disciplinas_sem_apagar_outros_documentos(self):
        alunos,disciplinas,usuarios,provas = [MagicMock() for _ in range(4)]
        alunos.delete_many.return_value.deleted_count = 2
        dao = Aluno_dao(SimpleNamespace(get_banco_de_dados=lambda:{'alunos':alunos,'disciplinas':disciplinas,'usuarios':usuarios,'provas':provas}))
        self.assertEqual(dao.excluir_todos(),2)
        alunos.delete_many.assert_called_once_with({})
        disciplinas.update_many.assert_called_once_with({}, {'$set':{'alunos':[]}})
        disciplinas.delete_many.assert_not_called()
        usuarios.delete_many.assert_not_called()
        provas.delete_many.assert_not_called()


if __name__ == '__main__':
    unittest.main()
