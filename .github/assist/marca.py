#!/usr/bin/env python3
"""Remendos da ASSIST sobre o codigo do RustDesk. Uso: python marca.py --raiz <pasta do RustDesk>

Tudo e calculado em memoria e so e gravado se TODAS as ancoras baterem. Cada arquivo gravado leva uma
linha de marca no fim; arquivo ja marcado e pulado (rodar de novo nao muda nada).
"""
import argparse
import os
import re
import sys

MARCA = "// ASSIST-MARCA: remendado por .github/assist/marca.py"

# Cores (card T02): acao e marcado E04E00; destaque C24100 (claro) e FF7A2F (escuro); neutro 5A5F66.
NEUTRO = "Color(0xFF5A5F66)"
DESTAQUE = "MyTheme.destaque(context)"


def t(velho, novo, vezes=1):
    """Troca literal com contagem esperada."""
    return ("texto", velho, novo, vezes)


def lang(chave, valor):
    """Troca so o valor de uma chave de traducao, qualquer que seja o valor atual."""
    return ("lang", chave, valor, 1)


# A1: sem isto o app se trocaria pelo RustDesk oficial.
COMMON_RS = [
    t(
        '#[tokio::main(flavor = "current_thread")]\n'
        "pub async fn do_check_software_update() -> hbb_common::ResultType<()> {\n",
        "#[allow(unreachable_code)]\n"
        '#[tokio::main(flavor = "current_thread")]\n'
        "pub async fn do_check_software_update() -> hbb_common::ResultType<()> {\n"
        "    return Ok(()); // ASSIST: app de marca propria nao se atualiza pelo RustDesk oficial\n",
    ),
    # quem responde por essa API muda o modo de aceite: o app que so recebe acesso nao fala com nenhuma
    t(
        "pub fn get_api_server(api: String, custom: String) -> String {\n",
        "pub fn get_api_server(api: String, custom: String) -> String {\n"
        "    // ASSIST: quem responde por essa API muda o modo de aceite; o app que so recebe acesso nao tem nenhuma\n"
        "    if config::is_incoming_only() {\n"
        '        return "".to_owned();\n'
        "    }\n",
    ),
]

# T03.5: sem queda para TCP. Ali o pedido (com o Authorization) seguia em claro se quem atende nao trocasse chave.
COMMON_RS.append(
    t(
        "fn can_fallback_to_raw_tcp(url: &str) -> bool {\n"
        "    !use_ws() && is_tcp_proxy_api_target(url)\n"
        "}\n",
        "fn can_fallback_to_raw_tcp(_url: &str) -> bool {\n"
        "    // ASSIST: a API so sai por HTTPS; a queda para TCP aceitava seguir sem cifra, com o Authorization\n"
        "    false\n"
        "}\n",
    )
)

# A2: copia baixada abre o instalado.
_ANCORA_QS = (
    "    #[cfg(windows)]\n"
    "    if !crate::platform::is_installed()\n"
    "        && args.is_empty()\n"
    "        && _is_quick_support\n"
)
CORE_MAIN_RS = [
    t(
        _ANCORA_QS,
        """    // ASSIST: quem ja tem o app instalado e abre de novo o arquivo baixado ficava sem senha ("Gerando ..."), porque o
    // servico so conversa com o programa da pasta dele. Abre o instalado, se ele nao for mais velho que este; mais velho,
    // fica esta janela, que oferece atualizar. Instalado por MSI abre sempre: o .exe se recusa a atualizar por cima de
    // MSI e a pessoa ficava numa janela sem senha; quem instala por MSI atualiza por MSI. So no app que recebe acesso:
    // no do tecnico, a copia mais nova que o MSI instalado continua abrindo sozinha.
    #[cfg(all(windows, feature = "flutter"))]
    {
        // a guarda e lida uma vez e apagada, para nao passar aos filhos do instalado
        let ja_abriu = std::env::var_os("ASSIST_ABRIU_INSTALADO").is_some();
        std::env::remove_var("ASSIST_ABRIU_INSTALADO");
        if args.is_empty()
            && !click_setup
            && !_is_elevate
            && !_is_run_as_system
            && !std::env::args().any(|a| a == "--noinstall")
            && !ja_abriu
            && crate::platform::is_installed()
            && !crate::platform::is_cur_exe_the_installed()
            && (!crate::ui_interface::is_installed_lower_version()
                || (config::is_incoming_only()
                    && crate::platform::is_msi_installed().unwrap_or(false)))
        {
            let (_, _, _, exe) = crate::platform::windows::get_install_info();
            let mut cmd = std::process::Command::new(&exe);
            cmd.env_remove(crate::common::PORTABLE_APPNAME_RUNTIME_ENV_KEY)
                .env("ASSIST_ABRIU_INSTALADO", "1")
                .env(crate::platform::SET_FOREGROUND_WINDOW, "1");
            match cmd.spawn() {
                Ok(child) => {
                    // como o run_me: deixa a janela do instalado vir para a frente
                    unsafe { winapi::um::winuser::AllowSetForegroundWindow(child.id() as u32) };
                    return None;
                }
                Err(err) => log::error!("nao abriu o instalado: {err}"),
            }
        }
    }
"""
        + _ANCORA_QS,
    ),
]

# A senha temporaria so troca quando o aplicativo ou a maquina reinicia (e apos 10 erros ou pelo botao).
CONEXAO_RS = [
    t(
        "        // One-time means gone once it has let a peer in, not once that peer\n"
        "        // leaves. This session's later logins come in on the password the\n"
        "        // session remembers, so they are not affected.\n"
        "        password::update_temporary_password();\n",
        "        // ASSIST: a senha nao troca no aceite; vale ate fechar o Suporte ou reiniciar a maquina\n",
    ),
]

# A senha do Suporte tambem troca quando ele sai e quando abre: no instalado ela vive no servico, que segue rodando.
# Saidas: janela fechada (onActiveWindowChanged) e, no Mac, Cmd+Q ou Dock > Encerrar, que chamam terminate: direto.
SENHA_AO_FECHAR = [
    t(
        "Future<void> onActiveWindowChanged() async {\n",
        "// ASSIST: pede outra senha ao servico, so no Suporte. Erro ou demora nao podem segurar a janela.\n"
        "Future<void> assistNovaSenha() async {\n"
        "  if (!bind.isIncomingOnly()) return;\n"
        "  try {\n"
        "    await bind\n"
        "        .mainUpdateTemporaryPassword()\n"
        "        .timeout(const Duration(seconds: 3));\n"
        "  } catch (err) {\n"
        '    debugPrint("$err");\n'
        "  }\n"
        "}\n"
        "\n"
        "// ASSIST: fechar a janela pode acabar em terminate: (Mac); uma troca so para as duas saidas\n"
        "Future<void>? _assistNaSaida;\n"
        "Future<void> assistNovaSenhaAoSair() => _assistNaSaida ??= assistNovaSenha();\n"
        "\n"
        "Future<void> onActiveWindowChanged() async {\n",
    ),
    t(
        "  if (rustDeskWinManager.getActiveWindows().isEmpty) {\n"
        "    // close all sub windows\n",
        "  if (rustDeskWinManager.getActiveWindows().isEmpty) {\n"
        "    await assistNovaSenhaAoSair(); // ASSIST\n"
        "    // close all sub windows\n",
    ),
]

