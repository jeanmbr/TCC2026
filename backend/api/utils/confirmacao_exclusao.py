from api.utils.resposta_erro_http import resposta_erro_http


def exigir_confirmacao_exclusao(confirmacao, grupo):
    esperado = {"professores": "EXCLUIR PROFESSORES", "alunos": "EXCLUIR ALUNOS"}[grupo]
    if confirmacao != esperado:
        raise resposta_erro_http(400, f"Para confirmar esta exclusão, digite {esperado}.")
