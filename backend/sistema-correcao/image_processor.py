"""Localização do cartão pelo contorno e pela grade do modelo de impressão."""

import cv2
import numpy as np

LARGURA_PADRAO = 1200
ALTURA_PADRAO = 286


class ErroLeitura(ValueError):
    def __init__(self, codigo, mensagem, status=422):
        super().__init__(mensagem)
        self.codigo = codigo
        self.status = status


def ordenar_pontos(pontos):
    """Ordena ciclicamente, sem repetir vértices em cartões a 45 graus."""
    pontos = np.asarray(pontos, dtype=np.float32).reshape(4, 2)
    centro = pontos.mean(axis=0)
    angulos = np.arctan2(pontos[:, 1] - centro[1], pontos[:, 0] - centro[0])
    pontos = pontos[np.argsort(angulos)]
    return np.roll(pontos, -np.argmin(pontos.sum(axis=1)), axis=0)


def _orientacoes(pontos):
    pontos = ordenar_pontos(pontos)
    lados = np.linalg.norm(np.roll(pontos, -1, axis=0) - pontos, axis=1)
    inicio = 0 if lados[0] + lados[2] >= lados[1] + lados[3] else 1
    return [np.roll(pontos, -inicio, axis=0), np.roll(pontos, -(inicio + 2), axis=0)]


def _transformar(imagem, pontos, largura, altura):
    destino = np.float32([[0, 0], [largura - 1, 0],
                          [largura - 1, altura - 1], [0, altura - 1]])
    matriz = cv2.getPerspectiveTransform(np.float32(pontos), destino)
    return cv2.warpPerspective(imagem, matriz, (largura, altura),
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


def nivelar_iluminacao(cinza):
    """Compensa sombra e luz desigual (fotos de celular) dividindo pelo branco local do papel.

    O fechamento com núcleo maior que uma célula apaga linhas e marcações e deixa só o fundo.
    Em digitalizações uniformes o fundo já é constante e a imagem praticamente não muda.
    """
    fundo = cv2.morphologyEx(cinza, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (61, 61)))
    fundo = cv2.GaussianBlur(fundo, (0, 0), 15)
    branco = float(np.percentile(fundo, 95))
    nivelada = cinza.astype(np.float32) * (branco / np.maximum(fundo.astype(np.float32), 1))
    return np.clip(nivelada, 0, 255).astype(np.uint8)


def _pontuar_grade(cartao):
    """Exige 11 divisórias verticais e seis linhas das alternativas.

    Coordenadas do CartaoResposta.vue; a margem acomoda rasterização.
    """
    cinza = nivelar_iluminacao(cv2.cvtColor(cartao, cv2.COLOR_BGR2GRAY))
    escuros = cinza < min(190, float(np.percentile(cinza, 90)) - 45)
    # Um bloco preenchido também cobre todas as posições das linhas.
    # A grade real tem predominância de papel branco entre as divisórias.
    if not .01 < escuros[115:257, 161:647].mean() < .5:
        return 0.0
    verticais = []
    for x in [160.5 + i * 48.65 for i in range(11)]:
        x = round(x)
        verticais.append(float(escuros[91:253, x-3:x+4].any(axis=1).mean()))
    horizontais = []
    for y in [114.5 + i * 28.5 for i in range(6)]:
        y = round(y)
        horizontais.append(float(escuros[y-3:y+4, 165:643].any(axis=0).mean()))
    if sum(v > .70 for v in verticais) < 10 or min(horizontais) < .75:
        return 0.0
    return float(np.mean(verticais + horizontais))


def encontrar_gabarito(imagem):
    """Localiza a grade interna sem depender da área relativa da página."""
    escala = min(1.0, 2000 / max(imagem.shape[:2]))
    analise = cv2.resize(imagem, None, fx=escala, fy=escala) if escala < 1 else imagem
    cinza = cv2.cvtColor(analise, cv2.COLOR_BGR2GRAY)
    _, global_ = cv2.threshold(cinza, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    adaptativa = cv2.adaptiveThreshold(cinza, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY_INV, 31, 15)
    candidatos = []
    for mascara in (global_, adaptativa):
        # Inclui contornos dentro da borda externa de uma página.
        contornos, _ = cv2.findContours(mascara, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contorno in contornos:
            if cv2.contourArea(contorno) < 2500:
                continue
            aprox = cv2.approxPolyDP(contorno, .015 * cv2.arcLength(contorno, True), True)
            if len(aprox) != 4 or not cv2.isContourConvex(aprox):
                continue
            pontos = ordenar_pontos(aprox)
            lados = np.linalg.norm(np.roll(pontos, -1, axis=0) - pontos, axis=1)
            proporcao = max(lados[0]+lados[2], lados[1]+lados[3]) / min(lados[0]+lados[2], lados[1]+lados[3])
            if min(lados) < 40 or not 2.8 < proporcao < 5.8:
                continue
            pontos /= escala
            if any(np.max(np.abs(pontos - anterior)) < 8 / escala for anterior in candidatos):
                continue
            candidatos.append(pontos)

    encontrados = []
    for pontos in candidatos:
        for orientados in _orientacoes(pontos):
            cartao = _transformar(imagem, orientados, LARGURA_PADRAO, ALTURA_PADRAO)
            pontuacao = _pontuar_grade(cartao)
            if pontuacao:
                encontrados.append((pontuacao, orientados))
    if not encontrados:
        return None
    encontrados.sort(key=lambda item: item[0], reverse=True)
    melhor = encontrados[0][1]
    # Dois cartões distintos não permitem associar respostas a um único QR.
    for _, outro in encontrados[1:]:
        if np.linalg.norm(melhor.mean(axis=0) - outro.mean(axis=0)) > min(imagem.shape[:2]) * .1:
            raise ErroLeitura("MULTIPLOS_CARTOES", "Mais de um cartão-resposta localizado. Envie uma imagem por cartão.")
    return melhor


def corrigir_perspectiva(imagem, pontos):
    """Normaliza vértices já orientados pela estrutura da grade."""
    return _transformar(imagem, pontos, LARGURA_PADRAO, ALTURA_PADRAO)


def preparar_imagem(imagem_bytes):
    """Retorna cartão normalizado e recorte na resolução original para o QR."""
    if not imagem_bytes:
        raise ErroLeitura("IMAGEM_INVALIDA", "Imagem vazia ou inválida.", 400)
    imagem = cv2.imdecode(np.frombuffer(imagem_bytes, np.uint8), cv2.IMREAD_COLOR)
    if imagem is None:
        raise ErroLeitura("IMAGEM_INVALIDA", "Não foi possível decodificar a imagem.", 400)
    pontos = encontrar_gabarito(imagem)
    if pontos is None:
        raise ErroLeitura("CARTAO_NAO_LOCALIZADO", "Cartão-resposta não localizado com segurança. Envie uma imagem nítida com todas as bordas do cartão.")
    largura = round(max(np.linalg.norm(pontos[1]-pontos[0]), np.linalg.norm(pontos[2]-pontos[3])))
    altura = round(max(np.linalg.norm(pontos[3]-pontos[0]), np.linalg.norm(pontos[2]-pontos[1])))
    original = _transformar(imagem, pontos, largura, altura)
    return corrigir_perspectiva(imagem, pontos), original


def processar_imagem(imagem_bytes):
    return preparar_imagem(imagem_bytes)[0]
