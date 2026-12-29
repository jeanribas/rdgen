"""As imagens da marca vem do nosso servidor uma vez so, no primeiro job. python -m unittest test_imagens"""
import importlib.util
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
RECEITAS = os.path.join(AQUI, "..", "workflows")
IMAGENS = ("icon.png", "logo.png", "logo_dark.png")
JOBS = {
    "generator-windows.yml": {"build-for-windows-flutter"},
    "generator-linux.yml": {"build-rustdesk-linux", "build-rustdesk-linux-drm", "build-appimage"},
    "generator-macos.yml": {"build-for-macos"},
}
UUID = "0f8fad5b-d9cb-469f-a165-70867728950e"
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 32

TRAZER = """      - name: Trazer as imagens da marca
        uses: actions/download-artifact@v4
        with:
          name: imagens-da-marca
          path: ${{ runner.temp }}/imagens-da-marca"""
CONFERIR = """      - name: Conferir as imagens da marca
        shell: bash
        run: |
          for img in icon.png logo.png logo_dark.png; do
            test -s "$RUNNER_TEMP/imagens-da-marca/$img" || { echo "::error::falta a imagem da marca $img"; exit 1; }
          done"""
PUBLICAR = """      - name: Publicar as imagens da marca
        if: ${{ inputs.imagens }}
        uses: actions/upload-artifact@v4
        with:
          name: imagens-da-marca
          path: |
            imagens-da-marca/icon.png
            imagens-da-marca/logo.png
            imagens-da-marca/logo_dark.png
          if-no-files-found: error
          retention-days: 1"""

ICONE_LINUX = 'cp "$RUNNER_TEMP/imagens-da-marca/icon.png" ./res/icon.png || exit 1'
BUILD_LINUX = [
    ICONE_LINUX,
    # dentro do conteiner a pasta chega por volume, nao por RUNNER_TEMP
    '--volume "${{ runner.temp }}/imagens-da-marca:/imagens-da-marca:ro"',
    "cp /imagens-da-marca/logo.png ./flutter/assets/logo.png",
    "cp /imagens-da-marca/logo_dark.png ./flutter/assets/logo_dark.png",
]
COPIAS = {
    "build-for-windows-flutter": [
        'Copy-Item "$env:RUNNER_TEMP/imagens-da-marca/icon.png" ./res/iconx.png',
        'Copy-Item "$env:RUNNER_TEMP/imagens-da-marca/logo.png" ./rustdesk/data/flutter_assets/assets/logo.png',
        'Copy-Item "$env:RUNNER_TEMP/imagens-da-marca/logo_dark.png" '
        "./rustdesk/data/flutter_assets/assets/logo_dark.png",
    ],
    "build-rustdesk-linux": BUILD_LINUX,
    "build-rustdesk-linux-drm": BUILD_LINUX,
    "build-appimage": [ICONE_LINUX],
    "build-for-macos": [
        'cp "$RUNNER_TEMP/imagens-da-marca/icon.png" ./res/icon.png',
        'cp "$RUNNER_TEMP/imagens-da-marca/logo.png" "$ASSETS_DIR/logo.png"',
        'cp "$RUNNER_TEMP/imagens-da-marca/logo_dark.png" "$ASSETS_DIR/logo_dark.png"',
    ],
}


def needs(job):
    achado = re.search(r"(?m)^    needs:[ \t]*(\[[^\]]*\]|[\w-]+|(?:\n      - [\w-]+)+)", job)
    if not achado:
        return set()
    return set(re.findall(r"[\w-]*\w", achado.group(1).replace("\n      - ", " ")))


def ler(nome):
    with open(os.path.join(RECEITAS, nome), encoding="utf-8") as f:
        return f.read()


def jobs(receita):
    corpo = receita.split("\njobs:\n", 1)[1]
    partes = re.split(r"(?m)^(?=  [A-Za-z][\w-]*:\s*$)", corpo)
    return {p.strip().split(":")[0]: p for p in partes if p.strip()}


def passos(job):
    return re.split(r"(?m)^(?=      - )", job)[1:]


