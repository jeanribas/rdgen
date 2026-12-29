"""Cada compilacao Linux leva um numero de pacote que so cresce. python -m unittest test_pacote

Com RUSTDESK_FONTE, os comandos da receita rodam de verdade sobre o build.py, os .spec e o PKGBUILD do 1.5.5."""
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
FONTE = os.environ.get("RUSTDESK_FONTE", "")
NUMERO = "${{ github.run_number }}"
SPECS = ("res/rpm-flutter.spec", "res/rpm-flutter-suse.spec")


def job():
    with open(os.path.join(AQUI, "..", "workflows", "generator-linux.yml"), encoding="utf-8") as f:
        receita = f.read()
    return receita.split("\n  build-rustdesk-linux:\n", 1)[1].split("\n  build-rustdesk-linux-drm:\n", 1)[0]


def trecho(inicio, fim):
    texto = job()
    if inicio not in texto or fim not in texto:
        raise AssertionError("a receita nao tem o trecho que comeca em %r" % inicio.strip())
    bloco = inicio + texto.split(inicio, 1)[1].split(fim, 1)[0]
    return textwrap.dedent(bloco)


def troca():
    return trecho('            NPACOTE="', "            NODRM=")


def conferencia():
    return trecho("            for p in /workspace/output/*.deb", "            # ASSIST: nenhum pacote x86_64")


PACOTES_COM_SCRIPT = SPECS + ("res/pacman_install",)


def protecao():
    passo = job().split("- name: Instalacao sem o desktop-file-utils", 1)[-1].split("run: |\n", 1)[-1].split("\n\n", 1)[0]
    return textwrap.dedent(passo)


class Receita(unittest.TestCase):
    def test_instalacao_sem_desktop_file_utils_protegida_antes_de_empacotar(self):
        texto = job()
        nome = "- name: Instalacao sem o desktop-file-utils"
        self.assertIn(nome, texto)
        passo = texto.split(nome, 1)[1].split("- name: ", 1)[0]
        self.assertNotIn("continue-on-error", passo)
        self.assertNotIn("\n        if:", passo)
        self.assertLess(texto.index(nome), texto.index("rpmbuild ./res/rpm-flutter.spec"))
        self.assertLess(texto.index(nome), texto.index("- name: Build archlinux package"))

    def test_numero_entra_antes_de_empacotar(self):
        texto = job()
        self.assertIn('NPACOTE="%s"' % NUMERO, texto)
        troca_em = texto.index('NPACOTE="')
        self.assertLess(troca_em, texto.index("python3 ./build.py --flutter --skip-cargo"))
        self.assertLess(troca_em, texto.index("rpmbuild ./res/rpm-flutter.spec"))

    def test_confere_nas_duas_arquiteturas(self):
        texto = job()
        confere = texto.index("rpm -qp --qf '%{VERSION}-%{RELEASE}'")
        self.assertIn('dpkg-deb -f "$p" Version', texto)
        self.assertGreater(confere, texto.index("rpmbuild ./res/rpm-flutter-suse.spec"))
        self.assertLess(confere, texto.index('if [ "${{ matrix.job.arch }}" = "x86_64" ]; then\n              for p in'))

    def test_arch_compilado_tem_de_sair(self):
        texto = job()
        compila = texto.split("- name: Build archlinux package", 1)[1].split("- name: ", 1)[0]
        self.assertIn("\n        id: pacote_arch\n", compila)
        renomeia = texto.split("- name: Rename archlinux package", 1)[1].split("- name: ", 1)[0]
        self.assertIn("\n        if: steps.pacote_arch.outcome == 'success'\n", renomeia)
        self.assertNotIn("continue-on-error", renomeia)
        self.assertIn('test -s "$destino" || { echo "::error::', renomeia)

    def test_arch(self):
        texto = job()
        self.assertIn("rustdesk-${{ env.VERSION }}-%s-x86_64.pkg.tar.zst" % NUMERO, texto)
        passo = texto.split("- name: Numero do pacote do Arch", 1)[-1].split("- name: ", 1)[0]
        self.assertIn('pkgrel=%s' % NUMERO, passo)
        self.assertIn("exit 1", passo)
        self.assertNotIn("continue-on-error: true", passo)
        self.assertIn("\n        if: matrix.job.arch == 'x86_64' && env.UPLOAD_ARTIFACT == 'true' "
                      "&& env.VERSION != 'master'\n", passo)
        self.assertLess(texto.index("- name: Numero do pacote do Arch"), texto.index("- name: Build archlinux package"))


