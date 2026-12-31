// Harness gerado pelo test_marca.py (test_sem_escuta_tcp_em_rust): a funcao entre os marcadores vem do
// src/rendezvous_mediator.rs remendado. O resto e dublê: a config de escuta TCP e a instalacao do app.
// Roda duas vezes: sem --cfg windows (Linux/Mac) e com --cfg windows (ramo do Windows).
#![allow(dead_code, unused)]
use std::sync::atomic::{AtomicBool, Ordering};

static DESLIGADA: AtomicBool = AtomicBool::new(false);
static INSTALADO: AtomicBool = AtomicBool::new(false);

mod config {
    use super::DESLIGADA;
    use std::sync::atomic::Ordering;
    pub fn is_disable_tcp_listen() -> bool {
        DESLIGADA.load(Ordering::SeqCst)
    }
}

mod platform {
    use super::INSTALADO;
    use std::sync::atomic::Ordering;
    pub fn is_installed() -> bool {
        INSTALADO.load(Ordering::SeqCst)
    }
}

//@FUNCAO@

fn ajusta(desligada: bool, instalado: bool) {
    DESLIGADA.store(desligada, Ordering::SeqCst);
    INSTALADO.store(instalado, Ordering::SeqCst);
}

#[test]
fn config_desligada_corta_em_qualquer_sistema() {
    ajusta(true, true);
    assert!(sem_escuta_tcp());
    ajusta(true, false);
    assert!(sem_escuta_tcp());
}

#[test]
fn instalado_nunca_corta_so_pela_instalacao() {
    ajusta(false, true);
    assert!(!sem_escuta_tcp());
}

#[test]
fn sem_instalar_corta_so_no_windows() {
    ajusta(false, false);
    assert_eq!(sem_escuta_tcp(), cfg!(windows));
}