# runMainApp so roda no processo da janela principal, uma vez. A troca da abertura cobre processo morto, travamento e
# fim de sessao, e vem antes de mainCheckConnectStatus, para a tela nunca ler a senha velha.
SENHA_AO_ABRIR = [
    t("import 'dart:io';\n", "import 'dart:io';\nimport 'dart:ui' show AppExitResponse;\n"),
    t(
        "  checkUpdate();\n"
        "  // trigger connection status updater\n",
        "  checkUpdate();\n"
        "  // ASSIST: Cmd+Q e Dock > Encerrar nao passam pelo fechamento da janela (o binding guarda o ouvinte)\n"
        "  if (bind.isIncomingOnly()) {\n"
        "    AppLifecycleListener(onExitRequested: () async {\n"
        "      await assistNovaSenhaAoSair();\n"
        "      return AppExitResponse.exit;\n"
        "    });\n"
        "  }\n"
        "  await assistNovaSenha(); // ASSIST: cada abertura do Suporte gera outra senha\n"
        "  // trigger connection status updater\n",
    ),
]

# O botao Sair da tela principal encerra direto (exit no Windows, pop no Linux), sem onActiveWindowChanged.
SENHA_NO_BOTAO_SAIR = [
    t(
        "          onPressed: () {\n"
        "            SystemNavigator.pop(); // Close the application\n",
        "          onPressed: () async {\n"
        "            await assistNovaSenhaAoSair(); // ASSIST: este botao sai sem passar pelo fechamento da janela\n"
        "            SystemNavigator.pop(); // Close the application\n",
    ),
]

# A troca da senha e confirmada: o servico confere o PID de quem pediu, e o programa que sai nao pode morrer antes.
IPC_RS = [
    t(
        "pub fn update_temporary_password() -> ResultType<()> {\n"
        "    set_config(\"temporary-password\", \"\".to_owned())\n"
        "}\n",
        "// ASSIST: espera a confirmacao. O servico confere o PID de quem pede ao aceitar a conexao; o programa que esta saindo\n"
        "// morria antes e o pedido era recusado sem aviso. A conexao atende em ordem: a resposta vem depois da troca.\n"
        "#[tokio::main(flavor = \"current_thread\")]\n"
        "pub async fn update_temporary_password() -> ResultType<()> {\n"
        "    const TIMEOUT_MS: u64 = 1_000;\n"
        "    let mut c = connect(TIMEOUT_MS, \"\").await?;\n"
        "    let name = \"temporary-password\".to_owned();\n"
        "    c.send(&Data::Config((name.clone(), Some(\"\".to_owned()))))\n"
        "        .await?;\n"
        "    c.send(&Data::Config((name.clone(), None))).await?;\n"
        "    // a resposta traz a senha nova: nao registrar nem devolver\n"
        "    match c.next_timeout(TIMEOUT_MS).await? {\n"
        "        Some(Data::Config((name2, Some(_)))) if name2 == name => Ok(()),\n"
        "        _ => bail!(\"temporary password update not confirmed\"),\n"
        "    }\n"
        "}\n",
    ),
]

# A6: login do tecnico nao pode travar a conexao. A outra leitura de access_token fica.
SESSION_RS = [
    t(
        '    let token = LocalConfig::get_option("access_token");\n    let key = crate::get_key(false).await;\n',
        "    // ASSIST: com login, o app espera 18 s por uma troca de chave que o hbbs aberto nunca inicia\n"
        "    // (client.rs: legacy_secure e secure_tcp) e a conexao falha; o login serve so para o catalogo.\n"
        "    let token = String::new(); // ASSIST: nao mandar o token do login na conexao\n"
        "    let key = crate::get_key(false).await;\n",
    ),
]

# Instalacao antiga + copia baixada: a copia nao fala com o servico da versao anterior, entao a senha nunca chega
# e o rodape culpava a conexao. As telas passam a dizer que falta atualizar.
_FIM_LANG = "    ].iter().cloned().collect();\n"


def chaves(senha, espera):
    """Acrescenta as chaves proprias no fim do mapa de um idioma."""
    return t(
        _FIM_LANG,
        '        ("assist-update-to-see-password", "%s"),\n'
        '        ("assist-waiting-update", "%s"),\n' % (senha, espera) + _FIM_LANG,
    )


def chave_nova(chave, valor):
    """Acrescenta uma chave de traducao nova no fim do mapa do idioma (mesmo ponto que chaves())."""
    return t(_FIM_LANG, '        ("%s", "%s"),\n' % (chave, valor) + _FIM_LANG)


_PT_ANTIGA = "Há uma versão antiga instalada neste computador. Atualize para continuar."
_PT_CHAVES = ("Atualize abaixo para ver a senha", "Esperando a atualização")
AVISOS = {
    "src/lang/pt_BR.rs": [lang("Your installation is lower version.", _PT_ANTIGA), chaves(*_PT_CHAVES)],
    "src/lang/pt_PT.rs": [lang("Your installation is lower version.", _PT_ANTIGA), chaves(*_PT_CHAVES)],
    "src/lang/en.rs": [chaves("Update below to see the password", "Waiting for the update")],
    "src/lang/es.rs": [chaves("Actualice abajo para ver la contraseña", "Esperando la actualización")],
}

# Mac: o icone da barra de menus e o desenho "template" que a receita grava em Resources (o icone do app tem placa
# opaca e virava um bloco). So o caminho dentro do cfg(target_os = "macos"): Windows e Linux nao mudam.
TRAY_RS = [
    t(
        '    #[cfg(target_os = "macos")]\n'
        '    let path = path.join("../Frameworks/App.framework/Resources/flutter_assets/assets/icon.png");\n',
        '    #[cfg(target_os = "macos")]\n'
        '    let path = path.join("../Resources/mac-tray.png");\n',
    ),
]

# A3: textos da janela de senha do tecnico.
_SENHA = "verify_rustdesk_password_tip"
_DE_NOVO = "Do you want to enter again?"
_PT_SENHA = "Digite a senha que aparece na tela do cliente"
_PT_DE_NOVO = "Confira com o cliente a senha que está na tela dele agora e tente de novo."
LANGS = {
    "src/lang/pt_BR.rs": [lang(_SENHA, _PT_SENHA), lang(_DE_NOVO, _PT_DE_NOVO)],
    "src/lang/pt_PT.rs": [lang(_SENHA, _PT_SENHA), lang(_DE_NOVO, _PT_DE_NOVO)],
    "src/lang/en.rs": [lang(_SENHA, "Enter the password shown on the customer's screen")],
    "src/lang/es.rs": [
        lang(_SENHA, "Escriba la contraseña que aparece en la pantalla del cliente"),
        lang(
            _DE_NOVO,
            "Confirma con el cliente la contraseña que aparece ahora en su pantalla e inténtalo de nuevo.",
        ),
    ],
}

# Rotulo da senha na tela do cliente: deixou de ser de uso unico.
_ROTULO = "One-time Password"
ROTULOS = {
    "src/lang/pt_BR.rs": [lang(_ROTULO, "Senha temporária")],
    "src/lang/pt_PT.rs": [lang(_ROTULO, "Senha temporária")],
    "src/lang/es.rs": [lang(_ROTULO, "Contraseña temporal")],
    "src/lang/en.rs": [lang(_ROTULO, "Temporary password")],
}

