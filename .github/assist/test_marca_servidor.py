"""Passo de marca ou de servidor que falha tem de parar a compilacao. python -m unittest test_marca_servidor

Com RUSTDESK_FONTE, a conferencia final roda sobre o config.rs do 1.5.5, trocado pelo passo da propria receita."""
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
FONTE = os.environ.get("RUSTDESK_FONTE", "")
SERVIDOR = "set server, serverPort, key, and apiserver"
CONFERE = "Conferir o servidor, a chave e o nome do aplicativo"
# No Linux vale o job que publica; o drm esta desligado (if: false)
PASSOS = {
    "generator-windows.yml": [
        "change appname to custom", "fix registry if appname has a space", "change company name",
        "change url to custom", "change download link to custom", SERVIDOR, "ui.rs icon", "fix connection delay",
        "removeNewVersionNotif", "replace flutter icons", "icon stuff",
    ],
    "generator-linux.yml": [
        "change appname to custom", "change company name", SERVIDOR, "change url to custom",
        "change download link to custom", "fix connection delay", "removeNewVersionNotif",
    ],
    "generator-macos.yml": [
        "Update macOS Info.plist and settings", "change download link to custom", SERVIDOR, "ui.rs",
        "fix connection delay", "removeNewVersionNotif", "replace flutter icons",
    ],
}
# arquivo do nome do aplicativo, linha que a receita grava nele e passo que compila
NOME = {
    "generator-windows.yml": ("Cargo.toml", 'ProductName = "%s"', "- name: Build rustdesk\n"),
    "generator-linux.yml": ("Cargo.toml", 'ProductName = "%s"', "name: Build rustdesk\n"),
    "generator-macos.yml": ("flutter/macos/Runner/Configs/AppInfo.xcconfig", "PRODUCT_NAME = %s",
                            "- name: Build rustdesk\n"),
}
CONFIG = "libs/hbb_common/src/config.rs"


def ler(nome):
    with open(os.path.join(AQUI, "..", "workflows", nome), encoding="utf-8") as f:
        return f.read()


def passos(receita):
    achados = {}
    for passo in re.split(r"(?m)^(?=      - )", receita):
        nome = re.match(r"      - name: (.*)\n", passo)
        if nome:
            achados.setdefault(nome.group(1).strip(), []).append(passo)
    return achados


def roteiro(passo):
    return textwrap.dedent(passo.split("run: |\n", 1)[1].split("\n\n      #", 1)[0].split("\n      - ", 1)[0])


class Receitas(unittest.TestCase):
    def test_passo_de_marca_ou_servidor_nao_passa_calado(self):
        for receita, nomes in PASSOS.items():
            todos = passos(ler(receita).split("\n  build-rustdesk-linux-drm:\n")[0])
            for nome in nomes:
                with self.subTest(receita=receita, passo=nome):
                    self.assertEqual(len(todos.get(nome, [])), 1)
                    self.assertNotRegex(todos[nome][0], r"(?m)^ +continue[-_]on[-_]error:\s*true")

    def test_sem_o_passo_cleanzip(self):
        for receita in NOME.keys() | {"third-party-RustDeskTempTopMostWindow.yml"}:
            with self.subTest(receita=receita):
                self.assertNotIn("cleanzip", ler(receita))

    def test_conferencia_vem_antes_de_compilar_e_depois_de_aplicar(self):
        for receita, (_, _, compila) in NOME.items():
            with self.subTest(receita=receita):
                texto = ler(receita)
                if receita == "generator-linux.yml":
                    texto = texto.split("\n  build-rustdesk-linux-drm:\n")[0]
                em = texto.index("- name: %s\n" % CONFERE)
                self.assertLess(texto.index("- name: %s\n" % SERVIDOR), em)
                self.assertLess(texto.index("- name: Remendos da ASSIST (marca.py)"), em)
                self.assertLess(em, texto.index(compila, em))
                passo = passos(texto)[CONFERE][0]
                self.assertNotRegex(passo, r"(?m)^ +continue[-_]on[-_]error|^        if:")
                for linha in ("SERVIDOR: ${{ env.server }}", "CHAVE: ${{ env.key }}", "NOME: ${{ env.appname }}"):
                    self.assertIn("\n          %s\n" % linha, passo)


@unittest.skipUnless(FONTE, "defina RUSTDESK_FONTE")
class Conferencia(unittest.TestCase):
    CHAVE = "abc+def/ghi0123456789="
    AMBIENTE = {"SERVIDOR": "rd.exemplo.test", "CHAVE": CHAVE, "NOME": "assist-suporte"}

    def preparar(self, receita, pular=None):
        pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, pasta)
        os.makedirs(os.path.join(pasta, os.path.dirname(CONFIG)))
        with open(os.path.join(FONTE, CONFIG), encoding="utf-8") as f:
            config = f.read()
        if pular != "SERVIDOR":
            config = config.replace("rs-ny.rustdesk.com", self.AMBIENTE["SERVIDOR"])
        if pular != "CHAVE":
            config = config.replace("OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw=", self.CHAVE)
        with open(os.path.join(pasta, CONFIG), "w", encoding="utf-8") as f:
            f.write(config)
        arquivo, linha, _ = NOME[receita]
        os.makedirs(os.path.join(pasta, os.path.dirname(arquivo)), exist_ok=True)
        with open(os.path.join(pasta, arquivo), "w", encoding="utf-8") as f:
            f.write(linha % ("RustDesk" if pular == "NOME" else self.AMBIENTE["NOME"]) + "\n")
        return pasta

    def rodar(self, receita, pasta, **ambiente):
        script = roteiro(passos(ler(receita))[CONFERE][0])
        return subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=pasta, capture_output=True, text=True,
                              env=dict(os.environ, **dict(self.AMBIENTE, **ambiente)))

    def test_tudo_certo_passa_calado(self):
        for receita in NOME:
            with self.subTest(receita=receita):
                saida = self.rodar(receita, self.preparar(receita))
                self.assertEqual((saida.returncode, saida.stdout, saida.stderr), (0, "", ""))

    def test_para_dizendo_o_que_faltou_sem_imprimir_a_chave(self):
        faltas = {"SERVIDOR": "o endereco do servidor", "CHAVE": "a chave do servidor", "NOME": "o nome do aplicativo"}
        for receita in NOME:
            for qual, frase in faltas.items():
                for caso in ("no codigo", "vazio"):
                    with self.subTest(receita=receita, falta=qual, caso=caso):
                        if caso == "vazio":
                            saida = self.rodar(receita, self.preparar(receita), **{qual: ""})
                        else:
                            saida = self.rodar(receita, self.preparar(receita, pular=qual))
                        self.assertEqual(saida.returncode, 1, saida.stdout + saida.stderr)
                        self.assertEqual(saida.stdout, "::error::%s nao esta no codigo que vai compilar\n" % frase)
                        self.assertNotIn(self.CHAVE, saida.stdout + saida.stderr)


if __name__ == "__main__":
    unittest.main()
