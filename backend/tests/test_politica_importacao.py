import io
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd
from werkzeug.datastructures import FileStorage

from api.DAOs.aluno_dao import Aluno_dao
from api.DAOs.usuario_dao import Usuario_dao
from api.services.aluno_service import Aluno_service
from api.services.disciplina_service import Disciplina_service
from api.utils.resposta_erro_http import resposta_erro_http
from tests.fakes import FakeAlunoDao, FakeDisciplinaDao, FakeUsuarioDao


class BancoImportacaoFake:
    def __init__(self):
        self.dados = {'alunos':[{'matricula_aluno':12345678,'turma':'Antiga','campo_antigo':True}],
                      'disciplinas':[{'turma':'Turma A','professor':{'registro':7},'alunos':[12345678]},
                                     {'turma':'Antiga','professor':{'registro':8},'alunos':[12345678]}],
                      'usuarios':[{'registro':7}], 'provas':[{'nota':9}]}
        self.indices = {'alunos':{'ra_unico':{'v':2,'key':[('matricula_aluno',1)],'unique':True}}}
        self.falha = None
        self.renomeacoes = 0

    def __getitem__(self, nome):
        return ColecaoImportacaoFake(self,nome)

    def create_collection(self, nome, **options):
        self.dados[nome] = []
        return self[nome]

    def drop_collection(self, nome):
        self.dados.pop(nome,None)


class ColecaoImportacaoFake:
    def __init__(self,banco,nome):
        self.banco,self.nome = banco,nome

    def count_documents(self,filtro):
        return len(self.banco.dados.get(self.nome,[]))

    def index_information(self):
        return self.banco.indices.get(self.nome,{})

    def options(self):
        return {}

    def insert_many(self,docs,ordered=True):
        self.banco.dados[self.nome] = deepcopy(docs)
        if self.banco.falha == 'insercao':
            raise RuntimeError('Falha simulada antes da publicação')

    def create_indexes(self,modelos):
        self.banco.indices[self.nome] = {m.document['name']:dict(m.document) for m in modelos}
        if self.banco.falha == 'indice':
            raise RuntimeError('Falha simulada de índice')

    def rename(self,nome,dropTarget=False):
        if self.banco.falha == 'rename':
            raise RuntimeError('Falha simulada de publicação')
        if not dropTarget:
            raise AssertionError('É necessária substituição da base anterior')
        self.banco.dados[nome] = self.banco.dados.pop(self.nome)
        self.banco.indices[nome] = self.banco.indices.pop(self.nome,{})
        self.banco.renomeacoes += 1

    def bulk_write(self,operacoes,ordered=False):
        if self.nome != 'disciplinas':
            raise AssertionError('A sincronização só pode alterar as listas de alunos das disciplinas')
        for op in operacoes:
            for doc in self.banco.dados[self.nome]:
                esperado = op._filter['turma']
                corresponde = doc['turma'] not in esperado['$nin'] if isinstance(esperado,dict) else doc['turma'] == esperado
                if corresponde:
                    doc.update(deepcopy(op._doc['$set']))


class SubstituicaoAlunosTest(unittest.TestCase):
    def test_substitui_todos_os_registros_e_sincroniza_listas_sem_alterar_docentes_ou_notas(self):
        banco = BancoImportacaoFake()
        dao = Aluno_dao(SimpleNamespace(get_banco_de_dados=lambda:banco))
        professores = deepcopy(banco.dados['usuarios'])
        provas = deepcopy(banco.dados['provas'])
        docs = [{'matricula_aluno':87654321,'turma':'Turma A','nome_aluno':'Ana Silva'}]
        resultado = dao.importar_excel(docs)
        self.assertEqual(banco.dados['alunos'],docs)
        self.assertEqual(banco.dados['disciplinas'][0]['alunos'],[87654321])
        self.assertEqual(banco.dados['disciplinas'][1]['alunos'],[])
        self.assertEqual(banco.dados['usuarios'],professores)
        self.assertEqual(banco.dados['provas'],provas)
        self.assertTrue(banco.indices['alunos']['ra_unico']['unique'])
        self.assertEqual(resultado['modo'],'substituicao')
        self.assertEqual(resultado['anteriores'],1)
        self.assertEqual(banco.renomeacoes,1)
        self.assertFalse(any(n.startswith('alunos_importacao_') for n in banco.dados))

    def test_falhas_antes_da_troca_preservam_toda_a_base_anterior(self):
        for fase in ['insercao','indice','rename']:
            with self.subTest(fase=fase):
                banco = BancoImportacaoFake()
                banco.falha = fase
                antes = deepcopy(banco.dados)
                dao = Aluno_dao(SimpleNamespace(get_banco_de_dados=lambda:banco))
                with self.assertRaises(RuntimeError):
                    dao.importar_excel([{'matricula_aluno':87654321,'turma':'Turma A'}])
                self.assertEqual(banco.dados,antes)
                self.assertEqual(banco.renomeacoes,0)

    def test_csv_invalido_vazio_ou_repetido_nao_altera_alunos(self):
        dao = FakeAlunoDao()
        dao.documentos = {12345678:{'nome_aluno':'Aluno Antigo'}}
        antes = deepcopy(dao.documentos)
        colunas = ['ALUNO','NOME_ALUNO','TURMA_PREF','SERIE','SIT']
        valido = [87654321,'Ana Silva','Turma 2026 A',3,'Pre-Mat']
        for df in [pd.DataFrame(columns=colunas),pd.DataFrame([[87654321,'','Turma 2026 A',3,'Pre-Mat']],columns=colunas),
                   pd.DataFrame([valido,valido],columns=colunas)]:
            with self.assertRaises(resposta_erro_http):
                Aluno_service(dao).importar_excel(df)
            self.assertEqual(dao.documentos,antes)
            self.assertFalse(dao.importacoes)

    def test_mesma_matricula_nao_mantem_campos_antigos_ausentes_da_nova_planilha(self):
        dao = FakeAlunoDao()
        dao.documentos = {87654321:{'nome_aluno':'Nome Antigo','email_responsavel':'antigo@example.com','campo_antigo':True}}
        df = pd.DataFrame([{'ALUNO':87654321,'NOME_ALUNO':'Ana Silva','TURMA_PREF':'Turma 2026 A','SERIE':3,'SIT':'Pre-Mat'}])
        Aluno_service(dao).importar_excel(df)
        self.assertEqual(dao.documentos[87654321]['nome_aluno'],'Ana Silva')
        self.assertNotIn('email_responsavel',dao.documentos[87654321])
        self.assertNotIn('campo_antigo',dao.documentos[87654321])