# A4: cores.
_LIB = "flutter/lib/"
CORES = {
    _LIB + "common.dart": [
        t("accent = Color(0xFF0071FF);", "accent = Color(0xFFE04E00);"),
        t("accent50 = Color(0x770071FF);", "accent50 = Color(0x77E04E00);"),
        t("accent80 = Color(0xAA0071FF);", "accent80 = Color(0xAAE04E00);"),
        t("idColor = Color(0xFF00B6F0);", "idColor = Color(0xFFC24100);"),
        t("button = Color(0xFF2C8CFF);", "button = Color(0xFF5A5F66);"),
        t(
            "  static const Color hoverBorder = Color(0xFF999999);\n",
            "  static const Color hoverBorder = Color(0xFF999999);\n"
            "\n"
            "  // ASSIST: texto e icone de destaque sobre a superficie da tela\n"
            "  static Color destaque(BuildContext context) =>\n"
            "      Theme.of(context).brightness == Brightness.dark\n"
            "          ? const Color(0xFFFF7A2F)\n"
            "          : const Color(0xFFC24100);\n",
        ),
        t(
            "labelLarge: TextStyle(fontSize: 16.0, color: MyTheme.accent80)),",
            "labelLarge: TextStyle(fontSize: 16.0, color: Color(0xFFC24100))),",
        ),
        t(
            "        fontWeight: FontWeight.bold,\n        color: accent80,\n",
            "        fontWeight: FontWeight.bold,\n        color: Color(0xFFFF7A2F),\n",
        ),
        t(
            "primary: Colors.blue, secondary: accent, background: grayBg),",
            "primary: accent, secondary: accent, background: grayBg),",
        ),
        t(
            "    colorScheme: ColorScheme.dark(\n      primary: Colors.blue,\n",
            "    colorScheme: ColorScheme.dark(\n      primary: Color(0xFFF06000),\n      onPrimary: Colors.white,\n",
        ),
        t(
            "style: const TextStyle(\n                                          color: MyTheme.accent)))))",
            "style: TextStyle(\n                                          color: MyTheme.destaque(context))))))",
        ),
        t(
            "      style: const TextStyle(\n        color: Colors.blue,\n        decoration: TextDecoration.underline,\n",
            "      style: TextStyle(\n"
            "        color: Get.isDarkMode\n"
            "            ? const Color(0xFFFF7A2F)\n"
            "            : const Color(0xFFC24100),\n"
            "        decoration: TextDecoration.underline,\n",
        ),
        t("return Color(0xFFAD448E);", "return MyTheme.accent;"),
        t("  return Color(0xFF2C8CFF);\n", "  return MyTheme.accent;\n"),
        t("style: TextStyle(color: MyTheme.accent),", "style: TextStyle(color: MyTheme.destaque(context)),"),
    ],
    _LIB + "common/widgets/address_book.dart": [
        t("color: MyTheme.lightTheme.primaryColor)", "color: " + DESTAQUE + ")"),
    ],
    # aviso da lista de enderecos (texto branco do BotToast por cima)
    _LIB + "models/ab_model.dart": [t("contentColor: Colors.lightBlue,", "contentColor: MyTheme.button,")],
    _LIB + "common/widgets/chat_page.dart": [
        t("color: MyTheme.accent)\n                      .marginOnly(right: 6),",
          "color: MyTheme.destaque(context))\n                      .marginOnly(right: 6),"),
        t("color: MyTheme.accent,\n                        icon: Icons.send_rounded,",
          "color: MyTheme.destaque(context),\n                        icon: Icons.send_rounded,"),
        t("Colors.blueGrey,", NEUTRO + ","),
    ],
    _LIB + "common/widgets/custom_password.dart": [t("return Colors.blue;", "return Colors.orange;")],
    _LIB + "common/widgets/dialog.dart": [
        # olhinho da senha: primaryColor do tema claro e o azul padrao do Flutter
        t("color: MyTheme.lightTheme.primaryColor)", "color: " + DESTAQUE + ")", 2),
        t("Color.fromARGB(255, 198, 86, 157)),", NEUTRO + "),"),
        t("Color.fromARGB(255, 247, 205, 232));", "Color(0xFFECECEC));"),
        t("Icon(Icons.password_rounded, color: MyTheme.accent)", "Icon(Icons.password_rounded, color: " + DESTAQUE + ")", 2),
        t("Icon(Icons.edit_rounded, color: MyTheme.accent)", "Icon(Icons.edit_rounded, color: " + DESTAQUE + ")"),
        t("Icon(IconFont.addressBook, color: MyTheme.accent)", "Icon(IconFont.addressBook, color: " + DESTAQUE + ")"),
        t("Icon(Icons.key, color: MyTheme.accent)", "Icon(Icons.key, color: " + DESTAQUE + ")"),
    ],
    _LIB + "common/widgets/my_group.dart": [
        t("color: MyTheme.accent, size: 19),", "color: " + DESTAQUE + ", size: 19),"),
    ],
    _LIB + "common/widgets/oidc_auth_status.dart": [
        t("? Colors.blue.shade300\n        : Colors.blue.shade800;",
          "? const Color(0xFFFF7A2F)\n        : const Color(0xFFC24100);"),
    ],
    _LIB + "common/widgets/toolbar.dart": [
        t("foregroundColor: Colors.blue,", "foregroundColor: " + DESTAQUE + ","),
        t("                  color: MyTheme.accent),\n", "                  color: " + DESTAQUE + "),\n"),
    ],
    _LIB + "desktop/pages/desktop_home_page.dart": [
        t("const borderColor = Color(0xFF2F65BA);", "const borderColor = Color(0xFF5A5F66);"),
        # barra fina ao lado do ID e da senha
        t("decoration: const BoxDecoration(color: MyTheme.accent),",
          "decoration: const BoxDecoration(color: Color(0xFFF06000)),"),
        t("decoration: BoxDecoration(color: MyTheme.accent),",
          "decoration: BoxDecoration(color: Color(0xFFF06000)),"),
        t("Icon(Icons.key, color: MyTheme.accent)", "Icon(Icons.key, color: " + DESTAQUE + ")"),
        t("Color.fromARGB(255, 198, 86, 157)),", NEUTRO + "),"),
        t("Color.fromARGB(255, 247, 205, 232));", "Color(0xFFECECEC));"),
    ],
    _LIB + "desktop/pages/desktop_setting_page.dart": [
        t("const Color _accentColor = MyTheme.accent;\n", ""),
        # titulo do menu lateral: cor normal de texto do tema, em negrito
        t("      style: const TextStyle(\n        color: _accentColor,\n"
          "        fontSize: _kTitleFontSize,\n        fontWeight: FontWeight.w400,\n",
          "      style: TextStyle(\n        color: Theme.of(context).textTheme.titleLarge?.color,\n"
          "        fontSize: _kTitleFontSize,\n        fontWeight: FontWeight.bold,\n"),
        t("color: selected ? _accentColor : null", "color: selected ? " + DESTAQUE + " : null", 3),
        t("leading: Icon(icon, color: _accentColor),", "leading: Icon(icon, color: " + DESTAQUE + "),"),
        # faixa da tela Sobre
        t("decoration: const BoxDecoration(color: Color(0xFF2c8cff)),",
          "decoration: const BoxDecoration(color: Color(0xFF5A5F66)),"),
    ],
    _LIB + "desktop/pages/file_manager_page.dart": [
        t("colorFilter: svgColor(MyTheme.accent)),", "colorFilter: svgColor(" + DESTAQUE + ")),"),
        # linha marcada continua com a cor de "marcado"
        t("? MyTheme.button\n                      : Theme.of(context).cardColor,",
          "? MyTheme.accent\n                      : Theme.of(context).cardColor,"),
        t("color: MyTheme.button,\n                          width: 1.0,",
          "color: MyTheme.accent,\n                          width: 1.0,"),
    ],
    _LIB + "desktop/pages/server_page.dart": [
        # janela de aceite sem instalar (card T07): sai o botao verde "Accept and Elevate"; o aviso fica acima
        t(
            "        Offstage(\n"
            "          offstage: !showElevation || !showAccept,\n"
            "          child: buildButton(context, color: Colors.green[700], onClick: () {\n"
            "            handleAccept(context);\n"
            "            handleElevate(context);\n"
            "            windowManager.minimize();\n"
            "          },\n"
            "              text: 'Accept and Elevate',\n"
            "              icon: Icon(\n"
            "                Icons.security_rounded,\n"
            "                color: Colors.white,\n"
            "                size: 14,\n"
            "              ),\n"
            "              textColor: Colors.white,\n"
            "              tooltip: 'accept_and_elevate_btn_tooltip'),\n"
            "        ),\n",
            "        // ASSIST: sem o botao verde; o aviso fica acima dos botoes e explica a confirmacao do Windows\n"
            "        if (showElevation && showAccept)\n"
            "          Padding(\n"
            "            padding: const EdgeInsets.only(bottom: 8),\n"
            "            child: Text(\n"
            "              translate('After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer.'),\n"
            "              textAlign: TextAlign.center,\n"
            "              style: Theme.of(context).textTheme.bodyMedium?.copyWith(fontSize: 12),\n"
            "            ),\n"
            "          ),\n",
        ),
        # o Aceitar eleva sozinho quando a janela oferece elevacao (Windows, sem instalar, com senha de admin)
        t(
            "                        handleAccept(context);\n"
            "                        windowManager.minimize();\n",
            "                        handleAccept(context);\n"
            "                        // ASSIST: sem instalar, o Aceitar ja pede a elevacao (confirmacao do Windows)\n"
            "                        if (showElevation) handleElevate(context);\n"
            "                        windowManager.minimize();\n",
        ),
        # quadrado da inicial do tecnico: a cor sorteada pelo nome caia em azul
        t("color: str2color(client.name),", "color: MyTheme.accent,"),
        # cabecalho da janela de aceite: cor lisa
        t(
            "        gradient: LinearGradient(\n"
            "          begin: Alignment.topRight,\n"
            "          end: Alignment.bottomLeft,\n"
            "          colors: [\n"
            "            Color(0xff00bfe1),\n"
            "            Color(0xff0071ff),\n"
            "          ],\n"
            "        ),\n",
            "        color: Color(0xFF5A5F66),\n",
        ),
        t("color: Colors.purple,", "color: MyTheme.button,"),
    ],
    _LIB + "desktop/widgets/button.dart": [
        # botao cheio e acao principal
        t(": MyTheme.button),\n", ": MyTheme.accent),\n", 4),
    ],
    _LIB + "desktop/widgets/remote_toolbar.dart": [
        t("Colors.blueAccent;", "MyTheme.accent;"),
        # icones pequenos de mover, tela cheia, minimizar e recolher
        t("color: MyTheme.color(context).drag_indicator,", "color: MyTheme.accent,"),
        t("      padding: MaterialStateProperty.all(EdgeInsets.zero),\n    );\n    final isFullscreen",
          "      padding: MaterialStateProperty.all(EdgeInsets.zero),\n"
          "      foregroundColor: const WidgetStatePropertyAll(MyTheme.accent),\n"
          "    );\n    final isFullscreen"),
        # barra da sessao laranja (icone branco); encerrar em vermelho escuro para nao se confundir
        t("static const Color blueColor = MyTheme.button;", "static const Color blueColor = MyTheme.accent;"),
        t("static const Color hoverBlueColor = MyTheme.accent;", "static const Color hoverBlueColor = Color(0xFFC24100);"),
        t("static const Color redColor = Colors.redAccent;", "static const Color redColor = Color(0xFFB42318);"),
        t("static const Color hoverRedColor = Colors.red;", "static const Color hoverRedColor = Color(0xFF8F1C13);"),
        t("{Color hoverColor = _ToolbarTheme.blueColor}) {", "{Color hoverColor = _ToolbarTheme.hoverBlueColor}) {"),
    ],
    # marca de selecao dos menus das abas (commonColor)
    _LIB + "desktop/pages/remote_tab_page.dart": [
        t("static const Color blueColor = MyTheme.button;", "static const Color blueColor = MyTheme.accent;"),
    ],
    _LIB + "desktop/pages/view_camera_tab_page.dart": [
        t("static const Color blueColor = MyTheme.button;", "static const Color blueColor = MyTheme.accent;"),
    ],
    _LIB + "desktop/widgets/tabbar_widget.dart": [
        t("      selectedTabIconColor: MyTheme.accent,\n      unSelectedTabIconColor: Color.fromARGB(255, 162, 203, 241),",
          "      selectedTabIconColor: Color(0xFFC24100),\n      unSelectedTabIconColor: Color.fromARGB(255, 154, 160, 166),"),
        t("      selectedTabIconColor: MyTheme.accent,\n      unSelectedTabIconColor: Color.fromARGB(255, 30, 65, 98),",
          "      selectedTabIconColor: Color(0xFFFF7A2F),\n      unSelectedTabIconColor: Color(0xFF5A5F66),"),
    ],
    _LIB + "desktop/widgets/titlebar_widget.dart": [
        t("sidebarColor = Color(0xFF0C6AF6);", "sidebarColor = Color(0xFF5A5F66);"),
        t("backgroundStartColor = Color(0xFF0583EA);", "backgroundStartColor = Color(0xFF5A5F66);"),
        t("backgroundEndColor = Color(0xFF0697EA);", "backgroundEndColor = Color(0xFF5A5F66);"),
    ],
    _LIB + "desktop/widgets/update_progress.dart": [
        t("AlwaysStoppedAnimation<Color>(Colors.blue),", "AlwaysStoppedAnimation<Color>(MyTheme.accent),"),
    ],
}


