import io
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd
from werkzeug.datastructures import FileStorage

from api.DAOs.usuario_dao import Usuario_dao
from api.modelos.usuario import Usuario
from api.services.disciplina_service import Disciplina_service
from api.utils.resposta_erro_http import resposta_erro_http
from tests.fakes import FakeAlunoDao, FakeDisciplinaDao, FakeUsuarioDao


COLUNAS = 'TURMA;DISCIPLINA;NOME_DISCIPLINA;REGISTRO_DOCENTE;NOME_DOCENTE;E_MAIL\n'


class RegistroDocenteTest(unittest.TestCase):
    def setUp(self):
        self.usuarios = FakeUsuarioDao()
        self.disciplinas = FakeDisciplinaDao()
        self.service = Disciplina_service(self.disciplinas, usuario_dao=self.usuarios, aluno_dao=FakeAlunoDao())

    def importar(self, linhas):
        return self.service.importar_planilha(FileStorage(io.BytesIO((COLUNAS+linhas).encode('utf-8-sig')),
                                                        filename='professores_disciplinas.csv'))

    def existente(self, registro, email, ativo=True):
        # Cadastro anterior simulado: permite verificar que a importação não troca a senha.
        self.usuarios.documentos[registro] = {'registro': registro, 'nome': 'Pessoa Existente',
            'email': email, 'ativo': ativo, 'role': 'Professor', 'senha': 'hash-preservado'}

    def test_csv_usa_registro_e_o_vincula_a_disciplina(self):
        resultado = self.importar('Turma A;MAT;Matemática;00123;Ana Silva;ana@example.com\n')
        self.assertEqual(resultado['professores_criados'][0]['registro'], 123)
        self.assertEqual(self.disciplinas.documentos[('MAT','Turma A','ana silva')]['professor']['registro'], 123)
        professor = self.usuarios.documentos[123]
        self.assertTrue(professor['deve_alterar_senha'])
        modelo = Usuario()
        modelo.set_senha_hash(professor['senha'])
        self.assertTrue(modelo.verificar_senha('ana@example.com'))

    def test_xlsx_aceita_registro_numerico(self):
        df = pd.DataFrame([{'TURMA':'Turma A','DISCIPLINA':'MAT','NOME_DISCIPLINA':'Matemática',
                            'REGISTRO_DOCENTE': 456.0,'NOME_DOCENTE':'Ana Silva','E_MAIL':'ana@example.com'}])
        arquivo = io.BytesIO()
        df.to_excel(arquivo,index=False)
        arquivo.seek(0)
        resultado = self.service.importar_planilha(FileStorage(arquivo,filename='professores.xlsx'))
        self.assertEqual(resultado['professores_criados'][0]['registro'],456)

    def test_vazio_cadastra_sem_registro_e_preserva_o_informado(self):
        resultado = self.importar('Turma A;MAT;Matemática;;Ana Silva;ana@example.com\n'
                                 'Turma B;FIS;Física;900000;Bruno Silva;bruno@example.com\n')
        registros = {p['email']:p['registro'] for p in resultado['professores_criados']}
        self.assertEqual(registros, {'ana@example.com':None,'bruno@example.com':900000})

    def test_registro_informado_em_outra_linha_do_mesmo_professor(self):
        resultado = self.importar('Turma A;MAT;Matemática;;Ana Silva;ana@example.com\n'
                                 'Turma A;MAT;Matemática;321;Ana Silva;ana@example.com\n'
                                 'Turma B;FIS;Física;321;Ana Silva;ana@example.com\n')
        self.assertEqual(resultado['linhas_duplicadas'],1)
        self.assertEqual(resultado['processadas'],2)
        self.assertEqual(resultado['professores_criados'][0]['registro'],321)
        self.assertEqual(set(self.usuarios.documentos),{321})

    def test_reimportacao_preserva_senha_e_registro(self):
        self.existente(123,'ana@example.com')
        antes = deepcopy(self.usuarios.documentos)
        antes[123]['nome'] = 'Ana Silva'
        for _ in range(2):
            resultado = self.importar('Turma A;MAT;Matemática;123;Ana Silva;ANA@example.com\n')
            self.assertEqual(resultado['professores_criados'],[])
            self.assertEqual(resultado['professores_existentes'],1)
            self.assertEqual(self.usuarios.documentos,antes)

    def test_email_cadastrado_com_outro_registro_nao_e_renumerado(self):
        self.existente(123,'ana@example.com')
        antes = deepcopy(self.usuarios.documentos)
        resultado = self.importar('Turma A;MAT;Matemática;456;Ana Silva;ana@example.com\n')
        self.assertEqual(resultado['processadas'],0)
        self.assertEqual(resultado['total_linhas_ignoradas'],1)
        self.assertIn('não corresponde',resultado['linhas_ignoradas'][0]['motivo'])
        self.assertEqual(self.usuarios.documentos,antes)
        self.assertFalse(self.disciplinas.documentos)

    def test_registro_ocupado_nao_sobrescreve_usuario(self):
        self.existente(123,'outra@example.com')
        antes = deepcopy(self.usuarios.documentos)
        resultado = self.importar('Turma A;MAT;Matemática;123;Ana Silva;ana@example.com\n')
        self.assertEqual(resultado['processadas'],0)
        self.assertIn('já pertence',resultado['linhas_ignoradas'][0]['motivo'])
        self.assertEqual(self.usuarios.documentos,antes)

    def test_registro_ocupado_por_conta_inativa_tambem_e_recusado(self):
        self.existente(123,'outra@example.com',ativo=False)
        resultado = self.importar('Turma A;MAT;Matemática;123;Ana Silva;ana@example.com\n')
        self.assertEqual(resultado['total_linhas_ignoradas'],1)
        self.assertEqual(self.usuarios.documentos[123]['email'],'outra@example.com')

    def test_registros_invalidos_sao_listados_sem_impedir_linha_valida(self):
        valores = ['ABC123','-1','0','1.5','1e3','9223372036854775808']
        linhas = ''.join(f'Turma A;MAT;Matemática;{r};Ana Silva;ana{i}@example.com\n' for i,r in enumerate(valores))
        resultado = self.importar(linhas+'Turma B;FIS;Física;555;Bruno Silva;bruno@example.com\n')
        self.assertEqual(resultado['processadas'],1)
        self.assertEqual(resultado['total_linhas_ignoradas'],len(valores))
        self.assertTrue(all('REGISTRO_DOCENTE' in i['motivo'] for i in resultado['linhas_ignoradas']))
        self.assertEqual(set(self.usuarios.documentos),{555})

    def test_conflitos_na_planilha_nao_criam_professores(self):
        for linhas in [
            'Turma A;MAT;Matemática;123;Ana Silva;ana@example.com\nTurma A;MAT;Matemática;456;Ana Silva;ana@example.com\n',
            'Turma A;MAT;Matemática;123;Ana Silva;ana@example.com\nTurma B;FIS;Física;123;Bruno Silva;bruno@example.com\n',
        ]:
            with self.subTest(linhas=linhas):
                with self.assertRaises(resposta_erro_http) as contexto:
                    self.importar(linhas)
                self.assertEqual(contexto.exception.httpCode,400)
                self.assertEqual(contexto.exception.erro['total_erros'],2)
                self.assertFalse(self.usuarios.documentos)
                self.assertFalse(self.disciplinas.documentos)


class RegistroDocenteDaoTest(unittest.TestCase):
    def test_busca_registros_inclui_inativos_e_oculta_senha(self):
        colecao = MagicMock()
        colecao.find.return_value = [{'registro':123,'ativo':False}]
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda:{'usuarios':colecao}))
        self.assertEqual(dao.buscar_por_registros({123}),{123:{'registro':123,'ativo':False}})
        colecao.find.assert_called_once_with({'registro':{'$in':[123]}},{'_id':0,'senha':0})

    def test_upsert_nunca_atualiza_uma_conta_que_ocupa_o_registro(self):
        colecao = MagicMock()
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda:{'usuarios':colecao}))
        dao.criar_professores_importados([{'registro':123,'email':'ana@example.com','senha':'hash'}])
        operacao = colecao.bulk_write.call_args.args[0][0]
        self.assertEqual(operacao._filter,{'$or':[{'email':'ana@example.com'},{'registro':123}]})
        self.assertEqual(set(operacao._doc),{'$setOnInsert'})


if __name__ == '__main__':
    unittest.main()