class DiferencasProfessoresTest(unittest.TestCase):
    def setUp(self):
        self.usuarios,self.disciplinas = FakeUsuarioDao(),FakeDisciplinaDao()
        self.usuarios.documentos = {
            7:{'registro':7,'nome':'Ana Silva','email':'ana@example.com','role':'Professor','ativo':True,'senha':'hash-preservado','deve_alterar_senha':False},
            8:{'registro':8,'nome':'Bruno Souza','email':'bruno@example.com','role':'Professor','ativo':True,'senha':'outro-hash'},
        }
        self.disciplinas.documentos['vinculo-ausente'] = {'codigo_disciplina':'FIS','nome_disciplina':'Física',
            'turma':'Turma B','professor':{'registro':8,'email':'bruno@example.com','nome':'Bruno Souza'},'alunos':[]}
        self.disciplinas.remover_repetidas = MagicMock(side_effect=AssertionError('Importação não pode remover vínculos'))
        self.service = Disciplina_service(self.disciplinas,usuario_dao=self.usuarios,aluno_dao=FakeAlunoDao())

    def importar(self,linhas):
        csv = 'TURMA;DISCIPLINA;NOME_DISCIPLINA;REGISTRO_DOCENTE;NOME_DOCENTE;E_MAIL\n'+linhas
        return self.service.importar_planilha(FileStorage(io.BytesIO(csv.encode()),filename='professores.csv'))

    def test_adiciona_diferencas_atualiza_nome_e_preserva_ausentes_e_senha(self):
        ausente = deepcopy(self.usuarios.documentos[8])
        vinculo = deepcopy(self.disciplinas.documentos['vinculo-ausente'])
        linhas = ('Turma A;MAT;Matemática;7;Ana Souza;ana@example.com\n'
                  'Turma C;QUI;Química;;Carla Silva;carla@example.com\n')
        r = self.importar(linhas)
        self.assertEqual(len(r['professores_criados']),1)
        self.assertEqual(r['professores_atualizados'],1)
        self.assertEqual(self.usuarios.documentos[7]['nome'],'Ana Souza')
        self.assertEqual(self.usuarios.documentos[7]['senha'],'hash-preservado')
        self.assertFalse(self.usuarios.documentos[7]['deve_alterar_senha'])
        self.assertEqual(self.usuarios.documentos[8],ausente)
        self.assertEqual(self.disciplinas.documentos['vinculo-ausente'],vinculo)
        self.disciplinas.remover_repetidas.assert_not_called()
        repeticao = self.importar(linhas)
        self.assertEqual(repeticao['professores_criados'],[])
        self.assertEqual(repeticao['professores_atualizados'],0)
        self.assertEqual(repeticao['atualizadas'],0)

    def test_docente_removido_manualmente_nao_e_reativado_pela_planilha(self):
        self.usuarios.documentos[7]['ativo'] = False
        antes = deepcopy(self.usuarios.documentos)
        r = self.importar('Turma A;MAT;Matemática;7;Ana Souza;ana@example.com\n')
        self.assertEqual(r['processadas'],0)
        self.assertEqual(r['total_linhas_ignoradas'],1)
        self.assertEqual(self.usuarios.documentos,antes)

    def test_dao_de_atualizacao_nao_altera_credenciais_ou_perfil(self):
        colecao = MagicMock()
        dao = Usuario_dao(SimpleNamespace(get_banco_de_dados=lambda:{'usuarios':colecao}))
        dao.atualizar_nomes_professores_importados([{'email':'ana@example.com','nome':'Ana Souza'}])
        operacao = colecao.bulk_write.call_args.args[0][0]
        self.assertEqual(operacao._doc,{'$set':{'nome':'Ana Souza'}})
        self.assertEqual(operacao._filter['role'],'Professor')
        self.assertTrue(operacao._filter['ativo'])
        colecao.delete_many.assert_not_called()


if __name__ == '__main__':
    unittest.main()