TELAS = {
    _LIB + "common.dart": [
        t(
            "  return bool.hasEnvironment(kEnvPortableExecutable);\n}\n",
            "  return bool.hasEnvironment(kEnvPortableExecutable);\n}\n"
            "\n"
            "// ASSIST: instalado no Windows em versao anterior a esta copia (so le o registro)\n"
            "bool isInstalledOutdated() =>\n"
            "    isWindows &&\n"
            "    bind.mainIsInstalled() &&\n"
            "    bind.mainIsInstalledLowerVersion();\n",
        ),
    ],
    _LIB + "desktop/pages/desktop_home_page.dart": [
        t(
            "  buildPasswordBoard2(BuildContext context, ServerModel model) {\n",
            "  // ASSIST: com a instalacao antiga a senha nunca chega; no lugar dela vai o aviso\n"
            "  Widget _passwordUnlessOutdated(Widget password) {\n"
            "    // so esconde com as duas coisas: instalacao antiga e senha que nao chegou\n"
            "    if (!isInstalledOutdated() ||\n"
            "        gFFI.serverModel.serverPasswd.text != translate('Generating ...')) {\n"
            "      return password;\n"
            "    }\n"
            "    return SizedBox(\n"
            "      height: 34,\n"
            "      child: Align(\n"
            "        alignment: Alignment.centerLeft,\n"
            "        child: Text(\n"
            "            // sem o servico registrado, o cartao abaixo e o de instalar o servico, nao o de atualizar\n"
            "            translate(bind.mainIsInstalledDaemon(prompt: false)\n"
            "                ? 'assist-update-to-see-password'\n"
            "                : 'assist-follow-to-see-password'),\n"
            "            maxLines: 2, style: TextStyle(fontSize: 15, height: 1.1)),\n"
            "      ),\n"
            "    );\n"
            "  }\n"
            "\n"
            "  buildPasswordBoard2(BuildContext context, ServerModel model) {\n",
        ),
        # o campo, o duplo clique que copia e os dois icones saem juntos
        t(
            "                  Row(\n"
            "                    children: [\n"
            "                      Expanded(\n"
            "                        child: GestureDetector(\n",
            "                  _passwordUnlessOutdated(Row(\n"
            "                    children: [\n"
            "                      Expanded(\n"
            "                        child: GestureDetector(\n",
        ),
        t(
            "                          onHover: (value) => editHover.value = value,\n"
            "                        ),\n"
            "                    ],\n"
            "                  ),\n",
            "                          onHover: (value) => editHover.value = value,\n"
            "                        ),\n"
            "                    ],\n"
            "                  )),\n",
        ),
        # gerar outra e editar quase sumiam no modo claro
        t(": Color(0xFFDDDDDD),", ": Color(0xFF8A8F96),", 2),
    ],
    _LIB + "desktop/pages/connection_page.dart": [
        t(
            '                  ? translate("not_ready_status")\n',
            "                  ? translate(isInstalledOutdated()\n"
            "                      // sem o servico registrado o cartao e o de instalar, nao o de atualizar\n"
            "                      ? (bind.mainIsInstalledDaemon(prompt: false)\n"
            '                          ? "assist-waiting-update"\n'
            '                          : "Service is not running")\n'
            '                      : "not_ready_status")\n',
        ),
    ],
}


