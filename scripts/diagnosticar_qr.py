"""Compara imagens originais e controles pela API local, sem gravar notas.

Execute com backend/.venv-leitor/Scripts/python.exe scripts/diagnosticar_qr.py PASTA.
Os recortes sao controles de diagnostico, nao uma implementacao de deteccao.
"""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "sistema-correcao"))
from data_extractor import ler_qrcode
from image_processor import encontrar_gabarito


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path)
    args = parser.parse_args()
    session = requests.Session()
    session.trust_env = False
    results = []
    for path in sorted(args.pasta.glob("*.jpg")):
        original = path.read_bytes()
        image = cv2.imdecode(np.frombuffer(original, np.uint8), cv2.IMREAD_COLOR)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 190, 255, cv2.THRESH_BINARY_INV)
        contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        # Controle especifico das amostras: o maior contorno e o cartao.
        contour = max(contours, key=cv2.contourArea)
        x, y, width, height = cv2.boundingRect(contour)
        crop = image[max(0, y-4):y+height+4, max(0, x-4):x+width+4]
        enlarged = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
        row = {
            "arquivo": path.name,
            "dimensoes": [image.shape[1], image.shape[0]],
            "area_cartao_percentual": round(100 * cv2.contourArea(contour) / gray.size, 2),
            "cartao_detectado_pipeline_atual": encontrar_gabarito(image) is not None,
            "qr_original_sem_normalizacao": ler_qrcode(image),
            "qr_original_ampliado_2x": ler_qrcode(cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)),
        }
        for label, data in [
            ("original", original),
            ("cartao_recortado", cv2.imencode(".png", crop)[1].tobytes()),
            ("cartao_ampliado_2x", cv2.imencode(".png", enlarged)[1].tobytes()),
        ]:
            response = session.post("http://127.0.0.1:5000/processar",
                                    files={"imagem": (path.name, data)}, timeout=30)
            response.raise_for_status()
            row[label] = {"http": response.status_code, **response.json()}
        results.append(row)
        print(json.dumps(row, ensure_ascii=True), flush=True)
    output = ROOT / "logs" / "diagnostico-qr.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
