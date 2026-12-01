"""Regressão do leitor sem API principal, banco ou gravação de notas.

Execute: backend/.venv-leitor/Scripts/python.exe -m unittest discover
         -s backend/sistema-correcao/tests -v
As amostras reais são opcionais; defina GABARITOS_TESTE para outra pasta.
"""
import importlib.util
import io
import logging
import os
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np

LEITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LEITOR))
from image_processor import preparar_imagem, processar_imagem
from data_extractor import detectar_respostas

spec = importlib.util.spec_from_file_location("app_leitor_teste", LEITOR / "app.py")
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)
logging.getLogger("corretor_correcao").setLevel(logging.ERROR)

ID = "6b081ca741fdc0b93b8c4f16"
RESPOSTAS = "ABCDEABC"


def bytes_png(imagem):
    return cv2.imencode(".png", imagem)[1].tobytes()


def cartao_sintetico(respostas=RESPOSTAS):
    imagem = np.full((286, 1200, 3), 255, np.uint8)
    cv2.rectangle(imagem, (1, 1), (1198, 284), (0, 0, 0), 2)
    for x in [111.5] + [160.5 + i*48.65 for i in range(11)]:
        cv2.line(imagem, (round(x), 86), (round(x), 257), (0, 0, 0), 2)
    for y in [57.5, 86] + [114.5 + i*28.5 for i in range(6)]:
        cv2.line(imagem, (112, round(y)), (1198, round(y)), (0, 0, 0), 2)
    for coluna, letra in enumerate(respostas):
        if letra is not None:
            x = 160.5 + coluna*48.65
            y = 114.5 + "ABCDE".index(letra)*28.5
            cv2.rectangle(imagem, (round(x+3), round(y+3)),
                          (round(x+45), round(y+25)), (0, 0, 0), -1)
    qr = cv2.QRCodeEncoder_create().encode(ID)
    qr = cv2.resize(qr, (104, 104), interpolation=cv2.INTER_NEAREST)
    imagem[162:266, 4:108] = cv2.cvtColor(qr, cv2.COLOR_GRAY2BGR)
    return imagem


def pagina(cartao):
    imagem = np.full((1400, 1300, 3), 255, np.uint8)
    imagem[40:326, 50:1250] = cartao
    # Outro retângulo maior que o cartão não pode vencer pela área.
    cv2.rectangle(imagem, (30, 400), (1270, 1350), (0, 0, 0), 3)
    return imagem


class ClienteLeitorMixin:
    def setUp(self):
        self.client = modulo.app.test_client()

    def enviar(self, imagem):
        return self.client.post("/processar", data={"imagem": (io.BytesIO(bytes_png(imagem)), "prova.png")})

    def conferir(self, imagem, letras=RESPOSTAS, identificador=ID):
        resposta = self.enviar(imagem)
        self.assertEqual(resposta.status_code, 200, resposta.json)
        self.assertEqual(resposta.json["qrcode"], identificador)
        self.assertEqual(resposta.json["respostas"],
                         {str(i+1): letra for i, letra in enumerate(list(letras) + [None, None])})


