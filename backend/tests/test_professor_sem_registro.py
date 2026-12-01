import io
import unittest
from copy import deepcopy
from types import SimpleNamespace
from urllib.parse import quote
from unittest.mock import MagicMock

from flask import Flask
from werkzeug.datastructures import FileStorage

from api.controles.usuario_controle import Usuario_controle
from api.DAOs.disciplina_dao import Disciplina_dao
from api.middlewares.jwt_middleware import configurar_jwt
from api.middlewares.usuario_middleware import Usuario_middleware
from api.roteador.usuario_rotas import Usuario_rotas
from api.services.disciplina_service import Disciplina_service
from api.services.prova_service import Prova_service
from api.services.usuario_service import Usuario_service
from api.utils.jwt_token import decodificar_token
from api.utils.resposta_erro_http import resposta_erro_http
from tests.fakes import FakeAlunoDao, FakeDisciplinaDao, FakeProvaDao, FakeUsuarioDao


class UsuarioEmailDao(FakeUsuarioDao):
    def alterar_senha(self, identificador, senha_hash, deve_alterar_senha, senha_anterior):
        doc = self.documentos.get(identificador)
        if not doc or not doc['ativo'] or doc['senha'] != senha_anterior:
            return False
        doc.update(senha=senha_hash, deve_alterar_senha=deve_alterar_senha)
        return True


