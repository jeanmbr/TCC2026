from api.utils.resposta_json import Resposta_json

class Verificar_arquivo:
    
    @staticmethod
    def verificar_integridade(arquivo,tipo_arquivo):
        if not arquivo:
            return Resposta_json.erro(
                mensagem = "Arquivo não enviado",
                detalhes = "A planilha não foi enviada na requisição",
                codigo = 400
            )
        
        tipos = tipo_arquivo if isinstance(tipo_arquivo, tuple) else (tipo_arquivo,)
        if not (arquivo.filename or "").lower().endswith(tipos):
            return Resposta_json.erro(
                mensagem = "Formato inválido",
                detalhes = f"O tipo de arquivo deve ser {' ou '.join(tipos)}",
                codigo = 400
            )
        
        return None