class LeituraTest(ClienteLeitorMixin, unittest.TestCase):

    def test_pagina_com_retangulo_maior_e_cartao_recortado(self):
        cartao = cartao_sintetico()
        self.conferir(cartao)
        self.conferir(pagina(cartao))

    def test_rotacoes(self):
        for rotacao in [cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE]:
            with self.subTest(rotacao=rotacao):
                self.conferir(cv2.rotate(pagina(cartao_sintetico()), rotacao))
        for angulo in [8, 45]:
            imagem = pagina(cartao_sintetico())
            # A folga mantém todas as bordas dentro do quadro após a rotação.
            imagem = cv2.copyMakeBorder(imagem, 500, 500, 500, 500, cv2.BORDER_CONSTANT, value=(255,255,255))
            h, w = imagem.shape[:2]
            matriz = cv2.getRotationMatrix2D((w/2, h/2), angulo, 1)
            with self.subTest(angulo=angulo):
                self.conferir(cv2.warpAffine(imagem, matriz, (w,h), borderValue=(255,255,255)))

    def test_perspectiva(self):
        cartao = cartao_sintetico()
        matriz = cv2.getPerspectiveTransform(np.float32([[0,0],[1199,0],[1199,285],[0,285]]),
                                             np.float32([[70,100],[1240,60],[1195,375],[100,350]]))
        imagem = cv2.warpPerspective(cartao, matriz, (1350, 1000), borderValue=(255,255,255))
        self.conferir(imagem)

    def test_celulas_vazias_jpeg_e_marcacao_dupla(self):
        cartao = cartao_sintetico([])
        rng = np.random.default_rng(42)
        ruido = rng.normal(0, 3, cartao.shape)
        cartao = np.clip(cartao.astype(float) + ruido, 0, 255).astype(np.uint8)
        jpeg = cv2.imencode('.jpg', cartao, [cv2.IMWRITE_JPEG_QUALITY, 45])[1]
        normalizada = processar_imagem(jpeg.tobytes())
        self.assertTrue(all(v is None for v in detectar_respostas(normalizada).values()))
        cartao = cartao_sintetico()
        cv2.rectangle(cartao, (164, 147), (206, 168), (0, 0, 0), -1)
        self.assertIsNone(detectar_respostas(cartao)[1])

    def test_paginas_sem_cartao(self):
        self.assertEqual(self.enviar(np.full((900,1300,3), 255, np.uint8)).json["codigo"], "CARTAO_NAO_LOCALIZADO")
        for preenchido in [False, True]:
            imagem = np.full((900, 1300, 3), 255, np.uint8)
            cv2.rectangle(imagem, (40, 40), (1240, 326), (0,0,0), -1 if preenchido else 2)
            resposta = self.enviar(imagem)
            self.assertEqual(resposta.status_code, 422)
            self.assertEqual(resposta.json["codigo"], "CARTAO_NAO_LOCALIZADO")
        # O QR isolado não autoriza a normalização da página.
        imagem = np.full((900, 1300, 3), 255, np.uint8)
        imagem[162:266, 4:108] = cartao_sintetico()[162:266, 4:108]
        self.assertEqual(self.enviar(imagem).json["codigo"], "CARTAO_NAO_LOCALIZADO")

    def test_qr_ilegivel_e_imagem_invalida(self):
        cartao = cartao_sintetico()
        cartao[150:275, 3:109] = 255
        self.assertEqual(self.enviar(cartao).json["codigo"], "QR_ILEGIVEL")
        resposta = self.client.post('/processar', data={'imagem': (io.BytesIO(b'invalida'), 'x.jpg')})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json["codigo"], "IMAGEM_INVALIDA")

    def test_multiplos_cartoes(self):
        imagem = pagina(cartao_sintetico())
        imagem[600:886, 50:1250] = cartao_sintetico()
        self.assertEqual(self.enviar(imagem).json["codigo"], "MULTIPLOS_CARTOES")


PASTA = Path(os.environ.get('GABARITOS_TESTE', str(Path.home() / 'Pictures' / 'GABARITOS PARA CORREÇÃO')))
AMOSTRAS = {
    # Transcrição visual, independente da saída do detector.
    '1.jpg': ('ACDAEDAE', '6b081ca741fdc0b93b8c4f16'),
    '1INTEIRO.jpg': ('ABEDBDAE', '6b081ca741fdc0b93b8c4f50'),
    '2.jpg': ('ACDAEDAE', '6b081ca741fdc0b93b8c4f16'),
    '3.jpg': ('AECEABDB', '6b081ca741fdc0b93b8c4f50'),
    '4.jpg': ('ADCEADBC', '6b081ca741fdc0b93b8c4f42'),
}


@unittest.skipUnless(all((PASTA / nome).exists() for nome in AMOSTRAS), 'Amostras reais não disponíveis')
class AmostrasReaisTest(ClienteLeitorMixin, unittest.TestCase):
    def test_cinco_amostras_paginas_recortes_e_rotacoes(self):
        for nome, (letras, identificador) in AMOSTRAS.items():
            original = cv2.imdecode(np.frombuffer((PASTA/nome).read_bytes(), np.uint8), 1)
            _, recorte = preparar_imagem((PASTA/nome).read_bytes())
            h, w = original.shape[:2]
            matriz = cv2.getPerspectiveTransform(np.float32([[0,0],[w-1,0],[w-1,h-1],[0,h-1]]),
                                                 np.float32([[35,45],[w+15,20],[w-10,h+25],[20,h+45]]))
            perspectiva = cv2.warpPerspective(original, matriz, (w+80,h+80), borderValue=(255,255,255))
            for tipo, imagem in [('pagina', original), ('recorte', recorte),
                                 ('90', cv2.rotate(original, cv2.ROTATE_90_CLOCKWISE)),
                                 ('180', cv2.rotate(original, cv2.ROTATE_180)),
                                 ('270', cv2.rotate(original, cv2.ROTATE_90_COUNTERCLOCKWISE)),
                                 ('perspectiva', perspectiva)]:
                with self.subTest(arquivo=nome, tipo=tipo):
                    self.conferir(imagem, letras, identificador)


if __name__ == '__main__':
    unittest.main()