class Receitas(unittest.TestCase):
    def test_nada_baixa_imagem_no_meio_da_compilacao(self):
        for nome in JOBS:
            for proibido in ("get_png", "curl -k", "--insecure", "--no-check-certificate"):
                with self.subTest(receita=nome, proibido=proibido):
                    self.assertNotIn(proibido, ler(nome))

    def test_passo_de_imagem_nao_passa_calado(self):
        for nome in JOBS:
            for passo in passos("".join(jobs(ler(nome)).values())):
                if not re.search(r"imagens-da-marca|get_png|name: (magick stuff|logo stuff|logo handling)\n", passo):
                    continue
                with self.subTest(receita=nome, passo=passo.strip().split("\n")[0]):
                    self.assertNotRegex(passo, r"continue[-_]on[-_]error:\s*true")

    def test_job_traz_as_imagens_antes_do_checkout_e_guarda_fora_da_pasta(self):
        for nome, esperados in JOBS.items():
            todos = jobs(ler(nome))
            usam = {j for j, t in todos.items() if j != "cleanup" and re.search(r"imagens-da-marca/|get_png", t)}
            self.assertEqual(usam, esperados, nome)
            for job in esperados:
                with self.subTest(receita=nome, job=job):
                    lista = passos(todos[job])
                    checkout = next(i for i, p in enumerate(lista) if "repository: rustdesk/rustdesk" in p)
                    i = next(i for i, p in enumerate(lista) if "name: Trazer as imagens da marca\n" in p)
                    self.assertLess(i + 1, checkout)
                    # o passo inteiro: nem condicao a mais, nem "|| true", nem outra pasta
                    self.assertEqual(lista[i].rstrip(), TRAZER)
                    self.assertEqual(lista[i + 1].rstrip(), CONFERIR)

    def test_cada_copia_tem_a_origem_e_o_destino_certos(self):
        for nome, esperados in JOBS.items():
            todos = jobs(ler(nome))
            for job in esperados:
                with self.subTest(receita=nome, job=job):
                    linhas = []
                    for passo in passos(todos[job]):
                        if re.search(r"name: (Trazer|Conferir) as imagens da marca\n", passo):
                            continue
                        do_passo = [l.strip() for l in passo.split("\n") if "imagens-da-marca" in l]
                        if do_passo:
                            self.assertNotRegex(passo, r"(?m)^        if:.*\bfalse \}*$")
                        linhas += do_passo
                    self.assertEqual(linhas, COPIAS[job])

    def test_job_que_usa_as_imagens_espera_o_primeiro(self):
        for nome, esperados in JOBS.items():
            todos = jobs(ler(nome))
            for job in esperados:
                with self.subTest(receita=nome, job=job):
                    # o appimage chega ao setup pelo build principal
                    direto = "build-rustdesk-linux" if job == "build-appimage" else "setup"
                    self.assertIn(direto, needs(todos[job]))

    def test_primeiro_job_recebe_a_entrada_e_publica_as_tres(self):
        busca = ler("fetch-encrypted-secrets.yml")
        self.assertIn("      imagens:\n        required: false\n        type: boolean\n        default: false\n\njobs:",
                      busca)
        lista = passos(jobs(busca)["download-zip"])
        self.assertIn("\n        env:\n", lista[0])
        for linha in ("ZIP_URL_JSON: ${{ inputs.zip_url_json }}", "BAIXAR_IMAGENS: ${{ inputs.imagens }}"):
            self.assertIn("\n          %s\n" % linha, lista[0])
        publica = next(p for p in lista if "name: Publicar as imagens da marca\n" in p)
        self.assertEqual(publica.rstrip(), PUBLICAR)

    def test_limpeza_espera_os_jobs_e_apaga_os_dois(self):
        for nome, esperados in JOBS.items():
            with self.subTest(receita=nome):
                todos = jobs(ler(nome))
                self.assertIn("      imagens: true\n", todos["setup"])
                espera = needs(todos["cleanup"])
                for job in list(espera):
                    espera |= needs(todos[job])
                # o drm esta desligado (if: false) e a limpeza nao espera por ele
                self.assertLessEqual(esperados - {"build-rustdesk-linux-drm"}, espera)
                self.assertIn("\n    if: always()\n", todos["cleanup"])
                self.assertIn("          name: |\n            encrypted-secrets-zip\n            imagens-da-marca",
                              todos["cleanup"])

    def test_receitas_que_nao_usamos_nao_pedem_imagens(self):
        for nome in ("generator-android.yml", "generator-windows-x86.yml"):
            self.assertNotIn("imagens: true", ler(nome), nome)


def trecho_python():
    bloco = ler("fetch-encrypted-secrets.yml").split("command: |\n", 1)[1].split("\n      - name:", 1)[0]
    return textwrap.dedent(bloco)


class Servidor(BaseHTTPRequestHandler):
    png = {}
    pedidos = []
    desvio = None

    def do_GET(self):
        url = urlparse(self.path)
        consulta = parse_qs(url.query)
        Servidor.pedidos.append(url.path)
        if self.desvio:
            self.send_response(302)
            self.send_header("Location", self.desvio + self.path)
            self.end_headers()
            return
        if url.path == "/get_zip":
            codigo, corpo = 200, b"zip"
        else:
            codigo, corpo = self.png.get(consulta["filename"][0], (200, PNG))
            if consulta.get("uuid") != [UUID]:
                codigo, corpo = 404, b""
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        pass


class SemTls(Servidor):
    desvio = None


