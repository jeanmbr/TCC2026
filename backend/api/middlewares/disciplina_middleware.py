from functools import wraps
from flask import request
from api.utils.resposta_erro_http import resposta_erro_http

class Disciplina_middleware:
    def validar_body(self,f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            print(" disciplina_middleware.validar_body()")
            body = request.get_json(silent=True)

            if not isinstance(body, dict) or not isinstance(body.get('disciplina'), dict):
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'disciplina' é obrigatório!"})
            
            disciplina = body['disciplina']
            campos_obrigatorios = ["codigo_disciplina","nome_disciplina",
                                "professor","turma","alunos"]

            for campo in campos_obrigatorios:
                if campo not in disciplina:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": f"O campo '{campo}' é obrigatório!"})
                
            professor = disciplina['professor']
                
            if not isinstance(professor, dict):
                
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'professor' deve ser um objeto!"})
            campos_obrigatorios_professor = ["registro", "nome"]
            
            for campo_professor in campos_obrigatorios_professor:
                if campo_professor not in professor:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": f"O campo '{campo_professor}' do professor é obrigatório!"})
            
            return f(*args, **kwargs)
        return decorated_function
    
    def validar_body_alterar(self,f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            print(" disciplina_middleware.validar_body()")
            body = request.get_json(silent=True)

            if not isinstance(body, dict) or not isinstance(body.get('disciplina'), dict):
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'disciplina' é obrigatório!"})
            
            disciplina = body['disciplina']
            campos_obrigatorios = ["nome_disciplina",
                                "professor","turma","alunos"]

            for campo in campos_obrigatorios:
                if campo not in disciplina:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": f"O campo '{campo}' é obrigatório!"})
                
            professor = disciplina['professor']
                
            if not isinstance(professor, dict):
                
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'professor' deve ser um objeto!"})
            campos_obrigatorios_professor = ["registro", "nome"]
            
            for campo_professor in campos_obrigatorios_professor:
                if campo_professor not in professor:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": f"O campo '{campo_professor}' do professor é obrigatório!"})
            
            return f(*args, **kwargs)
        return decorated_function
    
    def validar_codigo_param(self,f):
        @wraps(f)
        def decorated_function(*args,**kwargs):
            print(" aluno_middleware.validar_matricula_param()")
            if 'codigo_disciplina' not in kwargs:
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O parâmetro 'codigo_matricula' é obrigatório!"})
            return f(*args, **kwargs)
        return decorated_function