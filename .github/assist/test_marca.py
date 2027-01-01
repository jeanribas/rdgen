"""Testes do marca.py. RUSTDESK_FONTE=<codigo 1.5.5> python -m unittest test_marca"""
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(AQUI, "marca.py")
sys.path.insert(0, AQUI)
import marca  # noqa: E402

FONTE = os.environ.get("RUSTDESK_FONTE", "")
# chave do aviso de aceite = a frase em ingles (convencao do RustDesk); a antiga so serve para o teste negativo
CHAVE_AVISO_ACEITE = "After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer."
CHAVE_ANTIGA = "assist-elevate-after-accept-tip"

# azuis e rosas que nao podem sobrar em flutter/lib/desktop, flutter/lib/common e common.dart
PROIBIDOS = re.compile(
    r"Colors\.(blue|lightBlue|indigo|cyan|pink)"
    r"|0x[0-9a-fA-F]{2}(0071FF|2C8CFF|2F65BA|0C6AF6|0583EA|0697EA|00B6F0|00BFE1|AD448E)"
    r"|fromARGB\(\s*\d+,\s*(226,\s*66,\s*188|244,\s*114,\s*124|198,\s*86,\s*157|247,\s*205,\s*232"
    r"|162,\s*203,\s*241|30,\s*65,\s*98)\)"
    r"|lightTheme\.primaryColor|Theme\.of\(context\)\.primaryColor",
    re.IGNORECASE,
)
# excecao: nomes de cor que o usuario escolhe para etiquetas do catalogo (str2color2)
EXCECOES = {'"blue": Colors.blue,', '"cyan": Colors.cyan,', '"indigo": Colors.indigo,',
            '"pink": Colors.pink[200]!,',
            # excecao pedida pelo dono (27/12): o cartao Instalar/Permissoes fica com o degrade original
            'Color.fromARGB(255, 226, 66, 188),', 'Color.fromARGB(255, 244, 114, 124),'}