@unittest.skipUnless(shutil.which("openssl") and importlib.util.find_spec("requests"), "precisa de openssl e requests")
class PrimeiroJob(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.mkdtemp()
        cls.cert = os.path.join(cls.pasta, "cert.pem")
        chave = os.path.join(cls.pasta, "chave.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-keyout", chave,
                        "-out", cls.cert, "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"],
                       check=True, capture_output=True)
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(cls.cert, chave)
        cls.servidor.socket = contexto.wrap_socket(cls.servidor.socket, server_side=True)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.url = "https://127.0.0.1:%d" % cls.servidor.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        shutil.rmtree(cls.pasta)

    def rodar(self, png=None, imagens=True, confia=True, **entrada):
        Servidor.png = png or {}
        Servidor.pedidos = []
        base = {"url": self.url, "file": "secrets_x.zip", "uuid": UUID}
        base.update(entrada)
        base = {k: v for k, v in base.items() if v is not None}
        trabalho = tempfile.mkdtemp(dir=self.pasta)
        ambiente = dict(os.environ, ZIP_URL_JSON=json.dumps(base), BAIXAR_IMAGENS="true" if imagens else "false",
                        NO_PROXY="*", no_proxy="*")
        ambiente.pop("REQUESTS_CA_BUNDLE", None)
        ambiente.pop("CURL_CA_BUNDLE", None)
        if confia:
            ambiente["REQUESTS_CA_BUNDLE"] = self.cert
        # sem esperar entre as tentativas
        codigo = "import time\ntime.sleep = lambda s: None\n" + trecho_python()
        saida = subprocess.run([sys.executable, "-c", codigo], cwd=trabalho, env=ambiente,
                               capture_output=True, text=True, timeout=60)
        return saida, trabalho

    def test_certo(self):
        saida, trabalho = self.rodar()
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        for imagem in IMAGENS:
            with open(os.path.join(trabalho, "imagens-da-marca", imagem), "rb") as f:
                self.assertEqual(f.read(), PNG)
            self.assertRegex(saida.stdout, r"(?m)^%s: sha256 [0-9a-f]{64}$" % re.escape(imagem))
        self.assertTrue(os.path.exists(os.path.join(trabalho, "secrets.zip")))

    def falhou(self, saida, *trechos):
        self.assertNotEqual(saida.returncode, 0, saida.stdout)
        erro = [linha for linha in saida.stdout.splitlines() if linha.startswith("::error::")]
        self.assertEqual(len(erro), 1, saida.stdout + saida.stderr)
        for trecho in trechos:
            self.assertIn(trecho, erro[0])

    def test_png_invalido(self):
        for corpo in (b"<html>oi</html>", b""):
            saida, _ = self.rodar(png={"logo.png": (200, corpo)})
            self.falhou(saida, "logo.png", "não é um PNG")

    def test_404_tenta_cinco_vezes_e_diz_qual(self):
        saida, _ = self.rodar(png={"logo_dark.png": (404, b"")})
        self.falhou(saida, "logo_dark.png", "HTTP 404")
        self.assertEqual(Servidor.pedidos.count("/get_png"), 2 + 5)

    def test_sem_uuid_ou_uuid_torto(self):
        for uuid in (None, "", "../../etc", UUID + "&x=1"):
            saida, _ = self.rodar(uuid=uuid)
            self.falhou(saida, "uuid")
            self.assertEqual(Servidor.pedidos, [])

    def test_http_recusado(self):
        saida, _ = self.rodar(url=self.url.replace("https://", "http://"))
        self.falhou(saida, "https")
        self.assertEqual(Servidor.pedidos, [])

    def test_redirecionamento_para_http_recusado(self):
        aberto = ThreadingHTTPServer(("127.0.0.1", 0), SemTls)
        threading.Thread(target=aberto.serve_forever, daemon=True).start()
        self.addCleanup(aberto.server_close)
        self.addCleanup(aberto.shutdown)
        self.addCleanup(setattr, Servidor, "desvio", None)
        Servidor.desvio = "http://127.0.0.1:%d" % aberto.server_address[1]
        saida, trabalho = self.rodar()
        self.falhou(saida, "secrets.zip", "redirecionado")
        self.assertFalse(os.path.exists(os.path.join(trabalho, "secrets.zip")))

    def test_endereco_com_quebra_de_linha_nao_vira_comando_no_registro(self):
        for url in (self.url + "\n::warning::injetado", self.url + "/x\n::warning::injetado",
                    "https://a\n::warning::injetado", self.url + "\n", "https://::warning::injetado"):
            with self.subTest(url=url):
                saida, _ = self.rodar(url=url)
                self.falhou(saida, "https")
                self.assertNotIn("injetado", saida.stdout + saida.stderr)
                self.assertEqual(Servidor.pedidos, [])

    def test_certificado_desconhecido_recusado(self):
        saida, _ = self.rodar(confia=False)
        self.falhou(saida, "secrets.zip", "SSLError")

    def test_receita_sem_imagens_segue_sem_uuid(self):
        saida, trabalho = self.rodar(imagens=False, uuid=None)
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        self.assertEqual(Servidor.pedidos, ["/get_zip"])
        self.assertFalse(os.path.exists(os.path.join(trabalho, "imagens-da-marca")))

    def test_entrada_nao_vira_codigo(self):
        saida, trabalho = self.rodar(file="');open('invadido','w')#", imagens=False)
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        self.assertFalse(os.path.exists(os.path.join(trabalho, "invadido")))


if __name__ == "__main__":
    unittest.main()
