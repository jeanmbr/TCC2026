"""Testa configurar_nginx.py e configurar_env.py sem tocar no sistema."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import configurar_nginx as cn
from configurar_env import completar

D = "cti.colegios.fve.edu.br"
ANTIGO = """
server {
    listen 80;
    server_name cti.colegios.fve.edu.br;
    return 301 https://$host$request_uri;
}
server {
    listen 443 ssl;
    server_name cti.colegios.fve.edu.br;
    # it's um comentario com } e location /corretor/ {
    location /faltas/ { proxy_pass http://127.0.0.1:3002; }
    location /corretor/api/ {
        proxy_pass http://127.0.0.1:3005/api/;
    }
    location /corretor/ {
        proxy_pass http://127.0.0.1:3004;
    }
    location /corretores/ { return 204; }
}
server { listen 443 ssl; server_name outro.com; location /corretor/ { return 200; } }
"""


class NginxTest(unittest.TestCase):
    def test_troca_blocos_antigos_e_preserva_o_resto(self):
        novo = cn.transformar(ANTIGO, D, True)
        self.assertEqual(novo.count(cn.INCLUDE), 1)
        self.assertNotIn("3004", novo)
        self.assertNotIn("3005", novo)
        for parte in ("/faltas/", "/corretores/", "return 301 https", "# it's um comentario",
                      "server_name outro.com; location /corretor/ { return 200; }"):
            self.assertIn(parte, novo)
        self.assertEqual(novo.count("{"), novo.count("}") + (ANTIGO.count("{") - ANTIGO.count("}")) )
        # o include fica dentro do bloco 443 do dominio
        abre, fecha, _ = [b for b in cn.blocos_server(novo, D) if b[2]][0]
        self.assertIn(cn.INCLUDE, novo[abre:fecha])

    def test_repetir_nao_muda(self):
        novo = cn.transformar(ANTIGO, D, True)
        self.assertEqual(cn.transformar(novo, D, True), novo)

    def test_config_do_repositorio_ja_esta_pronta(self):
        texto = (Path(__file__).parents[1] / "nginx_setup" / "config").read_text(encoding="utf-8")
        self.assertEqual(texto.count(cn.INCLUDE), 1)
        self.assertEqual(len(cn.blocos_server(texto, D)), 2)

    def executar(self, config, validacoes):
        pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (pasta / "conf.d").mkdir()
        (pasta / "nginx.conf").write_text("http { include conf.d/*.conf; }")
        site = pasta / "conf.d" / "site.conf"
        if config:
            site.write_text(config)
        origem = pasta / "origem.conf"
        origem.write_text("# snippet")
        with patch.multiple(cn, NGINX=pasta, SNIPPET=pasta / "snippets" / "corretor.conf", BACKUPS=pasta / "bkp",
                            NOVO_SITE=pasta / "conf.d" / "corretor.conf"), \
                patch.object(cn, "nginx_ok", side_effect=validacoes):
            try:
                cn.main(D, str(origem))
                saida = None
            except SystemExit as erro:
                saida = str(erro)
        return pasta, site, saida

    def test_servidor_novo(self):
        pasta, _, saida = self.executar("", [(True, ""), (True, "")])
        self.assertIsNone(saida)
        self.assertIn(cn.INCLUDE, (pasta / "conf.d" / "corretor.conf").read_text())

    def test_desfaz_quando_nginx_recusa(self):
        pasta, site, saida = self.executar(ANTIGO, [(True, ""), (False, "ruim")])
        self.assertIn("desfeita", saida)
        self.assertEqual(site.read_text(), ANTIGO)
        self.assertFalse((pasta / "snippets" / "corretor.conf").exists())

    def test_nao_mexe_se_ja_estava_quebrado(self):
        _, site, saida = self.executar(ANTIGO, [(False, "ruim")])
        self.assertIn("nada foi alterado", saida)
        self.assertEqual(site.read_text(), ANTIGO)


class EnvTest(unittest.TestCase):
    def test_completa_sem_apagar(self):
        texto = completar("URI_BD='mongodb://a'\nNOME_BD=x\nJWT_SECRET=meu\nOUTRO=1\n")
        for linha in ("URI_BD='mongodb://a'", "NOME_BD=x", "JWT_SECRET=meu", "OUTRO=1", "PORTA=3005", "TRUSTED_PROXY_HOPS=1"):
            self.assertIn(linha + "\n", texto)

    def test_gera_segredo_uma_vez(self):
        texto = completar("JWT_SECRET=\n", "mongodb+srv://u:p%40$x@h/?a=b&c=d", "banco")
        self.assertRegex(texto, r"(?m)^JWT_SECRET=\S{60,}$")
        self.assertIn("URI_BD='mongodb+srv://u:p%40$x@h/?a=b&c=d'", texto)
        self.assertEqual(completar(texto), texto)

    def test_recusa_apostrofo(self):
        with self.assertRaises(ValueError):
            completar("", "mongodb://'x", "b")


if __name__ == "__main__":
    unittest.main()
