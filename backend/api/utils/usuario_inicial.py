"""Conta pedagógica definida na inicialização do serviço."""

from api.modelos.usuario import Usuario


def inicializar_usuario_pedagogico(usuario_dao):
    """Cria ou sobrescreve exclusivamente o registro 00001 (inteiro 1).

    A senha solicitada é restaurada a cada inicialização, inclusive quando
    esse registro já está ocupado por uma conta anterior.
    """
    usuario = Usuario()
    usuario.registro = 1
    usuario.nome = "Processo Pedagógico"
    usuario.email = "processo.pedagogico@processo.com"
    usuario.role = "Processo pedagógico"
    usuario.ativo = True
    usuario.senha = "Processos123@univap.br"
    usuario.gerar_hash_senha()
    usuario_dao.salvar_usuario_inicial(usuario)