class ProfessorSemRegistroTest(unittest.TestCase):
    def setUp(self):
        self.dao = UsuarioEmailDao()
        self.disciplinas = FakeDisciplinaDao()
        self.service = Usuario_service(self.dao)
        self.email = 'ana+docente@example.com'
        arquivo = ('TURMA;DISCIPLINA;NOME_DISCIPLINA;REGISTRO_DOCENTE;NOME_DOCENTE;E_MAIL\n'
                   f'Turma A;MAT;Matemática;;Ana Silva;{self.email}\n'
                   'Turma B;FIS;Física;;Bruno Souza;bruno@example.com\n')
        self.resultado = Disciplina_service(self.disciplinas, usuario_dao=self.dao, aluno_dao=FakeAlunoDao()).importar_planilha(
            FileStorage(io.BytesIO(arquivo.encode()),filename='professores.csv'))
        app = Flask(__name__)
        app.config['TESTING'] = True
        app.register_blueprint(Usuario_rotas(Usuario_middleware(), Usuario_controle(self.service)).criar_rotas(),
                               url_prefix='/api/v1/usuarios')
        app.add_url_rule('/api/v1/questoes/',view_func=lambda:{'ok':True})
        configurar_jwt(app,self.dao)

        @app.errorhandler(resposta_erro_http)
        def erro(error):
            return {'mensagem':error.mensagem,'erro':error.erro},error.httpCode

        self.http = app.test_client()

    def login(self):
        resposta = self.http.post('/api/v1/usuarios/login',json={'usuario':{'email':self.email,'senha':self.email}})
        self.assertEqual(resposta.status_code,200,resposta.json)
        return resposta.json['data']

    def test_importacao_e_reimportacao_nao_inventam_registro(self):
        self.assertEqual(len(self.resultado['professores_criados']),2)
        self.assertTrue(all(u['registro'] is None for u in self.dao.documentos.values()))
        self.assertEqual(set(self.dao.documentos),{self.email,'bruno@example.com'})
        antes = deepcopy(self.dao.documentos)
        self.service.criar_professores_importados([{'nome':'Ana Silva','email':self.email}])
        self.assertEqual(self.dao.documentos,antes)

    def test_login_email_troca_senha_e_sessao_sem_registro(self):
        dados = self.login()
        self.assertIsNone(dados['usuario']['registro'])
        self.assertEqual(decodificar_token(dados['token'])['sub'],'email:'+self.email)
        headers = {'Authorization':'Bearer '+dados['token']}
        # A senha inicial deve ser trocada antes do acesso às demais rotas.
        self.assertEqual(self.http.get('/api/v1/questoes/',headers=headers).status_code,403)
        caminho='/api/v1/usuarios/'+quote(self.email,safe='')+'/alterar-senha'
        troca = self.http.patch(caminho,json={'usuario':{'senha_atual':self.email,'nova_senha':'Nova123!'}},headers=headers)
        self.assertEqual(troca.status_code,200,troca.json)
        token_novo = troca.json['data']['usuario']['token']
        self.assertEqual(self.http.get('/api/v1/questoes/',headers={'Authorization':'Bearer '+token_novo}).status_code,200)
        self.assertEqual(self.http.get('/api/v1/questoes/',headers=headers).status_code,401)
        self.assertIsNone(self.dao.documentos[self.email]['registro'])

    def test_nao_permite_alterar_senha_de_outro_professor_sem_registro(self):
        token = self.login()['token']
        resposta = self.http.patch('/api/v1/usuarios/bruno@example.com/alterar-senha',
            json={'usuario':{'senha_atual':'bruno@example.com','nova_senha':'Nova123!'}},
            headers={'Authorization':'Bearer '+token})
        self.assertEqual(resposta.status_code,403)

    def test_processo_redefine_senha_do_professor_sem_registro(self):
        antigo = self.login()['token']
        self.service.criar({'registro':1,'nome':'Processo Pedagógico','email':'processo@example.com',
                           'role':'Processo pedagógico','senha':'Processo123!'})
        token = self.service.login({'registro':1,'senha':'Processo123!'})['token']
        resposta = self.http.patch('/api/v1/usuarios/'+quote(self.email,safe='')+'/alterar-senha',
            json={'usuario':{'nova_senha':'Temp456!', 'solicitante':{'registro':1,'senha':'Processo123!'}}},
            headers={'Authorization':'Bearer '+token})
        self.assertEqual(resposta.status_code,200,resposta.json)
        self.assertTrue(self.dao.documentos[self.email]['deve_alterar_senha'])
        self.assertNotEqual(self.dao.documentos[self.email]['senha'],'Temp456!')
        self.assertEqual(self.http.get('/api/v1/questoes/',headers={'Authorization':'Bearer '+antigo}).status_code,401)
        login = self.service.login({'email':self.email,'senha':'Temp456!'})
        self.assertTrue(login['usuario']['deve_alterar_senha'])

    def test_prova_guarda_email_do_professor_sem_registro(self):
        dao = FakeProvaDao()
        service = Prova_service(dao,SimpleNamespace(),SimpleNamespace())
        prova = service.criar_prova({'professor':{'nome':'Ana Silva','registro':None,'email':self.email},
            'disciplina':{'codigo_disciplina':'MAT','nome_disciplina':'Matemática'},'id_turma':'Turma A',
            'tipo':'Objetiva','serie':3,'periodo_letivo':'1º período letivo','data_de_aplicacao':'2026-12-01',
            'quantidade_questoes':2})
        self.assertEqual(prova['professor']['email'],self.email)
        self.assertIsNone(prova['professor'].get('registro'))
        self.assertEqual(dao.documentos[prova['_id']]['professor']['email'],self.email)

    def test_limpeza_preserva_vinculos_com_email_e_sem_registro(self):
        colecao = MagicMock()
        colecao.find.return_value = [
            {'_id':i,'codigo_disciplina':'MAT','nome_disciplina':'Matemática','turma':'Turma A',
             'professor':{'registro':None,'email':email,'chave':'pessoa exemplo'}}
            for i,email in enumerate([self.email,'bruno@example.com'])]
        dao = Disciplina_dao(SimpleNamespace(get_banco_de_dados=lambda:{'disciplinas':colecao}))
        self.assertEqual(dao.remover_repetidas({'MAT':'Matemática'}),0)
        colecao.delete_many.assert_not_called()


if __name__ == '__main__':
    unittest.main()