# T03.7: a lista do tecnico nao guarda senha e o "console web" abre a pagina dos clientes.
LISTA = {
    _LIB + "common/widgets/address_book.dart": [
        t(
            "                if (isCurrentAbShared)\n                  row(\n",
            "                if (false && isCurrentAbShared) // ASSIST: a lista nao guarda senha\n                  row(\n",
        ),
        t(
            "      if (!gFFI.abModel.legacyMode.value && canWrite)\n"
            '        getEntry(translate("ab_web_console_tip"), () async {\n'
            "          final url = await bind.mainGetApiServer();\n"
            "          if (await canLaunchUrlString(url)) {\n"
            "            launchUrlString(url);\n"
            "          }\n"
            "        }),\n",
            "",
        ),
        t(
            "      if (!gFFI.abModel.legacyMode.value && canWrite)\n"
            "        MenuEntryDivider<String>(),\n",
            "",
        ),
        t(
            "            if (!gFFI.abModel.current.isPersonal())\n"
            "              Row(children: [\n"
            "                Icon(Icons.info, color: Colors.amber).marginOnly(right: 4),\n"
            "                Text(\n"
            "                  translate('share_warning_tip'),\n"
            "                  style: TextStyle(fontSize: 12),\n"
            "                )\n"
            "              ]).marginSymmetric(vertical: 10),\n",
            "",
        ),
    ],
    _LIB + "common/widgets/peer_tab_page.dart": [
        t(
            "  bool _showWebConsole(PeerTabModel model) =>\n",
            "  bool _showWebConsole(PeerTabModel model) =>\n      false && // ASSIST: sem console web\n",
        ),
    ],
    _LIB + "common/widgets/peer_card.dart": [
        t(
            "      if (!gFFI.abModel.current.isPersonal()) {\n"
            "        menuItems.add(_changeSharedAbPassword());\n"
            "      }\n",
            "",
        ),
    ],
    "src/lang/pt_BR.rs": [lang("My address book", "Todas as máquinas")],
}

# T03.8: o resumo da senha lembrada nao vai para a lista (o Seven jogava fora).
RESUMO = {
    _LIB + "common/widgets/peer_card.dart": [
        t(
            "      if (gFFI.abModel.current.isPersonal() && peer.hash.isNotEmpty) {\n",
            "      if (gFFI.abModel.current.isPersonal() &&\n"
            "          await bind.mainPeerHasPassword(id: peer.id)) {\n",
        ),
    ],
    _LIB + "models/ab_model.dart": [
        t(
            "        peers.map((e) => e.toCustomJson(includingHash: true)).toList();\n",
            "        peers.map((e) => e.toCustomJson(includingHash: false)).toList(); // ASSIST\n",
        ),
        t(
            "      if (personal && r.hash.isNotEmpty && p.hash != r.hash) {\n"
            "        p.hash = r.hash;\n"
            "        map['hash'] = r.hash;\n"
            "        saveCache = true;\n"
            "      }\n",
            "",
        ),
        t(
            "    if (!personal) return false;\n    if (!peers.any((e) => e.id == id)) return true;\n",
            "    if (!personal) return false;\n    if (!peers.any((e) => e.id == id)) return true;\n"
            "    if (hash.isNotEmpty) return true; // ASSIST: so o esquecimento (vazio) vai para a lista\n",
        ),
        t(
            "        if (personal) {\n          removePassword(p);\n",
            "        if (personal) {\n          removePassword(p);\n          removeHash(p); // ASSIST\n",
        ),
    ],
}

# T03.2: frase neutra para quando o cartao na tela e o de instalar o servico.
SERVICO = {
    "src/lang/%s.rs" % idioma: [t(_FIM_LANG, '        ("assist-follow-to-see-password", "%s"),\n' % frase + _FIM_LANG)]
    for idioma, frase in (
        ("pt_BR", "Siga o aviso abaixo para ver a senha"),
        ("pt_PT", "Siga o aviso abaixo para ver a senha"),
        ("en", "Follow the notice below to see the password"),
        ("es", "Siga el aviso de abajo para ver la contraseña"),
    )
}

# No Linux o servico religa o --server ao fim do atendimento e de hora em hora, e cada religada sorteia outra senha.
# No Suporte, com a janela aberta, essas duas esperam; troca de sessao e --server morto continuam iguais.
LINUX_RS = [
    t(
        "fn should_start_server(\n",
        "// ASSIST: janela principal = processo do nosso executavel sem argumento \"--\" (--server, --tray, --cm nao sao ela);\n"
        "// --no-server conta: e a janela que o proprio aplicativo reabre. So a do usuario da sessao (sem uid, qualquer uma)\n"
        "fn assist_main_window_open(uid: &str) -> bool {\n"
        "    let exe = std::env::current_exe().unwrap_or_default();\n"
        "    let Some(name) = exe.file_name() else {\n"
        "        return false;\n"
        "    };\n"
        "    any_process(uid.parse().ok(), \"cmdline\", |cmdline| {\n"
        "        let mut args = cmdline.split_whitespace();\n"
        "        args.next()\n"
        "            .map_or(false, |a| Path::new(a).file_name() == Some(name))\n"
        "            && !args.any(|a| a.starts_with(\"--\") && a != \"--no-server\")\n"
        "    })\n"
        "}\n"
        "\n"
        "fn should_start_server(\n",
    ),
    t(
        "    if !should_kill\n"
        "        && !cm\n"
        "        && ((*cm0 && last_restart.elapsed().as_secs() > 60)\n"
        "            || last_restart.elapsed().as_secs() > 3600)\n"
        "    {\n",
        "    let restart_due = !should_kill\n"
        "        && !cm\n"
        "        && ((*cm0 && last_restart.elapsed().as_secs() > 60)\n"
        "            || last_restart.elapsed().as_secs() > 3600);\n"
        "    // ASSIST: religar troca a senha; no Suporte com a janela aberta, a religada espera a janela fechar\n"
        "    let held = restart_due && hbb_common::config::is_incoming_only() && assist_main_window_open(&desktop.uid);\n"
        "    if restart_due && !held {\n",
    ),
    t(
        "    *cm0 = cm;\n"
        "    start_new\n",
        "    // ASSIST: religada adiada continua pendente\n"
        "    if !held {\n"
        "        *cm0 = cm;\n"
        "    }\n"
        "    start_new\n",
    ),
]

