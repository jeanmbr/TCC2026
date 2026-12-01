from functools import wraps
from flask import request
from api.utils.resposta_erro_http import resposta_erro_http

class Questao_middleware:
    def validar_body(self, f):
        @wraps(f)
        def decorated_function(*args,**kwargs):
            print(" questao_middleware.validar_body()")
            body = request.get_json(silent=True)

            if not isinstance(body, dict) or not isinstance(body.get('questao'), dict):
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'questão' é obrigatório!"})
            
            questao = body['questao']
            campos_obrigatorios = ["professor","assunto","disciplina",
                                    "tipo_questao","dificuldade",
                                    "enunciado"]

            for campo in campos_obrigatorios:
                if campo not in questao:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem":f"O campo '{campo}' é obrigatório!"})
                
            tipo = str(questao.get("tipo_questao", "")).strip().title()

            if tipo != "Objetiva":
                raise resposta_erro_http(
                    400,
                    "Erro na validação de dados",
                    {"mensagem": "Apenas questões objetivas são permitidas"}
                )

            if not ("alternativas" in questao and "alternativa_correta" in questao):
                raise resposta_erro_http(
                    400,
                    "Erro na validação de dados",
                    {"mensagem": "Questão objetiva exige alternativas e alternativa correta"}
                )
                                
            professor = questao["professor"]
                                
            if not isinstance(professor, dict):
                                
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O campo 'professor' deve ser um objeto!"})
            campos_obrigatorios_professor = ["nome"]

            for campo_professor in campos_obrigatorios_professor:
                if campo_professor not in professor:
                    raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": f"O campo '{campo_professor}' do professor é obrigatório!"})
                
            return f(*args, **kwargs)
        return decorated_function
    
    def validar_id_questao(self,f):
        @wraps(f)
        def decorated_function(*args,**kwargs):
            print(" questao_middleware.validar_id()")
            if '_id' not in kwargs:
                raise resposta_erro_http(400, "Erro na validação de dados", {"mensagem": "O parâmetro '_id' é obrigatório!"})
            return f(*args, **kwargs)
        return decorated_function