@unittest.skipUnless(FONTE, "defina RUSTDESK_FONTE com o codigo do RustDesk 1.5.5")
class MarcaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        for pasta in ("src", "flutter/lib"):
            shutil.copytree(os.path.join(FONTE, pasta), os.path.join(self.tmp, pasta))

    def rodar(self):
        return subprocess.run([sys.executable, SCRIPT, "--raiz", self.tmp], capture_output=True, text=True)

    def ler(self, rel):
        with open(os.path.join(self.tmp, rel), encoding="utf-8", newline="") as f:
            return f.read()

    def gravar(self, rel, texto):
        with open(os.path.join(self.tmp, rel), "w", encoding="utf-8", newline="") as f:
            f.write(texto)

    def foto(self):
        return {rel: self.ler(rel) for rel in marca.plano()}

    def aplicado(self):
        r = self.rodar()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_aplica_e_segunda_vez_nao_muda(self):
        antes = self.foto()
        self.aplicado()
        depois = self.foto()
        self.assertTrue(all(antes[k] != depois[k] for k in antes))
        self.aplicado()
        self.assertEqual(depois, self.foto())

    def test_crlf_preservado(self):
        rel = "src/core_main.rs"
        self.gravar(rel, self.ler(rel).replace("\r\n", "\n").replace("\n", "\r\n"))
        self.aplicado()
        texto = self.ler(rel)
        self.assertEqual(texto.count("\n"), texto.count("\r\n"))

    def sem_ancora(self, rel, ancora):
        texto = self.ler(rel)
        self.assertIn(ancora, texto)
        self.gravar(rel, texto.replace(ancora, "// removida"))
        antes = self.foto()
        r = self.rodar()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::marca.py: " + rel, r.stdout)
        self.assertEqual(antes, self.foto())

    def test_ancora_removida_nao_grava_nada(self):
        self.sem_ancora("flutter/lib/desktop/widgets/update_progress.dart",
                        "AlwaysStoppedAnimation<Color>(Colors.blue),")

    def test_ancora_do_token_removida(self):
        self.sem_ancora("src/ui_session_interface.rs",
                        '    let token = LocalConfig::get_option("access_token");\n')

    def test_contagem_diferente_falha(self):
        rel = "flutter/lib/desktop/widgets/update_progress.dart"
        self.gravar(rel, self.ler(rel) + "\n// AlwaysStoppedAnimation<Color>(Colors.blue),\n")
        antes = self.foto()
        self.assertEqual(self.rodar().returncode, 1)
        self.assertEqual(antes, self.foto())

    def test_token_do_login(self):
        self.aplicado()
        texto = self.ler("src/ui_session_interface.rs")
        self.assertIn("    let token = String::new(); // ASSIST:", texto)
        self.assertNotIn('let token = LocalConfig::get_option("access_token");', texto)
        self.assertEqual(texto.count('if LocalConfig::get_option("access_token").is_empty() {'), 1)

    def test_sem_azul_nem_rosa(self):
        self.aplicado()
        lib = os.path.join(self.tmp, "flutter", "lib")
        arquivos = [os.path.join(lib, "common.dart")]
        for pasta in ("desktop", "common", "models"):
            for raiz, _, nomes in os.walk(os.path.join(lib, pasta)):
                arquivos += [os.path.join(raiz, n) for n in nomes if n.endswith(".dart")]
        sobras = []
        for caminho in arquivos:
            with open(caminho, encoding="utf-8") as f:
                for n, linha in enumerate(f, 1):
                    if PROIBIDOS.search(linha) and linha.strip() not in EXCECOES:
                        sobras.append("%s:%d %s" % (os.path.relpath(caminho, lib), n, linha.strip()))
        self.assertEqual(sobras, [])

    def test_cartao_instalar_mantem_o_degrade(self):
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/desktop_home_page.dart").replace("\r\n", "\n")
        self.assertRegex(texto, r"gradient: LinearGradient\(\s*begin: Alignment\.centerLeft,\s*end: Alignment\.centerRight,"
                                r"\s*colors: \[\s*Color\.fromARGB\(255, 226, 66, 188\),"
                                r"\s*Color\.fromARGB\(255, 244, 114, 124\),")

    def test_atualizacao_desligada(self):
        self.aplicado()
        texto = self.ler("src/common.rs")
        corpo = texto.split("pub async fn do_check_software_update() -> hbb_common::ResultType<()> {\n")[1]
        self.assertTrue(corpo.startswith("    return Ok(()); // ASSIST:"))
        for nome in ("get_app_name", "is_rustdesk", "secure_tcp"):
            self.assertRegex(texto, r"fn %s\b" % nome)

    def test_permissoes_da_janela_de_aceite(self):
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        m = re.search(r"color: enabled\s*\? \(canModify \? ([\w.\[\]]+) : [^\n]*\)\s*: ([\w.\[\]]+),", texto)
        self.assertIsNotNone(m)
        ligado, desligado = m.groups()
        self.assertEqual((ligado, desligado), ("MyTheme.accent", "Colors.grey[700]"))
        self.assertIn("accent = Color(0xFFE04E00);", self.ler("flutter/lib/common.dart"))

    def test_barra_da_sessao(self):
        self.aplicado()
        barra = self.ler("flutter/lib/desktop/widgets/remote_toolbar.dart")
        cor = dict(re.findall(r"static (?:const )?Color (\w+) = ([^;]+);", barra))
        self.assertEqual(cor["blueColor"], "MyTheme.accent")
        self.assertEqual(cor["hoverBlueColor"], "Color(0xFFC24100)")
        self.assertEqual(cor["redColor"], "Color(0xFFB42318)")
        self.assertEqual(cor["hoverRedColor"], "Color(0xFF8F1C13)")
        self.assertNotEqual(cor["blueColor"], cor["inactiveColor"])
        self.assertNotIn(cor["redColor"], (cor["blueColor"], "Color(0xFFE04E00)"))
        self.assertNotRegex(barra, r"\bactiveColor\b")
        self.assertIn("foregroundColor: const WidgetStatePropertyAll(MyTheme.accent),", barra)
        self.assertNotIn("MyTheme.color(context).drag_indicator", barra)
        self.assertRegex(barra, r"state\.pin \? _ToolbarTheme\.blueColor : _ToolbarTheme\.inactiveColor")
        for pagina in ("remote_tab_page", "view_camera_tab_page"):
            self.assertIn("blueColor = MyTheme.accent;", self.ler("flutter/lib/desktop/pages/%s.dart" % pagina))
        self.assertIn("button = Color(0xFF5A5F66);", self.ler("flutter/lib/common.dart"))

    def test_titulo_das_configuracoes(self):
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/desktop_setting_page.dart").replace("\r\n", "\n")
        titulo = texto.split("Widget _header(BuildContext context) {")[1].split("return ")[0]
        self.assertNotRegex(titulo, r"accent|destaque")
        self.assertIn("color: Theme.of(context).textTheme.titleLarge?.color,", titulo)
        self.assertIn("fontWeight: FontWeight.bold,", titulo)

    def test_sem_api_no_app_que_so_recebe(self):
        self.aplicado()
        texto = self.ler("src/common.rs")
        corpo = texto.split("pub fn get_api_server(api: String, custom: String) -> String {\n")[1]
        linhas = [l.strip() for l in corpo.splitlines() if not l.strip().startswith("//")]
        self.assertEqual(linhas[:2], ["if config::is_incoming_only() {", 'return "".to_owned();'])

    def test_copia_baixada_abre_o_instalado(self):
        self.aplicado()
        bloco = self.ler("src/core_main.rs").split("// ASSIST: quem ja tem")[1].split("if !crate::platform::is_installed()")[0]
        for trecho in ("env_remove(crate::common::PORTABLE_APPNAME_RUNTIME_ENV_KEY)",
                       '.env("ASSIST_ABRIU_INSTALADO", "1")',
                       "AllowSetForegroundWindow(child.id() as u32)"):
            self.assertIn(trecho, bloco)

    def bloco_instalado(self):
        self.aplicado()
        return self.ler("src/core_main.rs").split("// ASSIST: quem ja tem")[1].split("if !crate::platform::is_installed()")[0]

    def test_msi_so_no_app_que_recebe_acesso(self):
        bloco = self.bloco_instalado()
        self.assertEqual(bloco.count("is_msi_installed"), 1)
        self.assertRegex(bloco, r"\(!crate::ui_interface::is_installed_lower_version\(\)\s*"
                                r"\|\| \(config::is_incoming_only\(\)\s*&& crate::platform::is_msi_installed\(\)\.unwrap_or\(false\)\)\)")

    def test_guarda_lida_uma_vez_e_apagada(self):
        bloco = self.bloco_instalado()
        self.assertEqual(bloco.count('var_os("ASSIST_ABRIU_INSTALADO")'), 1)
        ler = bloco.index('let ja_abriu = std::env::var_os("ASSIST_ABRIU_INSTALADO").is_some();')
        apagar = bloco.index('std::env::remove_var("ASSIST_ABRIU_INSTALADO");')
        usar = bloco.index("&& !ja_abriu")
        self.assertTrue(ler < apagar < usar)
        # tudo dentro do bloco so de Windows/flutter: sem variavel sem uso nos outros sistemas
        self.assertLess(bloco.index('#[cfg(all(windows, feature = "flutter"))]\n    {'), ler)

    def test_windows_exige_exe_e_msi(self):
        with open(os.path.join(AQUI, "..", "workflows", "generator-windows.yml"), encoding="utf-8") as f:
            receita = f.read()
        depois = receita.split("- name: rename rustdesk.msi to filename.msi")[1]
        passo = depois.split("- name: Conferir que sairam o .exe e o .msi")[1].split("- name: ")[0]
        self.assertIn("foreach ($ext in 'exe', 'msi')", passo)
        self.assertIn("::error::", passo)
        self.assertIn("exit 1", passo)
        self.assertNotIn("continue-on-error", passo)

    def test_icone_da_barra_no_mac(self):
        antes = self.ler("src/tray.rs").replace("\r\n", "\n").splitlines()
        self.aplicado()
        depois = self.ler("src/tray.rs").replace("\r\n", "\n").splitlines()
        self.assertEqual(depois[-1], marca.MARCA)
        mudou = [(a, d) for a, d in zip(antes, depois) if a != d]
        self.assertEqual(len(antes) + 1, len(depois))
        self.assertEqual([d.strip() for _, d in mudou], ['let path = path.join("../Resources/mac-tray.png");'])
        i = depois.index(mudou[0][1])
        self.assertEqual(depois[i - 1].strip(), '#[cfg(target_os = "macos")]')

    def test_olhinho_da_senha(self):
        self.aplicado()
        for rel, vezes in (("flutter/lib/common/widgets/dialog.dart", 2),
                           ("flutter/lib/common/widgets/address_book.dart", 1)):
            texto = self.ler(rel).replace("\r\n", "\n")
            self.assertNotIn("primaryColor", texto, rel)
            self.assertEqual(len(re.findall(r"Icons\.visibility_off,\s*color: MyTheme\.destaque\(context\)\)", texto)),
                             vezes, rel)

    def test_aviso_da_lista_e_inicial_do_tecnico(self):
        self.aplicado()
        self.assertIn("contentColor: MyTheme.button,", self.ler("flutter/lib/models/ab_model.dart"))
        janela = self.ler("flutter/lib/desktop/pages/server_page.dart")
        self.assertNotIn("str2color(", janela)
        self.assertRegex(janela, r"Widget _buildInitialAvatar\(\) \{[^;]*?color: MyTheme\.accent,")
        # cartoes de maquina continuam com a cor por nome
        self.assertIn("str2color(", self.ler("flutter/lib/common/widgets/peer_card.dart"))

    def test_instalacao_antiga(self):
        self.aplicado()
        ler = lambda rel: self.ler(rel).replace("\r\n", "\n")
        self.assertRegex(ler("flutter/lib/common.dart"),
                         r"bool isInstalledOutdated\(\) =>\s*isWindows &&\s*bind\.mainIsInstalled\(\) &&"
                         r"\s*bind\.mainIsInstalledLowerVersion\(\);")
        tela = ler("flutter/lib/desktop/pages/desktop_home_page.dart")
        self.assertRegex(tela, r"if \(!isInstalledOutdated\(\) \|\|\s*gFFI\.serverModel\.serverPasswd\.text != "
                                r"translate\('Generating \.\.\.'\)\) \{\s*return password;")
        self.assertRegex(tela, r"translate\(bind\.mainIsInstalledDaemon\(prompt: false\)\s*"
                                r"\? 'assist-update-to-see-password'\s*: 'assist-follow-to-see-password'\)")
        quadro = tela.split("buildPasswordBoard2(BuildContext context, ServerModel model) {")[1].split("buildTip(")[0]
        # campo, duplo clique e icones ficam todos dentro do que o aviso substitui
        dentro = quadro.split("_passwordUnlessOutdated(Row(")[1].split("                  )),\n")[0]
        for trecho in ("onDoubleTap", "model.serverPasswd", "workaroundFreezeLinuxMint", "Icons.refresh", "Icons.edit"):
            self.assertIn(trecho, dentro)
            self.assertEqual(quadro.count(trecho), dentro.count(trecho), trecho)
        self.assertNotIn("0xFFDDDDDD", quadro)
        self.assertEqual(quadro.count("Color(0xFF8A8F96)"), 2)
        rodape = ler("flutter/lib/desktop/pages/connection_page.dart")
        # o rodape segue o cartao: atualizar, ou instalar o servico quando ele nao esta registrado
        self.assertRegex(rodape, r'SvcStatus\.notReady\s*\? translate\(isInstalledOutdated\(\)\s*(?://[^\n]*\s*)?'
                                 r'\? \(bind\.mainIsInstalledDaemon\(prompt: false\)\s*'
                                 r'\? "assist-waiting-update"\s*: "Service is not running"\)\s*'
                                 r': "not_ready_status"\)')
        for pronto in ('translate("Service is not running")', 'translate("connecting_status")', "translate('Ready')"):
            self.assertIn(pronto, rodape)

    def test_textos_da_instalacao_antiga(self):
        self.aplicado()
        pt = ("Atualize abaixo para ver a senha", "Esperando a atualização")
        textos = {"pt_BR": pt, "pt_PT": pt,
                  "en": ("Update below to see the password", "Waiting for the update"),
                  "es": ("Actualice abajo para ver la contraseña", "Esperando la actualización")}
        for idioma, (senha, espera) in textos.items():
            texto = self.ler("src/lang/%s.rs" % idioma)
            self.assertEqual(texto.count('("assist-update-to-see-password", "%s"),' % senha), 1, idioma)
            self.assertEqual(texto.count('("assist-waiting-update", "%s"),' % espera), 1, idioma)
        antiga = "Há uma versão antiga instalada neste computador. Atualize para continuar."
        for idioma in ("pt_BR", "pt_PT"):
            texto = self.ler("src/lang/%s.rs" % idioma)
            self.assertIn('("Your installation is lower version.", "%s"),' % antiga, texto)
            self.assertNotIn("versão desatualizada", texto)
            self.assertNotIn("instalação é de uma versão anterior", texto)

    def original(self, rel):
        with open(os.path.join(FONTE, rel), encoding="utf-8", newline="") as f:
            return f.read().replace("\r\n", "\n")

    def remendado(self, rel):
        return self.ler(rel).replace("\r\n", "\n")

    @staticmethod
    def funcao_rs(texto, assinatura):
        inicio = texto.index("    " + assinatura)
        return texto[inicio:texto.index("\n    }\n", inicio)]

    def test_senha_nao_troca_no_aceite(self):
        self.aplicado()
        rel = "src/server/connection.rs"
        antes, depois = self.original(rel), self.remendado(rel)
        aceite = self.funcao_rs(depois, "async fn send_logon_response_and_keep_alive(&mut self)")
        self.assertIn("self.authorized = true;", aceite)
        self.assertNotIn("update_temporary_password", aceite)
        self.assertIn("// ASSIST:", aceite)
        # a troca por 10 erros seguidos continua, e e a unica que sobra no arquivo
        erros = "fn check_update_temporary_password(&self"
        self.assertEqual(self.funcao_rs(antes, erros), self.funcao_rs(depois, erros))
        self.assertIn("const MAX_CONSECUTIVE_FAILURES: i32 = 10;", depois)
        self.assertEqual(depois.count("password::update_temporary_password();"), 1)
        self.assertIn("password::update_temporary_password();", self.funcao_rs(depois, erros))

    def test_troca_manual_e_por_tamanho_continuam(self):
        self.aplicado()
        for rel in ("flutter/lib/models/server_model.dart",):
            self.assertEqual(self.original(rel), self.remendado(rel), rel)
        for rel, trecho in (("flutter/lib/desktop/pages/desktop_home_page.dart",
                             "onPressed: () => bind.mainUpdateTemporaryPassword(),"),
                            ("src/flutter_ffi.rs",
                             "pub fn main_update_temporary_password() {\n    update_temporary_password();\n}")):
            self.assertEqual(self.original(rel).count(trecho), 1, rel)
            self.assertEqual(self.remendado(rel).count(trecho), 1, rel)

    def corpo_dart(self, texto, assinatura):
        return texto.split(assinatura + " {\n")[1].split("\n}\n")[0]

    def test_funcao_da_senha(self):
        self.aplicado()
        texto = self.remendado("flutter/lib/common.dart")
        # um lugar so fala com o servico; so no Suporte; erro ou demora nao seguram a janela
        self.assertEqual(texto.count("mainUpdateTemporaryPassword"), 1)
        corpo = self.corpo_dart(texto, "Future<void> assistNovaSenha() async")
        for trecho in ("if (!bind.isIncomingOnly()) return;", "try {", ".mainUpdateTemporaryPassword()",
                       ".timeout(const Duration(seconds: 3));", "} catch (err) {"):
            self.assertIn(trecho, corpo)
        # as duas saidas (janela e terminate:) dividem a mesma troca
        self.assertIn("Future<void>? _assistNaSaida;", texto)
        self.assertIn("Future<void> assistNovaSenhaAoSair() => _assistNaSaida ??= assistNovaSenha();", texto)

    def test_senha_troca_ao_fechar_a_janela(self):
        self.aplicado()
        corpo = self.corpo_dart(self.remendado("flutter/lib/common.dart"), "Future<void> onActiveWindowChanged() async")
        troca = corpo.index("await assistNovaSenhaAoSair();")
        self.assertLess(corpo.index("if (rustDeskWinManager.getActiveWindows().isEmpty) {"), troca)
        for fecha in ("closeAllSubWindows()", "windowManager.setPreventClose(false)", "windowManager.close()"):
            self.assertLess(troca, corpo.index(fecha), fecha)

    def test_senha_troca_ao_abrir_o_app(self):
        self.aplicado()
        corpo = self.corpo_dart(self.remendado("flutter/lib/main.dart"), "void runMainApp(bool startService) async")
        troca = corpo.index("await assistNovaSenha();")
        # depois do bind existir, antes de a tela comecar a ler a senha e de aparecer
        self.assertLess(corpo.index("await initEnv(kAppTypeMain);"), troca)
        for depois in ("bind.mainCheckConnectStatus()", "runApp(App());", "windowManager.show();"):
            self.assertLess(troca, corpo.index(depois), depois)

    def test_senha_troca_no_encerrar_do_sistema(self):
        self.aplicado()
        texto = self.remendado("flutter/lib/main.dart")
        self.assertIn("import 'dart:ui' show AppExitResponse;", texto)
        self.assertEqual(texto.count("onExitRequested"), 1)
        corpo = self.corpo_dart(texto, "void runMainApp(bool startService) async")
        bloco = corpo.split("if (bind.isIncomingOnly()) {\n    AppLifecycleListener(onExitRequested: () async {\n")[1]
        bloco = bloco.split("    });\n  }\n")[0]
        self.assertEqual([l.strip() for l in bloco.splitlines()],
                         ["await assistNovaSenhaAoSair();", "return AppExitResponse.exit;"])
        self.assertLess(corpo.index("await initEnv(kAppTypeMain);"), corpo.index("onExitRequested"))

    def test_abrir_nao_troca_no_cm_na_bandeja_nem_nos_comandos(self):
        self.aplicado()
        texto = self.remendado("flutter/lib/main.dart")
        self.assertEqual(texto.count("assistNovaSenha();"), 1)
        # uma unica chamada de runMainApp, no ultimo ramo do main(): --cm, --install e janelas filhas sao outros ramos
        self.assertEqual(texto.count("runMainApp(true);"), 1)
        principal = texto.split("Future<void> main(List<String> args) async {")[1].split("\n}\n")[0]
        self.assertLess(principal.index("args.first == '--cm'"), principal.index("runMainApp(true);"))
        self.assertLess(principal.index("args.contains('--install')"), principal.index("runMainApp(true);"))
        self.assertEqual(principal, self.original("flutter/lib/main.dart")
                         .split("Future<void> main(List<String> args) async {")[1].split("\n}\n")[0])
        # bandeja e comandos de linha saem pelo Rust sem abrir a interface; nada foi posto la
        for rel in ("src/core_main.rs", "src/tray.rs"):
            self.assertNotIn("update_temporary_password", self.remendado(rel), rel)

    def test_ancoras_da_senha_unicas(self):
        for rel, trocas in (("src/server/connection.rs", marca.CONEXAO_RS),
                            ("flutter/lib/common.dart", marca.SENHA_AO_FECHAR),
                            ("flutter/lib/main.dart", marca.SENHA_AO_ABRIR)):
            texto = self.original(rel)
            for _, velho, _, vezes in trocas:
                self.assertEqual(vezes, 1)
                self.assertEqual(texto.count(velho), 1, velho)

    def test_botao_sair_troca_a_senha_antes_de_sair(self):
        rel = "flutter/lib/desktop/pages/desktop_home_page.dart"
        for _, velho, _, vezes in marca.SENHA_NO_BOTAO_SAIR:
            self.assertEqual(vezes, 1)
            self.assertEqual(self.original(rel).count(velho), 1, velho)
        self.aplicado()
        texto = self.remendado(rel)
        self.assertIn("import 'package:flutter_hbb/common.dart';", texto)
        # uma saida so na tela principal, e a espera vem antes dela no mesmo onPressed
        saidas = re.findall(r"SystemNavigator\.pop\(|\bexit\(", texto)
        self.assertEqual(saidas, ["SystemNavigator.pop(", "exit("])
        botao = texto[texto.rindex("onPressed:", 0, texto.index("SystemNavigator.pop(")):texto.index("exit(0);")]
        linhas = [l.split("//")[0].strip() for l in botao.split("\n")]
        self.assertEqual(linhas[:3], ["onPressed: () async {", "await assistNovaSenhaAoSair();", "SystemNavigator.pop();"])

    def test_troca_da_senha_espera_a_confirmacao(self):
        rel = "src/ipc.rs"
        for _, velho, _, vezes in marca.IPC_RS:
            self.assertEqual(vezes, 1)
            self.assertEqual(self.original(rel).count(velho), 1, velho)
        self.aplicado()
        depois = self.remendado(rel)
        inicio = depois.index("pub async fn update_temporary_password()")
        self.assertTrue(depois[:inicio].endswith('#[tokio::main(flavor = "current_thread")]\n'))
        corpo = depois[inicio:depois.index("\n}\n", inicio)]
        # uma conexao; pede a troca, pergunta na MESMA e so volta com a resposta
        self.assertEqual([l.strip() for l in corpo.split("\n")[1:] if not l.strip().startswith("//")], [
            "const TIMEOUT_MS: u64 = 1_000;",
            'let mut c = connect(TIMEOUT_MS, "").await?;',
            'let name = "temporary-password".to_owned();',
            'c.send(&Data::Config((name.clone(), Some("".to_owned()))))',
            ".await?;",
            "c.send(&Data::Config((name.clone(), None))).await?;",
            "match c.next_timeout(TIMEOUT_MS).await? {",
            "Some(Data::Config((name2, Some(_)))) if name2 == name => Ok(()),",
            '_ => bail!("temporary password update not confirmed"),',
            "}",
        ])
        # quem atende continua como no original: a troca na escrita e a resposta na leitura
        for trecho in ("password::update_temporary_password();",
                       '} else if name == "temporary-password" {\n                    value = Some(password::temporary_password());'):
            self.assertEqual(depois.count(trecho), 1, trecho)

    def test_janela_aberta_segura_a_religada_no_linux(self):
        rel = "src/platform/linux.rs"
        antes = self.original(rel)
        for _, velho, _, vezes in marca.LINUX_RS:
            self.assertEqual(vezes, 1)
            self.assertEqual(antes.count(velho), 1, velho)
        self.aplicado()
        depois = self.remendado(rel)
        # desfazendo as tres trocas, sobra o original byte a byte (fora a linha de marca)
        desfeito = depois
        for _, velho, novo, _ in marca.LINUX_RS:
            self.assertEqual(desfeito.count(novo), 1, novo)
            desfeito = desfeito.replace(novo, velho)
        self.assertEqual(desfeito, antes + marca.MARCA + "\n")

    def test_regra_da_janela_no_linux(self):
        # as linhas escritas aqui por extenso: desfazer a troca nao acusa um remendo que nao faz nada
        self.aplicado()
        depois = self.remendado("src/platform/linux.rs")

        def corpo(assinatura):
            inicio = depois.index(assinatura)
            linhas = depois[inicio:depois.index("\n}\n", inicio)].split("\n")
            return "\n".join(l.strip() for l in linhas if not l.strip().startswith("//"))

        self.assertEqual(corpo("fn assist_main_window_open("), "\n".join([
            "fn assist_main_window_open(uid: &str) -> bool {",
            "let exe = std::env::current_exe().unwrap_or_default();",
            "let Some(name) = exe.file_name() else {",
            "return false;",
            "};",
            'any_process(uid.parse().ok(), "cmdline", |cmdline| {',
            "let mut args = cmdline.split_whitespace();",
            "args.next()",
            ".map_or(false, |a| Path::new(a).file_name() == Some(name))",
            '&& !args.any(|a| a.starts_with("--") && a != "--no-server")',
            "})",
        ]))
        funcao = corpo("fn should_start_server(")
        self.assertIn("\n".join([
            "let restart_due = !should_kill",
            "&& !cm",
            "&& ((*cm0 && last_restart.elapsed().as_secs() > 60)",
            "|| last_restart.elapsed().as_secs() > 3600);",
            "let held = restart_due && hbb_common::config::is_incoming_only() && assist_main_window_open(&desktop.uid);",
            "if restart_due && !held {",
            "let terminal_session_count = crate::ipc::get_terminal_session_count().unwrap_or(0);",
        ]), funcao)
        self.assertTrue(funcao.endswith("if !held {\n*cm0 = cm;\n}\nstart_new"), funcao[-80:])
        # held so decide isto: nenhum outro uso, e o unico return continua sendo o das sessoes de terminal
        self.assertEqual(len(re.findall(r"\bheld\b", funcao)), 3)
        self.assertEqual(len(re.findall(r"\breturn\b", funcao)), 1)

    def test_religada_do_linux_so_em_linux_rs(self):
        com = [rel for rel, trocas in marca.plano().items() if any("assist_main_window_open" in x[2] for x in trocas)]
        self.assertEqual(com, ["src/platform/linux.rs"])

    def test_api_nunca_cai_para_tcp_em_claro(self):
        self.aplicado()
        texto = self.remendado("src/common.rs")
        corpo = texto.split("fn can_fallback_to_raw_tcp(_url: &str) -> bool {\n")[1].split("\n}\n")[0]
        self.assertEqual([l.strip() for l in corpo.splitlines() if not l.strip().startswith("//")], ["false"])
        # os dois caminhos que caiam para TCP continuam passando por essa porta, e nao ha outro novo
        antes = self.original("src/common.rs")
        for trecho in ("can_fallback_to_raw_tcp(", "tcp_proxy_request(", "should_use_raw_tcp_for_api("):
            self.assertEqual(antes.count(trecho), texto.count(trecho), trecho)
        self.assertEqual(texto.count("if should_fallback && can_fallback_to_raw_tcp("), 2)

    def test_lista_de_maquinas_sem_o_que_nao_serve(self):
        self.aplicado()
        ler = self.remendado
        tela = ler("flutter/lib/common/widgets/address_book.dart")
        self.assertIn("if (false && isCurrentAbShared) // ASSIST", tela)
        self.assertNotIn("ab_web_console_tip", tela)
        self.assertNotIn("share_warning_tip", tela)
        # nenhum separador sobrando no fim do menu da lista
        self.assertRegex(tela, r"filterMenuItem\(\),\s*\];")
        for trecho in ('translate("Add ID"), addIdToCurrentAb', 'translate("Add Tag"), abAddTag'):
            self.assertIn(trecho, tela)
        self.assertIn("bool _showWebConsole(PeerTabModel model) =>\n      false && // ASSIST",
                      ler("flutter/lib/common/widgets/peer_tab_page.dart"))
        cartao = ler("flutter/lib/common/widgets/peer_card.dart")
        self.assertNotIn("menuItems.add(_changeSharedAbPassword());", cartao)
        self.assertIn("menuItems.add(_unrememberPasswordAction(peer.id));", cartao)
        pt = ler("src/lang/pt_BR.rs")
        self.assertEqual(pt.count('("My address book", "Todas as máquinas"),'), 1)

    def test_resumo_da_senha_nao_sai_do_aplicativo(self):
        self.aplicado()
        texto = self.remendado("flutter/lib/models/ab_model.dart")
        self.assertNotIn("map['hash']", texto)
        sync = texto.split("Future<bool> trySyncOnePeer(Peer p, Peer r) async {")[1].split("final body = jsonEncode(map);")[0]
        for campo in ("username", "hostname", "platform"):
            self.assertIn("map['%s'] = r.%s;" % (campo, campo), sync)
        self.assertIn("if (hash.isNotEmpty) return true; // ASSIST", texto)
        self.assertIn("removePassword(p);\n          removeHash(p); // ASSIST", texto)
        # modo antigo da lista (sem /api/ab/personal): o envio inteiro tambem vai sem o resumo
        inteiro = texto.split("Map<String, dynamic> _serialize() {")[1].split("jsonEncode(tagColors)")[0]
        self.assertIn("toCustomJson(includingHash: false)", inteiro)
        # "Esquecer senha" aparece pela senha lembrada aqui, nao pelo resumo que a lista deixou de ter
        cartao = self.remendado("flutter/lib/common/widgets/peer_card.dart")
        self.assertRegex(cartao, r"if \(gFFI\.abModel\.current\.isPersonal\(\) &&\s*"
                                 r"await bind\.mainPeerHasPassword\(id: peer\.id\)\) \{\s*"
                                 r"menuItems\.add\(_unrememberPasswordAction\(peer\.id\)\);")
        self.assertNotIn("peer.hash.isNotEmpty", cartao)
        # esquecer a senha (resumo vazio) continua indo
        self.assertIn('return await _setPassword({"id": id, "hash": hash});', texto)

    def test_aviso_quando_o_cartao_e_o_do_servico(self):
        self.aplicado()
        for idioma, frase in (("pt_BR", "Siga o aviso abaixo para ver a senha"),
                              ("pt_PT", "Siga o aviso abaixo para ver a senha"),
                              ("en", "Follow the notice below to see the password"),
                              ("es", "Siga el aviso de abajo para ver la contraseña")):
            self.assertEqual(self.remendado("src/lang/%s.rs" % idioma)
                             .count('("assist-follow-to-see-password", "%s"),' % frase), 1, idioma)

    def test_receita_do_mac_identifica_o_pacote(self):
        with open(os.path.join(AQUI, "..", "workflows", "generator-macos.yml"), encoding="utf-8") as f:
            receita = f.read()
        ferramentas = receita.split("- name: Instalar potrace e create-dmg")[1].split("- name: ")[0]
        self.assertIn('for par in "potrace 1.16" "create-dmg 1.3.0"; do', ferramentas)
        self.assertIn('[ "$(brew list --versions "${par% *}")" = "$par" ]', ferramentas)
        passo = receita.split("- name: Conferir a arquitetura e anotar o commit")[1].split("- name: ")[0]
        for trecho in ('lipo -archs "$f"', "aarch64) esperado=arm64", "x86_64) esperado=x86_64",
                       "Contents/Frameworks/liblibrustdesk.dylib", "$app/Contents/MacOS/service", "::error::", "exit 1",
                       'echo "assist_commit=${GITHUB_SHA:0:7}" >> "$GITHUB_ENV"'):
            self.assertIn(trecho, passo)
        self.assertNotIn("continue-on-error", passo)
        envio = receita.split("- name: Upload custom client as workflow artifact (ASSIST artifact mode)")[1].split("- name: ")[0]
        self.assertIn("name: custom-client-macos-${{ matrix.job.arch || 'x64' }}-${{ env.assist_commit }}", envio)
        # confere antes de virar DMG e antes de enviar
        self.assertLess(receita.index("Conferir a arquitetura e anotar o commit"), receita.index("- name: Create DMG"))

    def test_suporte_nao_tem_por_onde_chamar_api(self):
        self.aplicado()
        texto = self.remendado("src/common.rs")
        # a deducao http://<servidor>:21114 so e alcancada por get_api_server, que no Suporte ja devolveu vazio
        self.assertEqual(texto.count("get_api_server_("), self.original("src/common.rs").count("get_api_server_("))
        publica = texto.split("pub fn get_api_server(api: String, custom: String) -> String {\n")[1].split("\n}\n")[0]
        self.assertLess(publica.index("if config::is_incoming_only() {"), publica.index("get_api_server_(api, custom)"))
        for raiz, _, nomes in os.walk(os.path.join(self.tmp, "src")):
            for nome in (n for n in nomes if n.endswith(".rs") and n != "common.rs"):
                with open(os.path.join(raiz, nome), encoding="utf-8") as f:
                    self.assertNotIn("get_api_server_(", f.read(), nome)
        # com o endereco vazio, sinal de vida e auditoria nao saem
        self.assertIn('if url.is_empty() || crate::is_public(&url) {', self.remendado("src/hbbs_http/sync.rs"))
        self.assertIn('if url.is_empty() || is_public(&url) {\n        return "".to_owned();', texto)

    def conferir_textos(self):
        pt = "Digite a senha que aparece na tela do cliente"
        de_novo = "Confira com o cliente a senha que está na tela dele agora e tente de novo."
        for rel in ("src/lang/pt_BR.rs", "src/lang/pt_PT.rs"):
            texto = self.ler(rel)
            self.assertIn('("verify_rustdesk_password_tip", "%s"),' % pt, texto)
            self.assertIn('("Do you want to enter again?", "%s"),' % de_novo, texto)
        self.assertIn("Enter the password shown on the customer's screen", self.ler("src/lang/en.rs"))
        es = self.ler("src/lang/es.rs")
        self.assertIn("Escriba la contraseña que aparece en la pantalla del cliente", es)
        self.assertIn('("Do you want to enter again?", "Confirma con el cliente la contraseña que aparece ahora en su pantalla e inténtalo de nuevo."),', es)
        for idioma, rotulo in (("pt_BR", "Senha temporária"), ("pt_PT", "Senha temporária"),
                               ("es", "Contraseña temporal"), ("en", "Temporary password")):
            self.assertEqual(self.ler("src/lang/%s.rs" % idioma).count('("One-time Password", "%s"),' % rotulo), 1, idioma)

    def test_textos(self):
        self.aplicado()
        self.conferir_textos()

    def test_textos_com_nome_do_app_ja_trocado(self):
        pasta = os.path.join(self.tmp, "src", "lang")
        for nome in os.listdir(pasta):
            if not nome.endswith(".rs"):
                continue
            rel = "src/lang/" + nome
            # o mesmo que sed 's|RustDesk|Suporte|' (primeira ocorrencia de cada linha)
            self.gravar(rel, "".join(l.replace("RustDesk", "Suporte", 1) for l in self.ler(rel).splitlines(True)))
        self.aplicado()
        self.conferir_textos()

    def test_cartao_de_controle_para_quem_so_controla(self):
        self.aplicado()
        texto = self.remendado("flutter/lib/desktop/pages/desktop_home_page.dart")
        self.assertIn("} else if (!bind.mainIsProcessTrusted(prompt: false)) {\n        // ASSIST: o app que so controla", texto)
        self.assertNotIn("!isOutgoingOnly && !bind.mainIsProcessTrusted", texto)
        # a Gravacao de Tela continua so para quem recebe acesso
        self.assertIn("if (!(isOutgoingOnly || bind.mainIsCanScreenRecording(prompt: false))) {", texto)
        bloco = texto.split('return buildInstallCard("Permissions", "config_acc", "Configure",')[1]
        bloco = bloco.split("watchIsProcessTrust = true;")[0]
        self.assertIn("bind.mainIsProcessTrusted(prompt: true);", bloco)
        self.assertIn("launchUrl(Uri.parse(", bloco)
        self.assertIn("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility'", bloco)
        self.assertIn("Privacy_ScreenCapture", texto)

    def test_init_nao_grava_a_fonte_no_mac(self):
        self.aplicado()
        texto = self.remendado("src/keyboard.rs")
        corpo = texto.split("    pub fn init_input_source() {\n")[1].split("    pub fn change_input_source")[0]
        # nenhum caminho do init grava a opcao: gravar a fonte 2 deixava a pessoa nela para sempre
        self.assertNotIn("set_local_option", corpo)
        self.assertIn("if !pode_capturar() {", corpo)
        self.assertIn("if super::IS_RDEV_ENABLED.swap(false, super::Ordering::SeqCst) {", corpo)
        self.assertIn("super::CAPTURA_RECUSADA.store(true", corpo)

    def test_fonte_gravada_sem_escolha_e_ignorada(self):
        self.aplicado()
        texto = self.remendado("src/keyboard.rs")
        corpo = texto.split("    pub fn get_cur_session_input_source() -> String {\n")[1].split("    #[inline]")[0]
        self.assertIn('if get_local_option("assist-fonte-escolhida".to_string()) != "Y" {', corpo)
        self.assertIn("return CONFIG_INPUT_SOURCE_DEFAULT.to_string();", corpo)
        # sem permissao: fonte 2; com permissao: a gravada so vale com a escolha da pessoa
        self.assertLess(corpo.index("if !pode_capturar()"), corpo.index("assist-fonte-escolhida"))
        self.assertLess(corpo.index("assist-fonte-escolhida"), corpo.index("input_source.is_empty()"))

    def test_escolha_da_pessoa_marca_a_fonte(self):
        self.aplicado()
        texto = self.remendado("src/keyboard.rs")
        corpo = texto.split("    pub fn change_input_source(session_id: SessionID, input_source: String) {\n")[1]
        corpo = corpo.split("    #[inline]")[0]
        self.assertIn("if !pode_capturar() {", corpo)
        self.assertNotIn("is_can_input_monitoring(false)", corpo)
        gravou = corpo.index("set_local_option(CONFIG_OPTION_INPUT_SOURCE.to_string(), input_source);")
        marcou = corpo.index('set_local_option("assist-fonte-escolhida".to_string(), "Y".to_string());')
        self.assertLess(gravou, marcou)

    def test_falha_da_captura_desliga_a_fonte_1(self):
        self.aplicado()
        texto = self.remendado("src/keyboard.rs")
        bloco = texto.split("        if let Err(error) = rdev::grab(func) {\n")[1].split("    });\n")[0]
        self.assertIn('log::error!("rdev Error: {:?}", error);', bloco)
        self.assertLess(bloco.index("CAPTURA_RECUSADA.store(true"), bloco.index("IS_RDEV_ENABLED.store(false"))
        # a unica guarda de inicio e a do IS_GRAB_STARTED, que ja existe no original: nada de CAPTURA_ATIVA
        self.assertNotIn("CAPTURA_ATIVA", texto)
        self.assertEqual(texto.count("static CAPTURA_RECUSADA"), 1)

    def test_menu_do_teclado_espera_a_gravacao_do_modo(self):
        self.aplicado()
        barra = self.remendado("flutter/lib/desktop/widgets/remote_toolbar.dart")
        self.assertIn("        if (isMacOS && !isInputSourceFlutter) {\n"
                      "          await bind.sessionPeerOption(\n"
                      "              sessionId: ffi.sessionId, name: 'assist-modo-escolhido', value: value);", barra)

    def test_modo_traduzido_so_mac_com_windows(self):
        self.aplicado()
        texto = self.remendado("src/ui_session_interface.rs")
        corpo = texto.split("    pub fn get_keyboard_mode(&self) -> String {\n")[1]
        corpo = corpo.split("        self.fallback_keyboard_mode()\n")[0]
        bloco = corpo.split('#[cfg(all(target_os = "macos", feature = "flutter"))]')[1]
        bloco = bloco.split("        // Saved keyboard mode still exists")[0]
        self.assertIn('if platform == "Windows" {', bloco)
        self.assertIn("if !crate::keyboard::input_source::captura_nativa() {", bloco)
        self.assertIn("KeyboardMode::Map", bloco)
        self.assertIn('self.get_option("assist-modo-escolhido".to_string())', bloco)
        self.assertIn(".unwrap_or(KeyboardMode::Translate)", bloco)
        self.assertIn("if is_keyboard_mode_supported(&assist_modo, peer_version, &platform) {", bloco)
        # chamada a cada tecla: nada de chamada ao sistema dentro do bloco
        for proibido in ("crate::platform", "is_can_input_monitoring", "is_process_trusted"):
            self.assertNotIn(proibido, bloco)

    def test_log_da_conta_nao_imprime_a_resposta(self):
        self.aplicado()
        texto = self.remendado("src/hbbs_http/account.rs")
        self.assertNotIn('"Request oidc auth result: {:?}"', texto)
        self.assertEqual(texto.count("Request oidc auth result"), 1)
        bloco = texto.split("let resultado = match &auth_request_res {\n")[1].split("        };\n")[0]
        self.assertEqual([l.strip() for l in bloco.splitlines()], [
            "Ok(HbbHttpResponse::Data(_)) => \"ok\",",
            "Ok(_) => \"erro do servidor\",",
            "Err(_) => \"falhou\",",
        ])
        self.assertIn('log::info!("Request oidc auth result: {}", resultado);', texto)

    def test_textos_do_cartao_de_controle(self):
        self.aplicado()
        frases = {
            "src/lang/pt_BR.rs": "Para o controle funcionar, libere o RustDesk na lista que vai abrir: clique em + e "
                                 "escolha o app. Se ele já estiver lá, remova com − e adicione de novo.",
            "src/lang/en.rs": "For remote control to work, allow RustDesk in the list that opens: click + and choose "
                              "the app. If it is already there, remove it with − and add it again.",
            "src/lang/es.rs": "Para que el control funcione, permita RustDesk en la lista que se abrirá: haga clic en + y "
                              "elija la app. Si ya está ahí, quítela con − y añádala de nuevo.",
        }
        for rel, frase in frases.items():
            self.assertEqual(self.ler(rel).count('("config_acc", "%s"),' % frase), 1, rel)

    def test_arquivos_fora_da_lista_nao_mudaram(self):
        self.aplicado()
        tocados = set(marca.plano())
        for pasta in ("src", "flutter/lib"):
            for raiz, _, nomes in os.walk(os.path.join(self.tmp, pasta)):
                for nome in nomes:
                    rel = os.path.relpath(os.path.join(raiz, nome), self.tmp).replace(os.sep, "/")
                    if rel in tocados:
                        continue
                    with open(os.path.join(self.tmp, rel), "rb") as f:
                        depois = f.read()
                    with open(os.path.join(FONTE, rel), "rb") as f:
                        antes = f.read()
                    self.assertEqual(depois, antes, rel)

    def test_janela_remota_reavalia_a_fonte_antes_do_aviso(self):
        self.aplicado()
        remota = self.remendado("flutter/lib/desktop/pages/remote_page.dart")
        self.assertIn("      bind.mainInitInputSource();\n      stateGlobal.getInputSource(force: true);\n", remota)
        # so avisa na mudanca de 1 para 2 ao reler, nao a cada foco
        self.assertIn("if (antes == 'Input source 1') assistAvisarTecladoMac();", remota)
        self.assertIn("final antes = stateGlobal.getInputSource();", remota)
        primeiro = remota.split("showKBLayoutTypeChooserIfNeeded(")[1].split("\n    });")[0]
        self.assertIn("stateGlobal.getInputSource(force: true);\n        assistAvisarTecladoMac();", primeiro)

    def test_aviso_e_uma_funcao_so_em_common(self):
        self.aplicado()
        comum = self.remendado("flutter/lib/common.dart")
        self.assertEqual(comum.count("void assistAvisarTecladoMac({bool pediuFonte1 = false}) {"), 1)
        self.assertIn("const String kAssistAvisoTeclado = 'Falta uma permissão do Mac. O teclado funciona, mas símbolos "
                      "e acentos podem sair trocados. Libere na tela inicial do ASSIST-Tecnico e abra o app de novo.';",
                      comum)
        corpo = comum.split("void assistAvisarTecladoMac({bool pediuFonte1 = false}) {\n")[1].split("\n}\n")[0]
        self.assertIn("if (escolheu && !pediuFonte1) return;", corpo)
        self.assertIn("if (!isMacOS || !isInputSourceFlutter) return;", corpo)
        self.assertIn("bind.mainGetLocalOption(key: 'assist-fonte-escolhida') == 'Y'", corpo)
        self.assertIn("bind.mainGetLocalOption(key: 'input-source') == 'Input source 2'", corpo)
        self.assertIn("showToast(kAssistAvisoTeclado, timeout: const Duration(seconds: 8));", corpo)
        for rel in ("flutter/lib/desktop/pages/remote_page.dart", "flutter/lib/desktop/widgets/remote_toolbar.dart"):
            self.assertNotIn("Falta uma permissão do Mac", self.remendado(rel), rel)
        barra = self.remendado("flutter/lib/desktop/widgets/remote_toolbar.dart")
        self.assertIn("assistAvisarTecladoMac(pediuFonte1: v == 'Input source 1');", barra)

    def test_atalho_do_modo_grava_a_escolha_no_mac(self):
        self.aplicado()
        atalho = self.remendado("flutter/lib/models/shortcut_model.dart")
        self.assertIn("      if (isMacOS && !isInputSourceFlutter) {\n"
                      "        await bind.sessionPeerOption(\n"
                      "            sessionId: sessionId, name: 'assist-modo-escolhido', value: mode);\n"
                      "      }\n"
                      "      await bind.sessionSetKeyboardMode(sessionId: sessionId, value: mode);", atalho)

    def test_regras_do_teclado_em_rust(self):
        """Extrai do codigo remendado o input_source e o trecho de get_keyboard_mode e roda com dublês."""
        if sys.platform != "darwin":
            self.skipTest("as regras de teclado rodam so no macOS (cfg target_os)")
        if not shutil.which("rustc"):
            self.skipTest("precisa de rustc")
        self.aplicado()
        teclado = self.remendado("src/keyboard.rs")
        modo = self.remendado("src/ui_session_interface.rs")
        decls = []
        for nome in ("IS_RDEV_ENABLED", "CAPTURA_RECUSADA"):
            m = re.search(r"^static %s: [^\n]*" % nome, teclado, re.M)
            self.assertIsNotNone(m, nome)
            decls.append("pub " + m.group(0))
        # o modulo inteiro, por contagem de chaves: o arquivo tem mais itens depois dele
        i = teclado.index("pub mod input_source {")
        profundidade = 0
        for k in range(i, len(teclado)):
            if teclado[k] == "{":
                profundidade += 1
            elif teclado[k] == "}":
                profundidade -= 1
                if profundidade == 0:
                    break
        input_source = teclado[i:k + 1]
        inicio = modo.index('        #[cfg(all(target_os = "macos", feature = "flutter"))]\n        if platform')
        bloco_modo = modo[inicio:modo.index("        // Saved keyboard mode still exists", inicio)]
        with open(os.path.join(AQUI, "fixtures", "regras_teclado_molde.rs"), encoding="utf-8") as f:
            molde = f.read()
        harness = (molde.replace("//@DECLS@", "\n".join(decls))
                   .replace("//@INPUT_SOURCE@", input_source)
                   .replace("//@MODO@", bloco_modo))
        arq = os.path.join(self.tmp, "regras.rs")
        with open(arq, "w", encoding="utf-8") as f:
            f.write(harness)
        with open(os.path.join(AQUI, "fixtures", "hbb_common_molde.rs"), encoding="utf-8") as f:
            hbb = os.path.join(self.tmp, "hbb_common.rs")
            with open(hbb, "w", encoding="utf-8") as g:
                g.write(f.read())
        rlib = os.path.join(self.tmp, "libhbb_common.rlib")
        r0 = subprocess.run(["rustc", "--edition", "2021", "--crate-type", "lib", "--crate-name", "hbb_common",
                             "-o", rlib, hbb], capture_output=True, text=True, timeout=120)
        self.assertEqual(r0.returncode, 0, r0.stderr[-3000:])
        exe = os.path.join(self.tmp, "regras")
        r = subprocess.run(["rustc", "--edition", "2021", "--test", "--cfg", 'feature="flutter"',
                            "--extern", "hbb_common=" + rlib, "-o", exe, arq],
                           capture_output=True, text=True, timeout=170)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        t = subprocess.run([exe, "--test-threads=1"], capture_output=True, text=True, timeout=60)
        self.assertEqual(t.returncode, 0, t.stdout[-3000:] + t.stderr[-1000:])

    # --- card T07: janela de aceite e escuta TCP sem instalar (Windows) ---

    def erros_aceite(self, texto):
        """O que falta ou sobra na janela de aceite sem instalar. Lista vazia = do jeito do card."""
        erros = []
        if "Accept and Elevate" in texto:
            erros.append("botao verde continua")
        if "                        if (showElevation) handleElevate(context);\n" not in texto:
            erros.append("Aceitar nao eleva so com showElevation")
        if "            handleElevate(context);\n            windowManager.minimize();" in texto:
            erros.append("ha elevacao sem condicao no botao")
        if "if (showElevation && showAccept)\n          Padding(" not in texto:
            erros.append("aviso sem a condicao showElevation && showAccept")
        if "translate('After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer.')" not in texto:
            erros.append("aviso nao usa a chave")
        if "            if (showAccept)\n              Expanded(" not in texto:
            erros.append("botao Aceitar nao depende mais de showAccept")
        erros.extend(self.erros_elevacao(texto))
        if "    final showElevation = canElevate &&" not in texto:
            erros.append("showElevation mudou: instalado/senha/Linux/Mac sairiam do estado de hoje")
        return erros

    def test_janela_de_aceite_sem_botao_verde(self):
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        self.assertEqual(self.erros_aceite(texto), [])
        # sem instalar e com elevacao, o aviso so aparece junto do Aceitar: Padding dentro do if
        self.assertLess(texto.index("if (showElevation && showAccept)"),
                        texto.index("translate('After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer.')"))

    def erros_elevacao(self, texto):
        """A elevacao so sai do Aceitar (com showElevation) e do Elevate da janela ja autorizada."""
        erros = []
        n = texto.count("bind.cmElevatePortable(")
        if n != 1:
            erros.append("cmElevatePortable aparece %d vezes; so pode ser 1, dentro de handleElevate" % n)
        else:
            i = texto.index("  void handleElevate(BuildContext context) {")
            if "bind.cmElevatePortable(" not in texto[i:texto.index("\n  }\n", i)]:
                erros.append("cmElevatePortable fora de handleElevate")
        chamadas = [m.start() for m in re.finditer(r"(?<!void )\bhandleElevate\b", texto)]
        if len(chamadas) != 2:
            erros.append("handleElevate(context) chamado %d vezes; so no Aceitar e no Elevate" % len(chamadas))
        # botao Aceitar: handleAccept e, depois, a elevacao condicionada a showElevation
        fim_aceitar = texto.index("text: 'Accept',")
        bloco = texto[texto.rindex("onClick: () {", 0, fim_aceitar):fim_aceitar]
        if "handleAccept(context);\n" not in bloco or \
                "if (showElevation) handleElevate(context);" not in bloco[bloco.index("handleAccept(context);\n"):]:
            erros.append("Aceitar sem handleAccept seguido de if (showElevation) handleElevate")
        # botao Elevate da janela ja autorizada: a outra chamada
        fim_elevate = texto.index("text: 'Elevate',")
        ini_elevate = texto.rindex("onClick", 0, fim_elevate)
        if not any(ini_elevate <= c <= fim_elevate for c in chamadas):
            erros.append("handleElevate fora do Elevate da janela autorizada")
        return erros

    def test_elevacao_so_sai_do_aceitar(self):
        self.aplicado()
        self.assertEqual(self.erros_elevacao(self.ler("flutter/lib/desktop/pages/server_page.dart")), [])

    def test_elevacao_no_cancelar_reprova(self):
        """Caso negativo: handleDisconnect (Cancelar) chamando cmElevatePortable tem de reprovar."""
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        sabotado = texto.replace("  void handleDisconnect() {\n    bind.cmCloseConnection(connId: client.id);\n",
                                 "  void handleDisconnect() {\n    bind.cmCloseConnection(connId: client.id);\n"
                                 "    bind.cmElevatePortable(connId: client.id);\n")
        self.assertNotEqual(sabotado, texto)
        self.assertNotEqual(self.erros_elevacao(sabotado), [])

    def test_aceitar_sem_handle_accept_reprova(self):
        """Caso negativo: Aceitar sem handleAccept (so elevaria) tem de reprovar."""
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        sabotado = texto.replace("                        handleAccept(context);\n                        // ASSIST",
                                 "                        // ASSIST")
        self.assertNotEqual(sabotado, texto)
        self.assertNotEqual(self.erros_elevacao(sabotado), [])

    def test_aceitar_eleva_so_com_elevacao_sabotagem(self):
        """Caso negativo: elevar sempre no Aceitar tem de reprovar."""
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        sabotado = texto.replace("                        if (showElevation) handleElevate(context);\n",
                                 "                        handleElevate(context);\n")
        self.assertNotEqual(sabotado, texto)
        self.assertNotEqual(self.erros_aceite(sabotado), [])

    def test_elevar_por_seta_ou_sem_clique_reprova(self):
        """Caso negativo: elevar ao abrir a janela, ou no Cancelar, escrito com seta e sem ponto e virgula."""
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        for velho, novo in (
                ("    final bool canElevate = bind.cmCanElevate();\n",
                 "    final bool canElevate = bind.cmCanElevate();\n"
                 "    WidgetsBinding.instance.addPostFrameCallback((_) => handleElevate(context));\n"),
                ("onClick: handleDisconnect,", "onClick: () => [handleDisconnect(), handleElevate(context)],")):
            sabotado = texto.replace(velho, novo, 1)
            self.assertNotEqual(sabotado, texto)
            self.assertNotEqual(self.erros_elevacao(sabotado), [], novo)

    def test_botao_verde_voltando_reprova(self):
        self.aplicado()
        texto = self.ler("flutter/lib/desktop/pages/server_page.dart")
        volta = texto.replace("        // ASSIST: sem o botao verde",
                              "        // Accept and Elevate\n        // ASSIST: sem o botao verde", 1)
        self.assertNotEqual(self.erros_aceite(volta), [])

    def test_textos_do_aviso_de_aceite(self):
        """A chave e a frase em ingles; pt_BR, pt_PT e es traduzem; en.rs nao tem entrada."""
        self.aplicado()
        esperados = {"src/lang/pt_BR.rs": 'Depois de aceitar, o Windows pede uma confirmação. Clique em Sim para o técnico poder controlar todo o computador.', "src/lang/pt_PT.rs": 'Depois de aceitar, o Windows pede uma confirmação. Clique em Sim para o técnico poder controlar todo o computador.', "src/lang/es.rs": 'Después de aceptar, Windows pide una confirmación. Haga clic en Sí para que el técnico pueda controlar todo el equipo.'}
        for rel, texto in esperados.items():
            self.assertEqual(self.ler(rel).count('("%s", "%s")' % (CHAVE_AVISO_ACEITE, texto)), 1, rel)
        self.assertNotIn('("%s", ' % CHAVE_AVISO_ACEITE, self.ler("src/lang/en.rs"))

    def test_idioma_sem_chave_cai_na_frase_em_ingles(self):
        """Sem traducao, o lang.rs devolve a propria chave (ingles): a chave tem de ser a frase em ingles."""
        self.aplicado()
        self.assertIn("translate('%s')" % 'After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer.', self.ler("flutter/lib/desktop/pages/server_page.dart"))
        for rel in ("src/lang/fr.rs", "src/lang/de.rs", "src/lang/en.rs"):
            self.assertNotIn('("%s", ' % 'After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer.', self.ler(rel), rel)
        for rel in ("src/lang/pt_BR.rs", "src/lang/pt_PT.rs", "src/lang/es.rs"):
            self.assertNotIn('("%s", ' % 'assist-elevate-after-accept-tip', self.ler(rel), rel)

    def test_textos_do_pedido_de_permissao(self):
        self.aplicado()
        pt = self.ler("src/lang/pt_BR.rs")
        for linha in (
            '("Prompt", "Aviso"),',
            '("Request Elevation", "Pedir permissão de administrador"),',
            '("Wait", "Aguardar"),',
            '("request_elevation_tip", "Ao pedir, a confirmação do Windows aparece na tela da outra pessoa, que precisa clicar em Sim."),',
            '("elevated_foreground_window_tip", "O programa aberto na outra máquina exige permissão de administrador, então seu mouse e teclado não funcionam agora. Peça para a pessoa minimizar esse programa ou peça a permissão no botão abaixo."),',
        ):
            self.assertEqual(pt.count(linha), 1, linha)
        # so pt_BR: en continua como o RustDesk
        self.assertIn('("Request Elevation", "Request elevation"),', self.ler("src/lang/en.rs"))

    def test_escuta_tcp_sem_instalar_nos_dois_pontos(self):
        self.aplicado()
        rm = self.remendado("src/rendezvous_mediator.rs")
        self.assertIn("        if is_ipv4(&self.addr) && !relay && !sem_escuta_tcp() {", rm)
        self.assertIn("            || (sem_escuta_tcp() && ph.udp_port <= 0);", rm)
        # a chamada crua de is_disable_tcp_listen so sobra dentro da funcao nova
        self.assertEqual(rm.count("config::is_disable_tcp_listen()"), 1)

    def test_escuta_tcp_esquecer_um_ponto_reprova(self):
        self.aplicado()
        rm = self.remendado("src/rendezvous_mediator.rs")
        esquecido = rm.replace("            || (sem_escuta_tcp() && ph.udp_port <= 0);",
                               "            || (config::is_disable_tcp_listen() && ph.udp_port <= 0);")
        self.assertNotEqual(esquecido, rm)
        self.assertNotEqual(esquecido.count("config::is_disable_tcp_listen()"), 1)

    def rodar_sem_escuta(self, funcao, windows):
        """Compila o harness com a funcao remendada e roda os testes. Devolve (codigo de saida, saida)."""
        with open(os.path.join(AQUI, "fixtures", "sem_escuta_molde.rs"), encoding="utf-8") as f:
            molde = f.read()
        arq = os.path.join(self.tmp, "sem_escuta_%s.rs" % ("win" if windows else "outro"))
        with open(arq, "w", encoding="utf-8") as f:
            f.write(molde.replace("//@FUNCAO@", funcao))
        exe = arq[:-3]
        # --cfg windows simula o ramo do Windows num harness que roda no Mac; o rustc avisa disso, por isso o -A
        cfg = ["--cfg", "windows", "-A", "explicit_builtin_cfgs_in_flags"] if windows else []
        r = subprocess.run(["rustc", "--edition", "2021", "--test"] + cfg + ["-o", exe, arq],
                           capture_output=True, text=True, timeout=170)
        if r.returncode != 0:
            return 1, r.stderr[-3000:]
        t = subprocess.run([exe, "--test-threads=1"], capture_output=True, text=True, timeout=60)
        return t.returncode, t.stdout[-2000:] + t.stderr[-1000:]

    def funcao_sem_escuta(self):
        rm = self.remendado("src/rendezvous_mediator.rs")
        i = rm.index("fn sem_escuta_tcp() -> bool {")
        return rm[i:rm.index("\n}\n", i) + 3]

    def test_sem_escuta_tcp_em_rust(self):
        """A funcao remendada, com dublês: cortada so no Windows sem instalar."""
        if not shutil.which("rustc"):
            self.skipTest("precisa de rustc")
        self.aplicado()
        funcao = self.funcao_sem_escuta()
        for windows in (False, True):
            rc, saida = self.rodar_sem_escuta(funcao, windows)
            self.assertEqual(rc, 0, "windows=%s\n%s" % (windows, saida))

    def test_sem_escuta_tcp_cortar_app_instalado_reprova(self):
        """Caso negativo: se o app instalado perder a escuta, o harness do Windows tem de falhar."""
        if not shutil.which("rustc"):
            self.skipTest("precisa de rustc")
        self.aplicado()
        funcao = self.funcao_sem_escuta()
        ruim = funcao.replace("return !crate::platform::is_installed();", "return true;")
        self.assertNotEqual(ruim, funcao)
        rc, saida = self.rodar_sem_escuta(ruim, True)
        self.assertNotEqual(rc, 0, saida)


