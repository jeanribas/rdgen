// Harness gerado pelo test_marca.py (test_regras_do_teclado_em_rust): o codigo entre os marcadores vem do
// src/keyboard.rs e do src/ui_session_interface.rs remendados. O resto e dublê: permissoes, opcoes locais e
// start_grab_loop contado. Nao e codigo do app.
#![allow(dead_code, unused)]
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;

mod platform {
    pub mod macos {
        use std::sync::atomic::{AtomicBool, Ordering};
        pub static TRUSTED: AtomicBool = AtomicBool::new(true);
        pub static INPUT_MON: AtomicBool = AtomicBool::new(true);
        pub fn is_process_trusted(_prompt: bool) -> bool {
            TRUSTED.load(Ordering::SeqCst)
        }
        pub fn is_can_input_monitoring(_prompt: bool) -> bool {
            INPUT_MON.load(Ordering::SeqCst)
        }
    }
}

mod ui_interface {
    use std::sync::Mutex;
    pub static LOCAL: Mutex<Vec<(String, String)>> = Mutex::new(Vec::new());
    pub fn get_local_option(key: String) -> String {
        LOCAL
            .lock()
            .unwrap()
            .iter()
            .rev()
            .find(|(k, _)| *k == key)
            .map(|(_, v)| v.clone())
            .unwrap_or_default()
    }
    pub fn set_local_option(key: String, value: String) {
        let mut v = LOCAL.lock().unwrap();
        v.retain(|(k, _)| *k != key);
        v.push((key, value));
    }
}

mod flutter_ffi {
    pub fn session_enter_or_leave(_session: u128, _enter: bool) {}
}

mod keyboard {
    use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
    //@DECLS@
    pub static START_CALLS: AtomicUsize = AtomicUsize::new(0);
    pub mod client {
        pub fn start_grab_loop() {
            super::START_CALLS.fetch_add(1, super::Ordering::SeqCst);
        }
    }
    //@INPUT_SOURCE@
}

// dublês do modo do teclado (get_keyboard_mode)
#[derive(Debug, Clone, Copy, PartialEq)]
enum KeyboardMode {
    Legacy,
    Map,
    Translate,
}
impl KeyboardMode {
    fn from_str(s: &str) -> Result<KeyboardMode, ()> {
        match s {
            "legacy" => Ok(KeyboardMode::Legacy),
            "map" => Ok(KeyboardMode::Map),
            "translate" => Ok(KeyboardMode::Translate),
            _ => Err(()),
        }
    }
}
impl std::fmt::Display for KeyboardMode {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        let s = match self {
            KeyboardMode::Legacy => "legacy",
            KeyboardMode::Map => "map",
            KeyboardMode::Translate => "translate",
        };
        write!(f, "{}", s)
    }
}
static SUPORTADO: AtomicBool = AtomicBool::new(true);
fn is_keyboard_mode_supported(_m: &KeyboardMode, _v: i64, _p: &str) -> bool {
    SUPORTADO.load(Ordering::SeqCst)
}
static PEER: Mutex<Vec<(String, String)>> = Mutex::new(Vec::new());
struct Session;
impl Session {
    fn get_option(&self, k: String) -> String {
        PEER.lock()
            .unwrap()
            .iter()
            .find(|(a, _)| *a == k)
            .map(|(_, v)| v.clone())
            .unwrap_or_default()
    }
    // trecho remendado de get_keyboard_mode; o retorno padrao marca o caminho original
    fn modo(&self, platform: String, peer_version: i64) -> String {
//@MODO@
        "ORIGINAL".to_string()
    }
}

use keyboard::input_source::{captura_nativa, change_input_source, get_cur_session_input_source, init_input_source};
use keyboard::{CAPTURA_RECUSADA, IS_RDEV_ENABLED, START_CALLS};

static LOCK: Mutex<()> = Mutex::new(());

fn reset() {
    platform::macos::TRUSTED.store(true, Ordering::SeqCst);
    platform::macos::INPUT_MON.store(true, Ordering::SeqCst);
    IS_RDEV_ENABLED.store(false, Ordering::SeqCst);
    CAPTURA_RECUSADA.store(false, Ordering::SeqCst);
    START_CALLS.store(0, Ordering::SeqCst);
    SUPORTADO.store(true, Ordering::SeqCst);
    ui_interface::LOCAL.lock().unwrap().clear();
    PEER.lock().unwrap().clear();
}

fn trava() -> std::sync::MutexGuard<'static, ()> {
    let g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    reset();
    g
}