# ASSIST (Mac, so o app que controla): a fonte 1 captura o teclado pelo tap de Acessibilidade, que o macOS so libera com
# essa permissao. Sem ela o app caia na fonte 2 (modo mapa), que ficava gravada para sempre.
_CONTROLE_PT = (
    "Para o controle funcionar, libere o RustDesk na lista que vai abrir: clique em + e escolha o app. "
    "Se ele já estiver lá, remova com − e adicione de novo."
)
_CONTROLE_EN = (
    "For remote control to work, allow RustDesk in the list that opens: click + and choose the app. "
    "If it is already there, remove it with − and add it again."
)
_CONTROLE_ES = (
    "Para que el control funcione, permita RustDesk en la lista que se abrirá: haga clic en + y elija la app. "
    "Si ya está ahí, quítela con − y añádala de nuevo."
)
_AVISO_MAC = (
    "Falta uma permissão do Mac. O teclado funciona, mas símbolos e acentos podem sair trocados. "
    "Libere na tela inicial do ASSIST-Tecnico e abra o app de novo."
)

# Cartao de Permissoes: o app que so controla tambem mostra a permissao de controle, que o tap de teclado exige.
HOME_CARTAO = [
    t(
        "      } else if (!isOutgoingOnly && !bind.mainIsProcessTrusted(prompt: false)) {\n"
        '        return buildInstallCard("Permissions", "config_acc", "Configure",\n'
        "            () async {\n"
        "          bind.mainIsProcessTrusted(prompt: true);\n",
        "      } else if (!bind.mainIsProcessTrusted(prompt: false)) {\n"
        "        // ASSIST: o app que so controla tambem precisa desta permissao; sem ela o teclado nao passa\n"
        '        return buildInstallCard("Permissions", "config_acc", "Configure",\n'
        "            () async {\n"
        "          bind.mainIsProcessTrusted(prompt: true);\n"
        "          // ASSIST: abre a lista direto, como o cartao da Gravacao de Tela (o macOS pede so uma vez)\n"
        "          launchUrl(Uri.parse(\n"
        "              'x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility'));\n",
    ),
]

# Barra da sessao: no Mac, o modo escolhido vale por computador remoto (so com a fonte 2 fora de uso: a fonte 2
# nao mostra a escolha, que e so o modo mapa). A fonte 1 sem a permissao, ou uma fonte 2 nao escolhida, avisa.
TOOLBAR_DART = [
    t(
        "        if (value == null) return;\n"
        "        await bind.sessionSetKeyboardMode(\n",
        "        if (value == null) return;\n"
        "        // ASSIST: no Mac a escolha fica salva para este computador remoto; sem ela, vale o modo traduzido\n"
        "        if (isMacOS && !isInputSourceFlutter) {\n"
        "          await bind.sessionPeerOption(\n"
        "              sessionId: ffi.sessionId, name: 'assist-modo-escolhido', value: value);\n"
        "        }\n"
        "        await bind.sessionSetKeyboardMode(\n",
    ),
    t(
        "                  await stateGlobal.setInputSource(ffi.sessionId, v);\n",
        "                  await stateGlobal.setInputSource(ffi.sessionId, v);\n"
        "                  // ASSIST: se a fonte que ficou em uso nao e a escolhida, o aviso diz o que falta\n"
        "                  if (isMacOS) {\n"
        "                    stateGlobal.getInputSource(force: true);\n"
        "                    assistAvisarTecladoMac(pediuFonte1: v == 'Input source 1');\n"
        "                  }\n",
    ),
]

# Janela remota: avalia o aviso depois de reler a fonte; a permissao dada com a janela aberta vale sem reabrir.
REMOTE_DART = [
    t(
        "    if (isMacOS) stateGlobal.getInputSource(force: true);\n",
        "    if (isMacOS) {\n"
        "      // ASSIST: a permissao dada com a janela aberta vale sem reabrir: reavalia a fonte antes de ler\n"
        "      final antes = stateGlobal.getInputSource();\n"
        "      bind.mainInitInputSource();\n"
        "      stateGlobal.getInputSource(force: true);\n"
        "      // ASSIST: so na mudanca de 1 para 2 (a permissao saiu com a janela aberta), nao a cada foco\n"
        "      if (antes == 'Input source 1') assistAvisarTecladoMac();\n"
        "    }\n",
    ),
    t(
        "      showKBLayoutTypeChooserIfNeeded(\n"
        "          _ffi.ffiModel.pi.platform, _ffi.dialogManager);\n",
        "      showKBLayoutTypeChooserIfNeeded(\n"
        "          _ffi.ffiModel.pi.platform, _ffi.dialogManager);\n"
        "      // ASSIST: o aviso so vale depois de reler a fonte que ficou em uso\n"
        "      if (isMacOS) {\n"
        "        stateGlobal.getInputSource(force: true);\n"
        "        assistAvisarTecladoMac();\n"
        "      }\n",
    ),
]

# common.dart: uma funcao para o aviso, usada nas duas telas (texto e showToast nao se repetem)
COMUM_TECLADO = [
    t(
        "void showToast(String text,\n",
        "// ASSIST: no Mac, a fonte 2 (modo mapa) sem a pessoa a ter escolhido: simbolos e acentos podem sair trocados\n"
        "const String kAssistAvisoTeclado = '" + _AVISO_MAC + "';\n"
        "\n"
        "void assistAvisarTecladoMac({bool pediuFonte1 = false}) {\n"
        "  if (!isMacOS || !isInputSourceFlutter) return;\n"
        "  final escolheu = bind.mainGetLocalOption(key: 'assist-fonte-escolhida') == 'Y' &&\n"
        "      bind.mainGetLocalOption(key: 'input-source') == 'Input source 2';\n"
        "  if (escolheu && !pediuFonte1) return;\n"
        "  showToast(kAssistAvisoTeclado, timeout: const Duration(seconds: 8));\n"
        "}\n"
        "\n"
        "void showToast(String text,\n",
    ),
]

# atalho de teclado do modo: grava a mesma escolha que a barra
ATALHO_DART = [
    t(
        "      await bind.sessionSetKeyboardMode(sessionId: sessionId, value: mode);\n",
        "      // ASSIST: a escolha pelo atalho vale como a da barra, no Mac com a fonte 2 fora de uso\n"
        "      if (isMacOS && !isInputSourceFlutter) {\n"
        "        await bind.sessionPeerOption(\n"
        "            sessionId: sessionId, name: 'assist-modo-escolhido', value: mode);\n"
        "      }\n"
        "      await bind.sessionSetKeyboardMode(sessionId: sessionId, value: mode);\n",
    ),
]

