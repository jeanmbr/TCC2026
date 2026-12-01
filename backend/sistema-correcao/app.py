"""
Aplicação Flask para processamento de gabaritos de respostas.
"""

import logging
import time

from flask import Flask, request, jsonify

from image_processor import preparar_imagem, ErroLeitura
from data_extractor import extrair_dados


# ============================================================
# CONFIGURAÇÃO DE LOGS
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] [pid=%(process)d]: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler()
    ],
    force=True
)

logger = logging.getLogger("corretor_correcao")


# ============================================================
# APLICAÇÃO
# ============================================================

app = Flask(__name__)


# ============================================================
# CONFIGURAÇÃO DE HOST/PORTA (usada pelo __main__ e pelo log)
# ============================================================

HOST = "0.0.0.0"
PORT = 5000


@app.before_request
def registrar_requisicao():
    """Registra o início de cada requisição."""
    request.inicio_processamento = time.perf_counter()

    logger.info(
        "Requisição recebida: %s %s | IP: %s",
        request.method,
        request.path,
        request.remote_addr
    )


@app.after_request
def registrar_resposta(response):
    """Registra o resultado e o tempo de cada requisição."""
    inicio = getattr(request, "inicio_processamento", None)

    if inicio is not None:
        duracao = time.perf_counter() - inicio

        logger.info(
            "Requisição finalizada: %s %s | Status: %s | Tempo: %.3fs",
            request.method,
            request.path,
            response.status_code,
            duracao
        )

    return response


@app.route('/processar', methods=['POST'])
def processar():
    """Recebe e processa uma imagem de gabarito."""

    try:
        if 'imagem' not in request.files:
            logger.warning("Requisição sem o campo obrigatório 'imagem'.")

            return jsonify({
                "erro": "Nenhuma imagem enviada"
            }), 400

        imagem_file = request.files['imagem']
        imagem_bytes = imagem_file.read()

        if not imagem_bytes:
            logger.warning("Arquivo de imagem recebido está vazio.")

            return jsonify({
                "erro": "Arquivo de imagem vazio"
            }), 400

        logger.info(
            "Iniciando processamento da imagem: %s | Tamanho: %d bytes",
            imagem_file.filename,
            len(imagem_bytes)
        )

        # Normalização da imagem
        inicio = time.perf_counter()
        gabarito, original = preparar_imagem(imagem_bytes)

        logger.info(
            "Imagem normalizada em %.3fs",
            time.perf_counter() - inicio
        )

        # Extração dos dados
        inicio = time.perf_counter()
        dados = extrair_dados(gabarito, original)
        if dados["qrcode"] == "NÃO ENCONTRADO":
            raise ErroLeitura("QR_ILEGIVEL", "Cartão-resposta localizado, mas o QR Code está ilegível. Envie uma imagem com maior nitidez.")

        logger.info(
            "Dados extraídos em %.3fs",
            time.perf_counter() - inicio
        )

        logger.info("Processamento concluído com sucesso.")

        return jsonify(dados), 200

    except ErroLeitura as erro:
        logger.warning("Falha de leitura: %s", erro.codigo)
        return jsonify({"erro": str(erro), "codigo": erro.codigo}), erro.status

    except Exception:
        logger.exception("Erro durante o processamento do gabarito.")

        return jsonify({
            "erro": "Erro interno durante o processamento do gabarito."
        }), 500


@app.route('/health', methods=['GET'])
def health():
    """Verifica se a API está operacional."""

    return jsonify({
        "status": "ok"
    }), 200


@app.errorhandler(404)
def rota_nao_encontrada(error):
    logger.warning(
        "Rota não encontrada: %s %s",
        request.method,
        request.path
    )

    return jsonify({
        "erro": "Rota não encontrada"
    }), 404


@app.errorhandler(405)
def metodo_nao_permitido(error):
    logger.warning(
        "Método não permitido: %s %s",
        request.method,
        request.path
    )

    return jsonify({
        "erro": "Método não permitido"
    }), 405


# ============================================================
# PONTO DE ENTRADA (apenas para execução direta `python app.py`)
# ============================================================

if __name__ == '__main__':
    logger.info(
        "Iniciando aplicação Flask em http://%s:%d (modo direto, debug=False)",
        HOST,
        PORT
    )

    app.run(
        debug=False,
        host=HOST,
        port=PORT
    )
