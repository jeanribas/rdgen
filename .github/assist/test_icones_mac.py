"""Testes do icones_mac.py (precisa do Pillow). python -m unittest test_icones_mac"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(AQUI, "icones_mac.py")
FIXTURE = os.path.join(AQUI, "fixtures", "icon-app-256.png")
APPICON = "flutter/macos/Runner/Assets.xcassets/AppIcon.appiconset"


class IconesMacTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        os.mkdir(os.path.join(self.tmp, "res"))

    def usar(self, imagem=None):
        destino = os.path.join(self.tmp, "res", "icon.png")
        if imagem is None:
            shutil.copyfile(FIXTURE, destino)
        else:
            imagem.save(destino)

    def rodar(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], cwd=self.tmp, capture_output=True, text=True)

    def abrir(self, rel):
        with Image.open(os.path.join(self.tmp, rel)) as imagem:
            imagem.load()
            return imagem

    def gerar(self):
        self.usar()
        r = self.rodar("gerar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_tamanhos_e_modos(self):
        self.gerar()
        saidas = {"res/%dx%d.png" % (n, n): n for n in (32, 64, 128)}
        saidas.update({"%s/app_icon_%d.png" % (APPICON, n): n for n in (16, 32, 64, 128, 256, 512, 1024)})
        saidas.update({"res/mac-icon.png": 128, "res/mac-tray-dark-x2.png": 64, "res/mac-tray-light-x2.png": 64,
                       "flutter/assets/icon.png": 256, "rustdesk/data/flutter_assets/assets/icon.png": 256})
        for rel, lado in saidas.items():
            imagem = self.abrir(rel)
            self.assertEqual((imagem.size, imagem.mode), ((lado, lado), "RGBA"), rel)

    def test_barra_com_placa_transparente_e_desenho_opaco(self):
        self.gerar()
        for tema in ("dark", "light"):
            alfa = self.abrir("res/mac-tray-%s-x2.png" % tema).getchannel("A")
            opaco = sum(alfa.histogram()[128:]) / (64 * 64)
            self.assertTrue(0.08 <= opaco <= 0.65, opaco)
            # moldura de margem transparente (nada de placa)
            for x, y in ((0, 0), (63, 0), (0, 63), (63, 63), (32, 1), (1, 32), (62, 32)):
                self.assertEqual(alfa.getpixel((x, y)), 0, (x, y))
            # a perna direita do "A" (cinza) e o triangulo (laranja) sao opacos, e a placa entre eles nao
            caixa = alfa.getbbox()
            self.assertLessEqual(max(caixa[2] - caixa[0], caixa[3] - caixa[1]), 56)
            self.assertGreaterEqual(max(caixa[2] - caixa[0], caixa[3] - caixa[1]), 55)
            self.assertEqual(alfa.getpixel((caixa[2] - 4, caixa[3] - 4)), 255)
            self.assertEqual(alfa.getpixel((caixa[0] + 3, caixa[1] + 3)), 0)
            # recortado no desenho, nao na placa: o desenho e um pouco mais largo ou alto que a area util
            self.assertEqual(max(alfa.crop((0, 0, 64, 12)).getextrema()), 255)

    def reprova(self, imagem):
        self.usar(imagem)
        r = self.rodar("gerar")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("::error::icones_mac.py:", r.stdout)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "res")), ["icon.png"])

    def test_reprova_bloco_de_uma_cor(self):
        self.reprova(Image.new("RGBA", (256, 256), (90, 95, 102, 255)))

    def test_reprova_icone_vazio(self):
        self.reprova(Image.new("RGBA", (256, 256), (0, 0, 0, 0)))

    def test_reprova_desenho_que_vira_bloco(self):
        imagem = Image.new("RGBA", (256, 256), (255, 255, 255, 255))
        imagem.paste((0, 0, 0, 255), (0, 20, 256, 256))
        self.reprova(imagem)

    def test_pbm(self):
        self.usar()
        r = self.rodar("pbm", "res/icon.png", "temp.pbm")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.tmp, "temp.pbm"), "rb") as f:
            dados = f.read()
        cabecalho = b"P4\n256 256\n"
        self.assertTrue(dados.startswith(cabecalho), dados[:20])
        self.assertEqual(len(dados), len(cabecalho) + 32 * 256)
        # canto transparente vira branco (bit 0); perna do "A" vira preto (bit 1)
        bit = lambda x, y: (dados[len(cabecalho) + y * 32 + x // 8] >> (7 - x % 8)) & 1
        self.assertEqual((bit(2, 2), bit(185, 190)), (0, 1))

    def test_icone_inexistente(self):
        r = self.rodar("gerar")
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::icones_mac.py: nao abriu o icone res/icon.png", r.stdout)


if __name__ == "__main__":
    unittest.main()