_STATICS_MAC = """\
// ASSIST: captura do macOS recusada pelo sistema nesta execucao (sem a permissao de controle)
#[cfg(target_os = "macos")]
static CAPTURA_RECUSADA: AtomicBool = AtomicBool::new(false);
"""

_PODE_CAPTURAR = """\
    // ASSIST: o macOS so libera o teclado com a permissao de controle (Acessibilidade) e a de monitoramento
    #[cfg(target_os = "macos")]
    pub fn pode_capturar() -> bool {
        crate::platform::macos::is_process_trusted(false)
            && crate::platform::macos::is_can_input_monitoring(false)
            && !super::CAPTURA_RECUSADA.load(super::Ordering::SeqCst)
    }

    // ASSIST: a captura nativa (fonte 1) esta ligada agora; sem ela o teclado vai pelo modo mapa
    #[cfg(target_os = "macos")]
    pub fn captura_nativa() -> bool {
        super::IS_RDEV_ENABLED.load(super::Ordering::SeqCst)
    }

"""

_INIT_MAC_VELHO = (
    "        #[cfg(target_os = \"macos\")]\n"
    "        if !crate::platform::macos::is_can_input_monitoring(false) {\n"
    "            log::error!(\"init_input_source, is_can_input_monitoring() false\");\n"
    "            set_local_option(\n"
    "                CONFIG_OPTION_INPUT_SOURCE.to_string(),\n"
    "                CONFIG_INPUT_SOURCE_2.to_string(),\n"
    "            );\n"
    "            return;\n"
    "        }\n"
)
_INIT_MAC_NOVO = (
    "        // ASSIST: sem as duas permissoes nao grava fonte nenhuma; gravar a 2 deixava a pessoa nela para sempre\n"
    "        #[cfg(target_os = \"macos\")]\n"
    "        if !pode_capturar() {\n"
    "            log::error!(\"init_input_source, sem permissao de controle ou de monitoramento de entrada\");\n"
    "            // ASSIST: se a captura estava ligada, o tap morreu e IS_GRAB_STARTED impede outra: fica na 2 ate reabrir\n"
            "            if super::IS_RDEV_ENABLED.swap(false, super::Ordering::SeqCst) {\n"
            "                super::CAPTURA_RECUSADA.store(true, super::Ordering::SeqCst);\n"
            "            }\n"
    "            return;\n"
    "        }\n"
)

_CHANGE_MAC_VELHO = (
    "            if !crate::platform::macos::is_can_input_monitoring(false) {\n"
    "                log::error!(\"change_input_source, is_can_input_monitoring() false\");\n"
    "                return;\n"
    "            }\n"
)
_CHANGE_MAC_NOVO = (
    "            if !pode_capturar() {\n"
    "                log::error!(\"change_input_source, sem permissao de controle ou de monitoramento de entrada\");\n"
    "                return;\n"
    "            }\n"
)

_GET_FONTE_MAC = """\
        // ASSIST: sem a permissao a fonte e a 2 (modo mapa), sem gravar nada
        #[cfg(target_os = "macos")]
        if !pode_capturar() {
            return CONFIG_INPUT_SOURCE_2.to_string();
        }
        // ASSIST: a gravada so vale se a pessoa a escolheu; versoes antigas gravavam a 2 sozinhas
        #[cfg(target_os = "macos")]
        if get_local_option("assist-fonte-escolhida".to_string()) != "Y" {
            return CONFIG_INPUT_SOURCE_DEFAULT.to_string();
        }
"""

_FIM_CHANGE_MAC = """\
        // ASSIST: marca que a pessoa escolheu; sem isto a fonte gravada e ignorada (ver get_cur_session_input_source)
        #[cfg(target_os = "macos")]
        set_local_option("assist-fonte-escolhida".to_string(), "Y".to_string());
"""

KEYBOARD_RS = [
    t(
        "static IS_RDEV_ENABLED: AtomicBool = AtomicBool::new(false);\n",
        "static IS_RDEV_ENABLED: AtomicBool = AtomicBool::new(false);\n" + _STATICS_MAC,
    ),
    t(
        "        if let Err(error) = rdev::grab(func) {\n"
        '            log::error!("rdev Error: {:?}", error)\n'
        "        }\n"
        "    });\n",
        "        if let Err(error) = rdev::grab(func) {\n"
        '            log::error!("rdev Error: {:?}", error);\n'
        "            // ASSIST: sem a permissao de controle o macOS recusa o teclado; nao tenta de novo nesta execucao\n"
        '            #[cfg(target_os = "macos")]\n'
        "            {\n"
        "                CAPTURA_RECUSADA.store(true, Ordering::SeqCst);\n"
        "                IS_RDEV_ENABLED.store(false, Ordering::SeqCst);\n"
        "            }\n"
        "        }\n"
        "    });\n",
    ),
    t("    pub fn init_input_source() {\n", _PODE_CAPTURAR + "    pub fn init_input_source() {\n"),
    t(_INIT_MAC_VELHO, _INIT_MAC_NOVO),
    t(_CHANGE_MAC_VELHO, _CHANGE_MAC_NOVO),
    t(
        "        set_local_option(CONFIG_OPTION_INPUT_SOURCE.to_string(), input_source);\n",
        "        set_local_option(CONFIG_OPTION_INPUT_SOURCE.to_string(), input_source);\n" + _FIM_CHANGE_MAC,
    ),
    t(
        "        let input_source = get_local_option(CONFIG_OPTION_INPUT_SOURCE.to_string());\n",
        _GET_FONTE_MAC + "        let input_source = get_local_option(CONFIG_OPTION_INPUT_SOURCE.to_string());\n",
    ),
]

# Modo do teclado: no Mac sem a captura nativa, o modo mapa; com ela, o modo escolhido na barra (ou o traduzido).
MODO_RS = [
    t(
        "        // Saved keyboard mode still exists in this version.\n",
        "        // ASSIST: no Mac so com Windows na outra ponta: sem a captura nativa, o modo mapa; com ela, o escolhido na\n"
        "        // barra ou o traduzido, que acerta pontuacao e acentos. Chamada a cada tecla: nada de chamada ao sistema.\n"
        '        #[cfg(all(target_os = "macos", feature = "flutter"))]\n'
        '        if platform == "Windows" {\n'
        "            let assist_modo = if !crate::keyboard::input_source::captura_nativa() {\n"
        "                KeyboardMode::Map\n"
        "            } else {\n"
        '                KeyboardMode::from_str(&self.get_option("assist-modo-escolhido".to_string()))\n'
        "                    .unwrap_or(KeyboardMode::Translate)\n"
        "            };\n"
        "            if is_keyboard_mode_supported(&assist_modo, peer_version, &platform) {\n"
        "                return assist_modo.to_string();\n"
        "            }\n"
        "        }\n"
        "        // Saved keyboard mode still exists in this version.\n",
    ),
]

# Conta: a resposta do login traz o codigo da autorizacao; o log so diz se deu certo.
CONTA_RS = [
    t(
        '        log::info!("Request oidc auth result: {:?}", &auth_request_res);\n',
        "        // ASSIST: a resposta traz o codigo da autorizacao; no log so o resultado, nunca o conteudo\n"
        "        let resultado = match &auth_request_res {\n"
        "            Ok(HbbHttpResponse::Data(_)) => \"ok\",\n"
        "            Ok(_) => \"erro do servidor\",\n"
        "            Err(_) => \"falhou\",\n"
        "        };\n"
        '        log::info!("Request oidc auth result: {}", resultado);\n',
    ),
]