SHA1_ASSIST = "b33b3b9c9133949c50a1f39c0792f912d2923f5d"  # sha1 de exemplo (fixture); o de verdade nao esta no repo
SENHA_P12 = "senha-do-p12-de-teste-93817"
CHAVEIRO_ANTIGO = ["/Users/teste/Library/Keychains/login.keychain-db", "/Users/teste/Library/Keychains/outro.keychain"]

# Falsos no PATH: nenhum chaveiro real e tocado. Cada chamada vai para FAKE_LOG.
FAKE_SECURITY = """#!/usr/bin/env bash
echo "security $*" >> "$FAKE_LOG"
if [ "$1" = list-keychains ] && [ "$#" -eq 3 ]; then
  for k in $FAKE_CHAVEIROS_ANTIGOS; do printf '    "%s"\\n' "$k"; done
fi
if [ "$1" = import ] && [ -n "${FAKE_IMPORT_FALHA:-}" ]; then exit 1; fi
exit 0
"""
FAKE_CODESIGN = """#!/usr/bin/env bash
echo "codesign $*" >> "$FAKE_LOG"
case " $* " in
  *" --sign "*) [ -z "${FAKE_CODESIGN_FALHA:-}" ] || exit 1 ;;
  *" --verify "*) [ -z "${FAKE_VERIFY_FALHA:-}" ] || exit 1 ;;
  *" --entitlements "*)
    for alvo; do :; done
    if [ -n "${FAKE_GTA_ALVO:-}" ] && [ "$alvo" = "$FAKE_GTA_ALVO" ]; then
      printf '<?xml version="1.0"?>\\n<dict>\\n\\t<key>com.apple.security.get-task-allow</key>\\n\\t<true/>\\n</dict>\\n'
    fi ;;
  *" -d "*) printf 'Executable=/x\\ndesignated => identifier "br.com.assist.tecnico" and certificate leaf = H"%s"\\n' "$FAKE_LEAF" >&2 ;;
esac
exit 0
"""
FAKE_OPENSSL = """#!/usr/bin/env bash
echo "openssl $*" >> "$FAKE_LOG"
echo 00112233445566778899aabbccddeeff00112233aabbccdd
"""


