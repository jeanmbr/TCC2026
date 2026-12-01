"""Cria uma conta do Processo pedagogico (a que cadastra as demais).

--verificar: nao cria nada. Codigo 0 = ja existe conta ativa; 3 = nao existe; outro = erro.
"""
import os
import sys
from getpass import getpass
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

load_dotenv(BACKEND / ".env")

from api.banco_de_dados.banco_de_dados import Banco_de_dados
from api.DAOs.usuario_dao import Usuario_dao
from api.modelos.usuario import Usuario


def perguntar(texto, aplicar, oculto=False):
    while True:
        try:
            aplicar((getpass if oculto else input)(texto).strip())
            return
        except (ValueError, TypeError) as erro:
            print(f"  {erro}. Tente de novo.")


def main():
    dao = Usuario_dao(Banco_de_dados(os.getenv("URI_BD"), os.getenv("NOME_BD")))
    if "--verificar" in sys.argv:
        return 0 if dao.consulta({"role": "Processo pedagógico", "ativo": True}) else 3

    print("\n=== Conta do Processo pedagógico ===")
    usuario = Usuario()
    usuario.role = "Processo pedagógico"
    usuario.ativo = True

    def registro(valor):
        if not valor.isascii() or not valor.isdigit() or int(valor) < 1:
            raise ValueError("O registro deve ter só números")
        if dao.campo_existe("registro", int(valor)):
            raise ValueError("Já existe um usuário com esse registro")
        usuario.registro = int(valor)

    def email(valor):
        usuario.email = valor
        if dao.campo_existe("email", usuario.email):
            raise ValueError("Já existe um usuário com esse e-mail")

    def senha(valor):
        usuario.senha = valor
        if getpass("Repita a senha (não aparece na tela): ").strip() != valor:
            raise ValueError("As senhas não são iguais")

    perguntar("Registro (número de login): ", registro)
    perguntar("Nome completo: ", lambda v: setattr(usuario, "nome", v))
    perguntar("E-mail: ", email)
    print("A senha precisa de 6 caracteres ou mais, uma maiúscula, um número e um símbolo.")
    perguntar("Senha (não aparece na tela): ", senha, oculto=True)
    usuario.gerar_hash_senha()
    if not dao.criar_se_ausente(usuario):
        print("[ERRO] O usuário não foi criado.")
        return 1
    print("[OK] Conta criada. O sistema pedirá uma nova senha no primeiro acesso.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        sys.exit(1)
