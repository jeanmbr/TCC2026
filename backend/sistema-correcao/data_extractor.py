"""Leitura do QR e das dez colunas do modelo CartaoResposta.vue."""

import cv2
import numpy as np

from image_processor import nivelar_iluminacao

LARGURA_PADRAO = 1200
ALTURA_PADRAO = 286
ALTERNATIVAS = "ABCDE"


def ler_qrcode(imagem):
    """Tentativas proporcionais e limitadas, preservando a margem branca do QR."""
    detector = cv2.QRCodeDetector()
    for fator in (1, 2, 3):
        escala = min(fator, 3600 / max(imagem.shape[:2]))
        tentativa = cv2.resize(imagem, None, fx=escala, fy=escala,
                               interpolation=cv2.INTER_CUBIC) if escala != 1 else imagem
        tentativa = cv2.copyMakeBorder(tentativa, 12, 12, 12, 12, cv2.BORDER_CONSTANT,
                                       value=(255, 255, 255))
        resultado, _, _ = detector.detectAndDecode(tentativa)
        if resultado:
            return resultado
    return None


def detectar_respostas(imagem):
    """Mede tinta no interior das células, usando o branco do cartão como base.

    Otsu por célula transforma ruído de JPEG em tinta nas células vazias.
    Exige preenchimento substancial e rejeita duas marcas na mesma coluna.
    """
    cinza = nivelar_iluminacao(cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY))
    limite_tinta = min(180, float(np.percentile(cinza, 90)) - 55)
    respostas = {}
    for questao in range(10):
        preenchimentos = []
        for alternativa in range(5):
            x = 160.5 + questao * 48.65
            y = 114.5 + alternativa * 28.5
            celula = cinza[round(y+7):round(y+21.5), round(x+12):round(x+36.65)]
            preenchimentos.append(float((celula < limite_tinta).mean()))
        ordenadas = sorted(preenchimentos, reverse=True)
        marcada = ordenadas[0] >= .25 and ordenadas[1] < .20
        respostas[questao+1] = ALTERNATIVAS[int(np.argmax(preenchimentos))] if marcada else None
    return respostas


def extrair_dados(gabarito, original=None):
    # Recorte obtido dos vértices validados na imagem original. Um QR avulso
    # na página não pode identificar respostas de outro cartão.
    qrcode = ler_qrcode(original) if original is not None else None
    if not qrcode:
        qrcode = ler_qrcode(gabarito)
    return {"qrcode": qrcode or "NÃO ENCONTRADO", "respostas": detectar_respostas(gabarito)}