@unittest.skipUnless(FONTE, "defina RUSTDESK_FONTE")
class NaFonte(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta)
        os.mkdir(os.path.join(self.pasta, "res"))
        for arquivo in ("build.py", "res/PKGBUILD") + PACOTES_COM_SCRIPT:
            shutil.copy(os.path.join(FONTE, arquivo), os.path.join(self.pasta, arquivo))

    def rodar(self, script):
        # o sed do macOS nao aceita -i sem sufixo; a receita roda com o GNU
        sed = 'sed() { if [ "$1" = -i ]; then shift; command sed -i.bak "$@"; else command sed "$@"; fi; }\n'
        if subprocess.run(["sed", "--version"], capture_output=True).returncode == 0:
            sed = ""
        script = sed + script.replace(NUMERO, "41")
        return subprocess.run(["bash", "-c", script], cwd=self.pasta, capture_output=True, text=True)

    def ler(self, arquivo):
        with open(os.path.join(self.pasta, arquivo), encoding="utf-8") as f:
            return f.read()

    def test_troca_pega_no_1_5_5(self):
        saida = self.rodar(troca())
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        self.assertIn("\nVersion: %s-41\n", self.ler("build.py"))
        for spec in SPECS:
            self.assertRegex(self.ler(spec), r"(?m)^Release:\s+41$")
            self.assertRegex(self.ler(spec), r"(?m)^Version:\s+1\.5\.5$")

    def test_para_se_a_troca_nao_pegar(self):
        for arquivo, de in (("build.py", "Version: %s\n"),) + tuple((s, "Release:") for s in SPECS):
            with self.subTest(arquivo=arquivo):
                self.setUp()
                texto = self.ler(arquivo).replace(de, "Outra: " + de)
                with open(os.path.join(self.pasta, arquivo), "w", encoding="utf-8") as f:
                    f.write(texto)
                saida = self.rodar(troca())
                self.assertEqual(saida.returncode, 1, saida.stdout)
                self.assertIn("::error::", saida.stdout)

    def test_arch_pega_no_pkgbuild(self):
        passo = job().split("- name: Numero do pacote do Arch", 1)[-1].split("run: |\n", 1)[-1].split("\n\n", 1)[0]
        saida = self.rodar(textwrap.dedent(passo))
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        self.assertRegex(self.ler("res/PKGBUILD"), r"(?m)^pkgrel=41$")

    def test_update_desktop_database_nao_derruba_a_instalacao(self):
        antes = {a: self.ler(a) for a in PACOTES_COM_SCRIPT}
        saida = self.rodar(protecao())
        self.assertEqual(saida.returncode, 0, saida.stdout + saida.stderr)
        for arquivo, linhas in zip(PACOTES_COM_SCRIPT, (2, 2, 3)):
            depois = self.ler(arquivo)
            self.assertEqual(len(re.findall(r"(?m)^\s*update-desktop-database 2>/dev/null \|\| true$", depois)), linhas, arquivo)
            # nada alem dessas linhas muda
            self.assertEqual(depois.replace(" 2>/dev/null || true\n", "\n"), antes[arquivo], arquivo)

    def test_para_se_a_protecao_nao_pegar(self):
        for arquivo in PACOTES_COM_SCRIPT:
            with self.subTest(arquivo=arquivo):
                self.setUp()
                texto = self.ler(arquivo).replace("update-desktop-database", "update-desktop-database -q")
                with open(os.path.join(self.pasta, arquivo), "w", encoding="utf-8") as f:
                    f.write(texto)
                saida = self.rodar(protecao())
                self.assertEqual(saida.returncode, 1, saida.stdout)
                self.assertIn("::error::", saida.stdout)

    def test_conferencia_reprova_o_numero_velho(self):
        saidas = os.path.join(self.pasta, "output")
        os.mkdir(saidas)
        for nome in ("a.deb", "a.rpm"):
            open(os.path.join(saidas, nome), "w").close()
        certa = "1.5.5-41"
        casos = [(certa, certa, 0)]
        for velha in ("1.5.5", "1.5.5-0", "1.5.5-410"):
            casos += [(velha, certa, 1), (certa, velha, 1)]
        for do_deb, do_rpm, codigo in casos:
            with self.subTest(deb=do_deb, rpm=do_rpm):
                falsos = "dpkg-deb() { echo %s; }\nrpm() { echo %s; }\nNPACOTE=41\n" % (do_deb, do_rpm)
                saida = self.rodar(falsos + conferencia().replace("/workspace/output", "output"))
                self.assertEqual(saida.returncode, codigo, saida.stdout + saida.stderr)


if __name__ == "__main__":
    unittest.main()
