
import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(BASE_DIR, ".env"))

from servidor import Servidor


def criar_app():
    porta = int(os.getenv("PORTA", "3005"))

    servidor = Servidor(porta=porta)
    servidor.init()

    # Obtém a aplicação Flask através do método público.
    app = servidor.get_app()

    if not callable(app):
        raise TypeError(
            f"A aplicação Flask não é chamável. Tipo recebido: {type(app)}"
        )

    return app


app = criar_app()


if __name__ == "__main__":
    porta = int(os.getenv("PORTA", "3005"))
    app.run(host="127.0.0.1", port=porta)