@unittest.skipUnless(shutil.which("bash"), "precisa de bash")
class AssinaturaMacTest(unittest.TestCase):
    """Nao precisa do codigo do RustDesk. Roda o script com security, codesign e openssl falsos."""

    SCRIPT_SH = os.environ.get("ASSINA_MAC_SH") or os.path.join(AQUI, "assina_mac.sh")

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = os.path.join(self.tmp, "bin")
        self.runner = os.path.join(self.tmp, "runner")
        self.log = os.path.join(self.tmp, "log.txt")
        os.makedirs(self.bin)
        os.makedirs(os.path.join(self.runner, "assist"))
        for nome, corpo in (("security", FAKE_SECURITY), ("codesign", FAKE_CODESIGN), ("openssl", FAKE_OPENSSL)):
            caminho = os.path.join(self.bin, nome)
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(corpo)
            os.chmod(caminho, 0o755)
        # o passo copia .github/assist para $RUNNER_TEMP/assist: o script roda de la
        shutil.copy(self.SCRIPT_SH, os.path.join(self.runner, "assist", "assina_mac.sh"))
        self.app = os.path.join(self.tmp, "Teste.app")
        os.mkdir(self.app)
        open(self.log, "w").close()

    def sha1(self, texto=SHA1_ASSIST + "\n"):
        with open(os.path.join(self.runner, "assist", "mac-certificado.sha1"), "w", encoding="utf-8") as f:
            f.write(texto)

    def rodar(self, leaf=SHA1_ASSIST, segredos=True, extra=None):
        env = {
            "PATH": self.bin + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self.tmp,
            "RUNNER_TEMP": self.runner,
            "FAKE_LOG": self.log,
            "FAKE_LEAF": leaf,
            "FAKE_CHAVEIROS_ANTIGOS": " ".join(CHAVEIRO_ANTIGO),
        }
        if segredos:
            env["ASSIST_MAC_P12_BASE64"] = base64.b64encode(b"p12-falso").decode()
            env["ASSIST_MAC_P12_SENHA"] = SENHA_P12
        env.update(extra or {})
        r = subprocess.run(["bash", os.path.join(self.runner, "assist", "assina_mac.sh"), self.app],
                           env=env, capture_output=True, text=True)
        return r, (r.stdout + r.stderr)

    def log_lista(self):
        with open(self.log, encoding="utf-8") as f:
            return f.read()

    def sobrou_p12(self):
        return [n for n in os.listdir(self.runner) if n.startswith("assist-marca-")]

    def test_certificado_certo_assina(self):
        self.sha1()
        r, saida = self.rodar()
        self.assertEqual(r.returncode, 0, saida)
        self.assertIn("assinado com o certificado da ASSIST", saida)
        self.assertIn("codesign --force --deep --sign %s --keychain" % SHA1_ASSIST, self.log_lista())

    def test_sha1_maiusculo_no_arquivo_tambem_passa(self):
        self.sha1(SHA1_ASSIST.upper() + "\n")
        r, saida = self.rodar()
        self.assertEqual(r.returncode, 0, saida)

    def test_certificado_diferente_falha(self):
        self.sha1()
        r, saida = self.rodar(leaf="0" * 40)
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: o app nao saiu com o certificado da ASSIST", saida)

    def test_sem_arquivo_sha1_falha_antes_de_tudo(self):
        r, saida = self.rodar()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: falta", saida)
        self.assertIn("mac-certificado.sha1", saida)
        self.assertNotIn("create-keychain", self.log_lista())

    def test_sem_segredo_falha(self):
        self.sha1()
        r, saida = self.rodar(segredos=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: faltam os segredos ASSIST_MAC_P12_BASE64 e ASSIST_MAC_P12_SENHA", saida)
        self.assertNotIn("create-keychain", self.log_lista())

    def test_codesign_com_erro_falha_e_limpa(self):
        self.sha1()
        r, saida = self.rodar(extra={"FAKE_CODESIGN_FALHA": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: codesign nao assinou", saida)
        self.assertEqual(self.sobrou_p12(), [])
        self.assertIn("security list-keychains -d user -s " + " ".join(CHAVEIRO_ANTIGO), self.log_lista())

    def test_verify_com_erro_falha(self):
        self.sha1()
        r, saida = self.rodar(extra={"FAKE_VERIFY_FALHA": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: a assinatura nao passou", saida)

    def test_import_com_erro_falha_sem_mexer_na_lista(self):
        self.sha1()
        r, saida = self.rodar(extra={"FAKE_IMPORT_FALHA": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::assina_mac.sh: nao importou o certificado", saida)
        self.assertEqual(self.sobrou_p12(), [])
        self.assertNotIn("list-keychains -d user -s", self.log_lista())

    def test_sucesso_limpa_p12_e_restaura_a_lista(self):
        self.sha1()
        r, saida = self.rodar()
        self.assertEqual(r.returncode, 0, saida)
        self.assertEqual(self.sobrou_p12(), [])
        linhas = [l for l in self.log_lista().splitlines() if l.startswith("security list-keychains -d user -s")]
        self.assertIn("assist-marca-", linhas[0])  # o chaveiro temporario entra na busca primeiro
        self.assertIn("keychain-db", linhas[0])
        self.assertEqual(linhas[-1], "security list-keychains -d user -s " + " ".join(CHAVEIRO_ANTIGO))
        self.assertIn("security delete-keychain", self.log_lista())

    def test_senha_nao_aparece_na_saida(self):
        self.sha1()
        for extra in ({}, {"FAKE_CODESIGN_FALHA": "1"}, {"FAKE_IMPORT_FALHA": "1"}):
            r, saida = self.rodar(extra=extra)
            self.assertNotIn(SENHA_P12, saida)
            self.assertNotIn(SENHA_P12, r.stdout + r.stderr)

    def bundle(self):
        """App com um executavel, uma dylib e um framework: os alvos que o script confere."""
        macos = os.path.join(self.app, "Contents", "MacOS")
        frameworks = os.path.join(self.app, "Contents", "Frameworks")
        os.makedirs(macos)
        os.makedirs(os.path.join(frameworks, "Interno.framework"))
        open(os.path.join(macos, "Teste"), "w").close()
        open(os.path.join(frameworks, "libinterna.dylib"), "w").close()
        return os.path.join(macos, "Teste"), os.path.join(frameworks, "libinterna.dylib")

    def test_app_limpo_passa_e_confere_entitlements(self):
        self.sha1()
        self.bundle()
        r, saida = self.rodar()
        self.assertEqual(r.returncode, 0, saida)
        self.assertIn("codesign -d --entitlements - ", self.log_lista())

    def test_get_task_allow_no_app_reprova(self):
        self.sha1()
        self.bundle()
        r, saida = self.rodar(extra={"FAKE_GTA_ALVO": self.app})
        self.assertEqual(r.returncode, 1, saida)
        self.assertIn("::error::assina_mac.sh:", saida)
        self.assertIn("get-task-allow", saida)

    def test_get_task_allow_so_num_executavel_interno_reprova(self):
        self.sha1()
        executavel, _ = self.bundle()
        r, saida = self.rodar(extra={"FAKE_GTA_ALVO": executavel})
        self.assertEqual(r.returncode, 1, saida)
        self.assertIn("get-task-allow", saida)
        self.assertIn(executavel, saida)

    def test_get_task_allow_so_numa_dylib_reprova(self):
        self.sha1()
        _, dylib = self.bundle()
        r, saida = self.rodar(extra={"FAKE_GTA_ALVO": dylib})
        self.assertEqual(r.returncode, 1, saida)
        self.assertIn("get-task-allow", saida)

    def test_assinatura_nao_preserva_metadados(self):
        self.sha1()
        self.bundle()
        self.rodar()
        for linha in self.log_lista().splitlines():
            if linha.startswith("codesign --force"):
                self.assertNotIn("--preserve-metadata", linha)

    def test_passo_do_workflow_chama_o_script_do_jeito_certo(self):
        with open(os.path.join(AQUI, "..", "workflows", "generator-macos.yml"), encoding="utf-8") as f:
            receita = f.read()
        # a copia da pasta .github/assist para $RUNNER_TEMP/assist vem antes do checkout, que troca a area de trabalho
        antes = receita.split("- name: Checkout source code")[0]
        self.assertIn('run: cp -r .github/assist "$RUNNER_TEMP/assist"', antes)
        passo = receita.split("- name: Assinar com o certificado da ASSIST")[1].split("- name: ")[0]
        self.assertIn('bash "$RUNNER_TEMP/assist/assina_mac.sh" "$TARGET_APP"', passo)
        self.assertIn("ASSIST_MAC_P12_BASE64: ${{ secrets.ASSIST_MAC_P12_BASE64 }}", passo)
        self.assertIn("ASSIST_MAC_P12_SENHA: ${{ secrets.ASSIST_MAC_P12_SENHA }}", passo)
        # um caminho so de assinatura: o passo roda sempre, sem if que o desligue
        self.assertNotIn("if:", passo)
        self.assertNotIn("Ad-hoc", passo)
        # o caminho antigo (rcodesign com MACOS_P12_BASE64) saiu de vez
        for antigo in ("MACOS_P12", "rcodesign", "--sign -", "apple-codesign"):
            self.assertNotIn(antigo, receita)

    def test_script_tem_sintaxe_valida(self):
        r = subprocess.run(["bash", "-n", self.SCRIPT_SH], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(shutil.which("shellcheck"), "precisa de shellcheck")
    def test_script_passa_no_shellcheck(self):
        r = subprocess.run(["shellcheck", self.SCRIPT_SH], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