fn permissao(v: bool) {
    platform::macos::TRUSTED.store(v, Ordering::SeqCst);
}

fn local(k: &str) -> Option<String> {
    ui_interface::LOCAL.lock().unwrap().iter().find(|(a, _)| a == k).map(|(_, v)| v.clone())
}

#[test]
fn sem_permissao_fica_na_2_e_nao_grava_nada() {
    let _g = trava();
    permissao(false);
    init_input_source();
    assert_eq!(get_cur_session_input_source(), "Input source 2");
    assert_eq!(local("input-source"), None);
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 0);
    assert!(!IS_RDEV_ENABLED.load(Ordering::SeqCst));
}

#[test]
fn permissao_dada_depois_passa_para_1() {
    let _g = trava();
    permissao(false);
    init_input_source();
    permissao(true);
    init_input_source();
    assert_eq!(get_cur_session_input_source(), "Input source 1");
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 1);
    assert!(captura_nativa());
}

#[test]
fn fonte_2_gravada_por_versao_antiga_e_ignorada() {
    let _g = trava();
    ui_interface::set_local_option("input-source".to_string(), "Input source 2".to_string());
    assert_eq!(get_cur_session_input_source(), "Input source 1");
}

#[test]
fn fonte_2_escolhida_no_menu_vale() {
    let _g = trava();
    change_input_source(1, "Input source 2".to_string());
    assert_eq!(get_cur_session_input_source(), "Input source 2");
    assert_eq!(local("assist-fonte-escolhida"), Some("Y".to_string()));
}

#[test]
fn captura_recusada_devolve_2() {
    let _g = trava();
    ui_interface::set_local_option("assist-fonte-escolhida".to_string(), "Y".to_string());
    ui_interface::set_local_option("input-source".to_string(), "Input source 1".to_string());
    CAPTURA_RECUSADA.store(true, Ordering::SeqCst);
    assert_eq!(get_cur_session_input_source(), "Input source 2");
    init_input_source();
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 0);
}

#[test]
fn permissao_tirada_com_captura_ligada_fica_na_2_mesmo_voltando() {
    let _g = trava();
    init_input_source();
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 1);
    assert!(IS_RDEV_ENABLED.load(Ordering::SeqCst));
    permissao(false);
    init_input_source();
    assert!(!IS_RDEV_ENABLED.load(Ordering::SeqCst));
    assert!(CAPTURA_RECUSADA.load(Ordering::SeqCst));
    permissao(true);
    init_input_source();
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 1);
    assert_eq!(get_cur_session_input_source(), "Input source 2");
}

#[test]
fn modo_windows_com_fonte_1_sem_escolha_e_traduzido() {
    let _g = trava();
    IS_RDEV_ENABLED.store(true, Ordering::SeqCst);
    assert_eq!(Session.modo("Windows".to_string(), 1), "translate");
}

#[test]
fn modo_windows_com_fonte_1_usa_a_escolha() {
    let _g = trava();
    IS_RDEV_ENABLED.store(true, Ordering::SeqCst);
    PEER.lock().unwrap().push(("assist-modo-escolhido".to_string(), "legacy".to_string()));
    assert_eq!(Session.modo("Windows".to_string(), 1), "legacy");
}

#[test]
fn modo_windows_com_fonte_2_e_mapa() {
    let _g = trava();
    IS_RDEV_ENABLED.store(false, Ordering::SeqCst);
    assert_eq!(Session.modo("Windows".to_string(), 1), "map");
}

#[test]
fn modo_sem_suporte_segue_o_original() {
    let _g = trava();
    IS_RDEV_ENABLED.store(false, Ordering::SeqCst);
    SUPORTADO.store(false, Ordering::SeqCst);
    assert_eq!(Session.modo("Windows".to_string(), 1), "ORIGINAL");
}

#[test]
fn linux_e_mac_na_outra_ponta_seguem_o_original() {
    let _g = trava();
    IS_RDEV_ENABLED.store(true, Ordering::SeqCst);
    assert_eq!(Session.modo("Linux".to_string(), 1), "ORIGINAL");
    assert_eq!(Session.modo("Mac OS".to_string(), 1), "ORIGINAL");
}

#[test]
fn monitoramento_negado_fica_na_2() {
    let _g = trava();
    platform::macos::INPUT_MON.store(false, Ordering::SeqCst);
    init_input_source();
    assert_eq!(get_cur_session_input_source(), "Input source 2");
    assert_eq!(START_CALLS.load(Ordering::SeqCst), 0);
}