# Textos do cartao de controle (Mac). O app troca o nome RustDesk pelo nome dele ao mostrar.
TECLADO_MAC = {
    "src/keyboard.rs": KEYBOARD_RS,
    "src/ui_session_interface.rs": MODO_RS,
    "src/hbbs_http/account.rs": CONTA_RS,
    _LIB + "desktop/pages/desktop_home_page.dart": HOME_CARTAO,
    _LIB + "desktop/widgets/remote_toolbar.dart": TOOLBAR_DART,
    _LIB + "desktop/pages/remote_page.dart": REMOTE_DART,
    _LIB + "common.dart": COMUM_TECLADO,
    _LIB + "models/shortcut_model.dart": ATALHO_DART,
    "src/lang/pt_BR.rs": [lang("config_acc", _CONTROLE_PT)],
    "src/lang/en.rs": [lang("config_acc", _CONTROLE_EN)],
    "src/lang/es.rs": [lang("config_acc", _CONTROLE_ES)],
}


# Sem instalar no Windows (card T07): "Aceitar" ja eleva, e o aviso acima dos botoes explica a confirmacao do
# Windows. A chave e a propria frase em ingles (convencao do RustDesk): sem traducao, o lang.rs cai no en.rs
# e mostra a frase em ingles. Traducoes: pt_BR, pt_PT e es; en.rs nao precisa de entrada.
_TIP_ELEVAR = "After you accept, Windows asks you to confirm. Click Yes so the technician can control the whole computer."
TIP_ELEVAR = {
    "src/lang/pt_BR.rs": [chave_nova(_TIP_ELEVAR, "Depois de aceitar, o Windows pede uma confirmação. Clique em Sim para o técnico poder controlar todo o computador.")],
    "src/lang/pt_PT.rs": [chave_nova(_TIP_ELEVAR, "Depois de aceitar, o Windows pede uma confirmação. Clique em Sim para o técnico poder controlar todo o computador.")],
    "src/lang/es.rs": [chave_nova(_TIP_ELEVAR, "Después de aceptar, Windows pide una confirmación. Haga clic en Sí para que el técnico pueda controlar todo el equipo.")],
}

# Textos do pedido de permissao de administrador (card T07): so pt_BR, como o card manda.
TEXTOS_ELEVAR = {
    "src/lang/pt_BR.rs": [
        lang("Prompt", "Aviso"),
        lang("elevated_foreground_window_tip", "O programa aberto na outra máquina exige permissão de administrador, então seu mouse e teclado não funcionam agora. Peça para a pessoa minimizar esse programa ou peça a permissão no botão abaixo."),
        lang("request_elevation_tip", "Ao pedir, a confirmação do Windows aparece na tela da outra pessoa, que precisa clicar em Sim."),
        lang("Request Elevation", "Pedir permissão de administrador"),
        lang("Wait", "Aguardar"),
    ],
}

# Escuta TCP (card T07): sem instalar no Windows, a conexao nao abre escuta; a ponte leva. Instalado e os outros
# sistemas seguem a regra de sempre (is_disable_tcp_listen). Os dois pontos de rendezvous_mediator.rs usam a mesma funcao.
_SEM_ESCUTA = (
    "// ASSIST: sem instalar no Windows nao ha escuta TCP: a conexao segue pela ponte e o Firewall nao pergunta.\n"
    "fn sem_escuta_tcp() -> bool {\n"
    "    if config::is_disable_tcp_listen() {\n"
    "        return true;\n"
    "    }\n"
    "    #[cfg(windows)]\n"
    "    return !crate::platform::is_installed();\n"
    "    #[cfg(not(windows))]\n"
    "    return false;\n"
    "}\n\n"
)
REDEZVOUS_RS = [
    t("        if is_ipv4(&self.addr) && !relay && !config::is_disable_tcp_listen() {",
      "        if is_ipv4(&self.addr) && !relay && !sem_escuta_tcp() {"),
    t("            || (config::is_disable_tcp_listen() && ph.udp_port <= 0);",
      "            || (sem_escuta_tcp() && ph.udp_port <= 0);"),
    t("fn get_direct_port() -> i32 {\n", _SEM_ESCUTA + "fn get_direct_port() -> i32 {\n"),
]


def plano():
    arquivos = {
        "src/common.rs": COMMON_RS,
        "src/core_main.rs": CORE_MAIN_RS,
        "src/ui_session_interface.rs": SESSION_RS,
        "src/tray.rs": TRAY_RS,
        "src/server/connection.rs": CONEXAO_RS,
        "src/platform/linux.rs": LINUX_RS,
        "src/ipc.rs": IPC_RS,
        "src/rendezvous_mediator.rs": REDEZVOUS_RS,
        _LIB + "main.dart": SENHA_AO_ABRIR,
    }
    arquivos.update(LANGS)
    arquivos.update(CORES)
    arquivos[_LIB + "common.dart"] = arquivos[_LIB + "common.dart"] + SENHA_AO_FECHAR
    # idiomas e telas que ja tinham trocas: as duas listas valem, na ordem
    for rel, trocas in list(AVISOS.items()) + list(ROTULOS.items()) + list(TELAS.items()) + list(SERVICO.items()) + list(RESUMO.items()) + list(LISTA.items()) + list(TECLADO_MAC.items()) + list(TIP_ELEVAR.items()) + list(TEXTOS_ELEVAR.items()):
        arquivos[rel] = arquivos.get(rel, []) + trocas
    tela = _LIB + "desktop/pages/desktop_home_page.dart"
    arquivos[tela] = arquivos[tela] + SENHA_NO_BOTAO_SAIR
    return arquivos


def aplicar(texto, troca):
    """Devolve (texto novo, erro ou None)."""
    tipo, velho, novo, vezes = troca
    if tipo == "lang":
        padrao = re.compile(r'(\("%s", ")(?:[^"\\\n]|\\.)*("\),)' % re.escape(velho))
        saida, achou = padrao.subn(lambda m: m.group(1) + novo + m.group(2), texto)
    else:
        achou = texto.count(velho)
        saida = texto.replace(velho, novo)
    if achou != vezes:
        return texto, "ancora %r: esperava %d, achou %d" % (velho, vezes, achou)
    return saida, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", required=True)
    raiz = ap.parse_args().raiz

    gravar = []
    erros = []
    for rel, trocas in plano().items():
        caminho = os.path.join(raiz, *rel.split("/"))
        try:
            with open(caminho, "r", encoding="utf-8", newline="") as f:
                original = f.read()
        except OSError as e:
            erros.append((rel, "nao abriu: %s" % e))
            continue
        if MARCA in original:
            continue
        crlf = "\r\n" in original
        texto = original.replace("\r\n", "\n") if crlf else original
        for troca in trocas:
            texto, erro = aplicar(texto, troca)
            if erro:
                erros.append((rel, erro))
        texto += ("" if texto.endswith("\n") else "\n") + MARCA + "\n"
        gravar.append((caminho, texto.replace("\n", "\r\n") if crlf else texto))

    if erros:
        for rel, erro in erros:
            # o GitHub le a anotacao em uma linha; repr() ja escapa as quebras da ancora
            print("::error::marca.py: %s: %s" % (rel, erro))
        return 1
    for caminho, texto in gravar:
        with open(caminho, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
    print("marca.py: %d arquivo(s) remendado(s)" % len(gravar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
